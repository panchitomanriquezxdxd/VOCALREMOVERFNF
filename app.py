from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import gradio as gr

from fnf_vocalremover.core import channel_assignment_indices, format_duration, safe_song_name

APP_TITLE = "FNF Vocal Remover"
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".aif", ".opus"}
MAX_FILE_MB = int(os.getenv("FNF_VOCALREMOVER_MAX_FILE_MB", "150"))
MAX_AUDIO_SECONDS = int(os.getenv("FNF_VOCALREMOVER_MAX_SECONDS", "900"))
OUTPUT_ROOT = Path(
    os.getenv("FNF_VOCALREMOVER_OUTPUT_DIR", str(Path(tempfile.gettempdir()) / "fnf-vocalremover-jobs"))
).expanduser().resolve()
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

MODELS = {
    "Equilibrado (recomendado) — htdemucs": "htdemucs",
    "Más lento, posible mejora — htdemucs_ft": "htdemucs_ft",
    "Alternativo — mdx_extra": "mdx_extra",
    "Ligero — mdx_extra_q": "mdx_extra_q",
}


def _run_checked(command: list[str], *, timeout: int = 60 * 60) -> subprocess.CompletedProcess[str]:
    """Run a system command and include useful stderr in any raised error."""
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"No se encontró `{command[0]}`. Instala FFmpeg y asegúrate de que esté en el PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("El proceso excedió el tiempo máximo permitido.") from exc

    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Sin detalles del proceso.").strip()
        raise RuntimeError(details[-3500:])
    return result


def _get_media_duration(file_path: Path) -> float:
    result = _run_checked(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ],
        timeout=30,
    )
    try:
        duration = float(result.stdout.strip())
    except (TypeError, ValueError) as exc:
        raise RuntimeError("No pude leer la duración del archivo. Comprueba que sea audio válido.") from exc
    if duration <= 0:
        raise RuntimeError("El archivo no contiene una duración de audio válida.")
    return duration


def _get_audio_channels(file_path: Path) -> int:
    """Return the number of audio channels in the first audio stream."""
    result = _run_checked(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=channels",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ],
        timeout=30,
    )
    try:
        channels = int(result.stdout.strip().splitlines()[0])
    except (IndexError, TypeError, ValueError) as exc:
        raise RuntimeError("No pude detectar los canales de audio del archivo.") from exc
    if channels < 1:
        raise RuntimeError("El archivo no contiene canales de audio.")
    return channels


def _extract_channel_to_ogg(source: Path, destination: Path, channel_index: int) -> None:
    """Extract one stereo channel as mono OGG without mixing the other side."""
    if channel_index not in (0, 1):
        raise ValueError("El canal debe ser izquierdo (0) o derecho (1).")
    _run_checked(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-af",
            f"pan=mono|c0=c{channel_index}",
            "-c:a",
            "libvorbis",
            "-q:a",
            "6",
            str(destination),
        ],
        timeout=15 * 60,
    )
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg no pudo crear {destination.name}.")


def _resolve_device(choice: str) -> str:
    if choice == "CPU":
        return "cpu"
    try:
        import torch

        has_cuda = bool(torch.cuda.is_available())
    except Exception:
        has_cuda = False

    if choice == "GPU (CUDA)":
        if not has_cuda:
            raise RuntimeError("Elegiste GPU, pero PyTorch no detecta CUDA. Selecciona CPU o configura una GPU compatible.")
        return "cuda"
    return "cuda" if has_cuda else "cpu"


def _convert_to_ogg(source: Path, destination: Path) -> None:
    _run_checked(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-c:a",
            "libvorbis",
            "-q:a",
            "6",
            str(destination),
        ],
        timeout=15 * 60,
    )
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg no pudo crear {destination.name}.")


def _cleanup_old_jobs() -> None:
    """Remove this app's temporary job folders after 24 hours."""
    cutoff = datetime.now(timezone.utc).timestamp() - 24 * 60 * 60
    try:
        for child in OUTPUT_ROOT.iterdir():
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
    except OSError:
        # A cleanup failure must not prevent the app from starting.
        pass


