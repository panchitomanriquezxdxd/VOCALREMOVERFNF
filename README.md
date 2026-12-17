# 🎤 FNF Vocal Remover

Aplicación web para separar una canción mezclada en dos pistas y preparar automáticamente los archivos de audio que usa **Friday Night Funkin'**:

- `Voices.ogg` — voces aisladas.
- `Inst.ogg` — instrumental sin la voz principal.
- `Voices-Player.ogg` — voz del jugador (opcional).
- `Voices-Opponent.ogg` — voz del oponente (opcional).

La aplicación usa **Demucs** para separar voz e instrumental y **FFmpeg** para convertir los resultados a OGG. La interfaz está hecha con **Gradio**.

## Funciones

- Interfaz web en español.
- Entrada: MP3, WAV, FLAC, OGG, M4A, AAC, AIFF y OPUS.
- Modelos Demucs: `htdemucs`, `htdemucs_ft`, `mdx_extra` y `mdx_extra_q`.
- Selección automática de CPU/GPU CUDA, o elección manual.
- Vista previa de las pistas resultantes.
- Opción para generar `Voices-Player.ogg` y `Voices-Opponent.ogg` a partir de los canales izquierdo/derecho de la pista vocal.
- Selector para invertir la asignación izquierda/derecha entre jugador y oponente.
- ZIP con `Voices.ogg` e `Inst.ogg`; al activar la división por personajes también incluye `Voices-Player.ogg` y `Voices-Opponent.ogg`.
- Límite de tamaño y duración configurables.
- Docker, Docker Compose, Dev Container y comprobaciones de GitHub Actions.

## Ejecutar localmente

Requisitos:

- Python 3.10 o superior.
- FFmpeg y FFprobe instalados y disponibles en el `PATH`.
- Conexión a Internet la primera vez para descargar los pesos del modelo Demucs.

### Windows

1. Instala Python desde [python.org](https://www.python.org/downloads/) y marca **Add Python to PATH**.
2. Instala FFmpeg y comprueba que los comandos `ffmpeg -version` y `ffprobe -version` funcionen en una terminal.
3. Abre una terminal en la carpeta del proyecto y ejecuta:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python app.py
```

También puedes ejecutar `install_windows.bat` para instalar las dependencias y `run_windows.bat` para abrir la aplicación.

Si PowerShell bloquea la activación del entorno, abre CMD y ejecuta:

```bat
.venv\Scripts\activate.bat
```

### Linux / macOS

Instala FFmpeg con el gestor de paquetes de tu sistema y luego ejecuta:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python app.py
```

Abre `http://127.0.0.1:7860` en tu navegador.

## Ejecutar con Docker

Con Docker instalado, desde la carpeta del proyecto ejecuta:

```bash
docker compose up --build
```

Luego abre `http://localhost:7860`. Los resultados temporales se guardan en `./data`.

El Dockerfile instala FFmpeg y una compilación de PyTorch para CPU. Para aprovechar una GPU NVIDIA, hace falta adaptar la imagen a la versión CUDA/PyTorch disponible en el servidor y pasar el dispositivo GPU al contenedor.

## Subirlo a GitHub

1. Crea un repositorio nuevo en GitHub.
2. Descomprime el ZIP de este proyecto.
3. Sube **el contenido** de la carpeta `FNF-VocalRemover-Desde-Cero` al repositorio (incluida la carpeta `.github`).
4. En la pestaña **Actions**, revisa el workflow `Validate project`. Este workflow comprueba la sintaxis y ejecuta las pruebas unitarias; no procesa canciones.

**Importante:** GitHub es el repositorio del código, no un servidor permanente para ejecutar Demucs. Para usar la aplicación desde Internet necesitas un servidor o una plataforma que ejecute Python/Docker. Un sitio GitHub Pages estático no puede ejecutar el modelo Demucs.

## Usar en una canción de FNF

1. Sube una mezcla que contenga las voces y el instrumental juntos.
2. Escribe el nombre que usa la canción en el mod, por ejemplo `tutorial`.
3. Pulsa **Separar voces**.
4. Descarga el ZIP y extrae su contenido.
5. Copia `Inst.ogg` y `Voices.ogg` en la carpeta de la canción. Si activaste la separación jugador/oponente, copia también `Voices-Player.ogg` y `Voices-Opponent.ogg` (siempre que tu engine use esos nombres), por ejemplo:

```text
mods/mi-mod/songs/tutorial/
├── Inst.ogg
├── Voices.ogg
├── Voices-Player.ogg
└── Voices-Opponent.ogg
```

La estructura puede variar según la versión del engine o del mod. Conserva los nombres exactos que espere tu proyecto.

### Separar jugador y oponente

Abre el apartado **Separar voz de jugador y oponente** y activa la opción correspondiente. La aplicación extrae cada canal de la pista vocal creada por Demucs y escribe `Voices-Player.ogg` y `Voices-Opponent.ogg`. Puedes elegir qué lado corresponde a cada personaje.

**Límite importante:** esta función no identifica al cantante mediante IA. Solo separa por panoramización estéreo: funciona cuando la mezcla original coloca al jugador principalmente en un canal y al oponente en el otro. Si las dos voces están centradas, duplicadas en ambos canales o ya mezcladas juntas, ambos archivos pueden contener las dos voces. En ese caso, conserva `Voices.ogg` o consigue stems originales separados para cada personaje. La opción requiere una entrada estéreo; los archivos mono se rechazan antes de ejecutar Demucs.

Ejemplo de salida cuando la opción está activada:

```text
songs/tutorial/
├── Inst.ogg
├── Voices.ogg
├── Voices-Player.ogg
└── Voices-Opponent.ogg
```

## Configuración

Puedes cambiar estos valores mediante variables de entorno:

| Variable | Valor predeterminado | Descripción |
|---|---:|---|
| `FNF_VOCALREMOVER_MAX_FILE_MB` | `150` | Tamaño máximo de entrada en MB. |
| `FNF_VOCALREMOVER_MAX_SECONDS` | `900` | Duración máxima por canción en segundos. |
| `FNF_VOCALREMOVER_OUTPUT_DIR` | carpeta temporal del sistema | Dónde se guardan los resultados temporales. |
| `PORT` | `7860` | Puerto del servidor Gradio. |
| `GRADIO_SERVER_NAME` | `0.0.0.0` | Dirección de escucha del servidor. |

Los trabajos temporales con más de 24 horas se eliminan al iniciar la aplicación.

## Calidad y límites

La separación es generada por IA. Puede quedar algo de voz en el instrumental, o instrumentos/efectos en la pista de voces; esto depende de la mezcla original. La opción `htdemucs_ft` tarda aproximadamente cuatro veces más que `htdemucs` según la documentación de Demucs, y puede ofrecer una mejora moderada. Las canciones largas pueden consumir bastante memoria y tiempo, sobre todo en CPU.

Para obtener resultados perfectos, los stems originales de la canción son preferibles a cualquier separación automática.

## Créditos y licencias

- Este repositorio contiene el código de la aplicación bajo licencia MIT.
- Demucs es un proyecto externo; consulta su licencia y documentación en [Demucs](https://github.com/adefossez/demucs).
- Gradio y FFmpeg conservan sus respectivas licencias.
- Friday Night Funkin' y sus marcas pertenecen a sus respectivos titulares. Este proyecto comunitario no está afiliado ni respaldado por The Funkin' Crew.
