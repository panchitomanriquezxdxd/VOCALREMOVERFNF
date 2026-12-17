from __future__ import annotations

import re
import unicodedata


def safe_song_name(value: str) -> str:
    """Return a filesystem-safe, FNF-friendly song folder name."""
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", ascii_value)
    safe = re.sub(r"[-_]{2,}", "-", safe)
    return safe.strip("-_ .")[:64]


def format_duration(seconds: float) -> str:
    """Format seconds as mm:ss or hh:mm:ss."""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def channel_assignment_indices(assignment: str) -> tuple[int, int]:
    """Return (player_channel, opponent_channel) for stereo vocal splitting.

    Channel 0 is left and channel 1 is right. This is a routing choice, not
    speaker recognition: it only works when the two performers are already
    separated by stereo panning in the source mix.
    """
    assignments = {
        "Izquierda = Oponente / Derecha = Jugador": (1, 0),
        "Izquierda = Jugador / Derecha = Oponente": (0, 1),
    }
    try:
        return assignments[assignment]
    except KeyError as exc:
        raise ValueError("La asignación de canales seleccionada no es válida.") from exc
