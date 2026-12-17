@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] No encuentro Python Launcher. Instala Python 3.10 o superior desde https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto :error
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto :error

REM Instala PyTorch CPU para no descargar bibliotecas CUDA en equipos sin GPU.
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto :error

python -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo Instalacion terminada.
echo IMPORTANTE: instala FFmpeg y agrega ffmpeg.exe y ffprobe.exe al PATH.
echo Despues ejecuta run_windows.bat.
pause
exit /b 0

:error
echo.
echo [ERROR] Fallo la instalacion. Revisa los mensajes anteriores.
pause
exit /b 1