def separate_for_fnf(
    uploaded_file: str | None,
    requested_song_name: str,
    model_label: str,
    device_label: str,
    split_performer_voices: bool,
    channel_assignment: str,
) -> Iterator[tuple[str, str | None, str | None, str | None, str | None, str | None]]:
    """Separate a song and optionally split the vocal stem into player/opponent channels."""
    job_dir: Path | None = None
    try:
        if not uploaded_file:
            raise ValueError("Primero selecciona una canción.")

        input_original = Path(uploaded_file)
        if not input_original.is_file():
            raise ValueError("No pude encontrar el archivo subido. Vuelve a seleccionarlo.")

        extension = input_original.suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            accepted = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise ValueError(f"Formato no admitido. Formatos permitidos: {accepted}.")

        size_mb = input_original.stat().st_size / (1024 * 1024)
        if size_mb > MAX_FILE_MB:
            raise ValueError(f"El archivo pesa {size_mb:.1f} MB. El límite configurado es {MAX_FILE_MB} MB.")

        song_name = safe_song_name(requested_song_name or input_original.stem)
        if not song_name:
            raise ValueError("Escribe un nombre válido para la canción.")

        model = MODELS.get(model_label)
        if not model:
            raise ValueError("El modelo seleccionado no es válido.")

        device = _resolve_device(device_label)
        player_channel = opponent_channel = None
        if split_performer_voices:
            # Check the original input before running the expensive AI model.
            if _get_audio_channels(input_original) < 2:
                raise ValueError(
                    "La separación Jugador/Oponente necesita un archivo estéreo. "
                    "El audio que subiste es mono y no contiene canales izquierdo/derecho independientes."
                )
            player_channel, opponent_channel = channel_assignment_indices(channel_assignment)

        yield (
            "⏳ **Preparando audio…**\n\nLa primera separación puede tardar más porque Demucs debe descargar el modelo.",
            None,
            None,
            None,
            None,
            None,
        )

        duration = _get_media_duration(input_original)
        if duration > MAX_AUDIO_SECONDS:
            raise ValueError(
                f"La canción dura {format_duration(duration)}. El máximo configurado es "
                f"{format_duration(MAX_AUDIO_SECONDS)}. Puedes cambiar `FNF_VOCALREMOVER_MAX_SECONDS`."
            )

        job_dir = OUTPUT_ROOT / uuid.uuid4().hex
        job_dir.mkdir(parents=True, exist_ok=False)
        source_dir = job_dir / "source"
        separated_dir = job_dir / "separated"
        result_dir = job_dir / song_name
        source_dir.mkdir()
        result_dir.mkdir()

        input_path = source_dir / f"{song_name}{extension}"
        shutil.copy2(input_original, input_path)

        yield (
            f"⏳ **Separando con `{model}`…**\n\nDispositivo: **{device.upper()}** · Duración: **{format_duration(duration)}**",
            None,
            None,
            None,
            None,
            None,
        )

        demucs_command = [
            sys.executable,
            "-m",
            "demucs",
            "--two-stems=vocals",
            "--other-method",
            "add",
            "-n",
            model,
            "-d",
            device,
            "-o",
            str(separated_dir),
            str(input_path),
        ]
        demucs_result = _run_checked(demucs_command, timeout=4 * 60 * 60)

        # Demucs names the accompaniment stem "no_vocals" when using --two-stems=vocals.
        demucs_track_dir = separated_dir / model / song_name
        vocals_wav = demucs_track_dir / "vocals.wav"
        instrumental_wav = demucs_track_dir / "no_vocals.wav"
        if not vocals_wav.is_file() or not instrumental_wav.is_file():
            diagnostic = (demucs_result.stdout + "\n" + demucs_result.stderr).strip()
            raise RuntimeError(
                "Demucs terminó, pero no encontré los dos WAV esperados.\n"
                + (diagnostic[-2500:] if diagnostic else "Revisa el formato y el modelo seleccionado.")
            )

        voices_ogg = result_dir / "Voices.ogg"
        inst_ogg = result_dir / "Inst.ogg"
        _convert_to_ogg(vocals_wav, voices_ogg)
        _convert_to_ogg(instrumental_wav, inst_ogg)

        player_ogg: Path | None = None
        opponent_ogg: Path | None = None
        if split_performer_voices:
            assert player_channel is not None and opponent_channel is not None
            player_ogg = result_dir / "Voices-Player.ogg"
            opponent_ogg = result_dir / "Voices-Opponent.ogg"
            _extract_channel_to_ogg(vocals_wav, player_ogg, player_channel)
            _extract_channel_to_ogg(vocals_wav, opponent_ogg, opponent_channel)

        archive_path = job_dir / f"{song_name}_FNF_Stems.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(voices_ogg, arcname=f"{song_name}/Voices.ogg")
            archive.write(inst_ogg, arcname=f"{song_name}/Inst.ogg")
            if player_ogg is not None and opponent_ogg is not None:
                archive.write(player_ogg, arcname=f"{song_name}/Voices-Player.ogg")
                archive.write(opponent_ogg, arcname=f"{song_name}/Voices-Opponent.ogg")

        # Remove large intermediate WAVs and the uploaded source; keep only results.
        shutil.rmtree(source_dir, ignore_errors=True)
        shutil.rmtree(separated_dir, ignore_errors=True)

        split_note = (
            " También incluye `Voices-Player.ogg` y `Voices-Opponent.ogg`, extraídos de los canales "
            "estéreo asignados; comprueba que cada uno tenga al personaje correcto."
            if split_performer_voices
            else ""
        )
        yield (
            "✅ **¡Separación terminada!**\n\n"
            f"El ZIP ya tiene la estructura `songs/{song_name}/` con `Voices.ogg` e `Inst.ogg`."
            + split_note,
            str(voices_ogg),
            str(player_ogg) if player_ogg else None,
            str(opponent_ogg) if opponent_ogg else None,
            str(inst_ogg),
            str(archive_path),
        )
    except Exception as exc:  # Present actionable errors inside the web UI.
        if job_dir is not None:
            shutil.rmtree(job_dir, ignore_errors=True)
        message = str(exc).strip() or exc.__class__.__name__
        yield (f"❌ **No se pudo completar la separación**\n\n```text\n{message[-3500:]}\n```", None, None, None, None, None)


_cleanup_old_jobs()

CSS = """
.gradio-container {max-width: 1050px !important; margin: auto !important;}
#hero {text-align: center; padding: 24px 12px 8px;}
#hero h1 {font-size: clamp(2rem, 5vw, 3.2rem); margin-bottom: 6px;}
#hero p {opacity: .78;}
#fnf-note {font-size: .92rem; opacity: .82;}
"""

with gr.Blocks(title=APP_TITLE) as demo:
    gr.Markdown(
        "# 🎤 FNF VOCAL REMOVER\n"
        "### Separa una canción en voces e instrumental y prepara los archivos para Friday Night Funkin'.\n"
        "Sube una mezcla de audio; esta herramienta no necesita que tengas los stems originales.",
        elem_id="hero",
    )

    with gr.Row():
        uploaded_audio = gr.File(
            label="Canción mezclada",
            file_types=[".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".aif", ".opus"],
            type="filepath",
        )
        with gr.Column():
            song_name = gr.Textbox(
                label="Nombre de la canción en FNF",
                placeholder="ejemplo: tutorial",
                info="Se usará como nombre de la carpeta dentro del ZIP.",
            )
            model_choice = gr.Dropdown(
                choices=list(MODELS.keys()),
                value="Equilibrado (recomendado) — htdemucs",
                label="Modelo de separación",
            )
            device_choice = gr.Radio(
                choices=["Automático", "CPU", "GPU (CUDA)"],
                value="Automático",
                label="Dispositivo de procesamiento",
                info="Automático usa CUDA cuando está disponible; si no, usa CPU.",
            )

    with gr.Accordion("🎭 Separar voz de jugador y oponente (opcional)", open=False):
        split_performer_voices = gr.Checkbox(
            label="Crear Voices-Player.ogg y Voices-Opponent.ogg",
            value=False,
            info="Actívalo si las voces ya están paneadas por separado a izquierda y derecha.",
        )
        channel_assignment = gr.Dropdown(
            choices=[
                "Izquierda = Oponente / Derecha = Jugador",
                "Izquierda = Jugador / Derecha = Oponente",
            ],
            value="Izquierda = Oponente / Derecha = Jugador",
            label="Asignación de canales estéreo",
        )
        gr.Markdown(
            "⚠️ **Importante:** esta opción no reconoce quién canta mediante IA. "
            "Separa el canal izquierdo y el derecho de la pista de voces que entrega Demucs. "
            "Funciona cuando la mezcla original coloca al jugador y al oponente en lados distintos; "
            "si ambas voces están centradas o mezcladas en ambos canales, pueden aparecer en los dos archivos. "
            "La pista combinada `Voices.ogg` se conserva como respaldo."
        )

    separate_button = gr.Button("🎵 Separar voces", variant="primary", size="lg")
    status = gr.Markdown("Carga una canción y pulsa **Separar voces**.")

    with gr.Row():
        voices_output = gr.Audio(label="Voices.ogg — voces completas", type="filepath")
        instrumental_output = gr.Audio(label="Inst.ogg — instrumental", type="filepath")

    with gr.Row():
        player_output = gr.Audio(label="Voices-Player.ogg — jugador", type="filepath")
        opponent_output = gr.Audio(label="Voices-Opponent.ogg — oponente", type="filepath")

    zip_output = gr.File(label="📦 Descargar paquete listo para FNF")

    separate_button.click(
        fn=separate_for_fnf,
        inputs=[uploaded_audio, song_name, model_choice, device_choice, split_performer_voices, channel_assignment],
        outputs=[status, voices_output, player_output, opponent_output, instrumental_output, zip_output],
    )

    gr.Markdown(
        "---\n"
        "**Nota:** la separación por IA puede dejar pequeños restos de voz o instrumentos. "
        "La separación jugador/oponente por canales requiere que las voces ya estén diferenciadas por panoramización en el audio estéreo.\n\n"
        "<div id='fnf-note'>FNF Vocal Remover es un proyecto comunitario y no está afiliado a The Funkin' Crew.</div>",
    )

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1, max_size=8)
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("PORT", "7860")),
        show_error=True,
        max_file_size=f"{MAX_FILE_MB}mb",
        theme=gr.themes.Soft(),
        css=CSS,
    )
