@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PY=.sacar312\Scripts\python.exe"
set "UV_PYTHON_INSTALL_DIR=%CD%\.python-local"
set "UV=.asistente\Scripts\uv.exe"
echo Sacar fotos de iCloud 1.0 - Preparando Python 3.12 x64
if exist "%PY%" goto comprobar
py -3.12 -c "import sys,tkinter; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32" >nul 2>&1
if not "%errorlevel%"=="0" goto alternativa
py -3.12 -m venv .sacar312
if exist "%PY%" goto comprobar
:alternativa
echo Preparando un Python privado para este programa. Se conserva el Python del equipo.
if exist "%UV%" goto descargar
py -3 -m venv .asistente
if exist ".asistente\Scripts\python.exe" goto instalaruv
python -m venv .asistente
if not exist ".asistente\Scripts\python.exe" goto error
:instalaruv
".asistente\Scripts\python.exe" -m pip install --only-binary=:all: uv==0.13.15
if not exist "%UV%" goto error
:descargar
"%UV%" venv --managed-python --python 3.12 --seed --no-config .sacar312
if not exist "%PY%" goto error
:comprobar
"%PY%" -c "import sys,tkinter,pip;print('Python',sys.version);assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32;w=tkinter.Tk();w.destroy()"
if not "%errorlevel%"=="0" goto error
"%PY%" -c "import PIL,pillow_heif" 2>nul
if "%errorlevel%"=="0" goto listo
echo Instalando Pillow y pillow-heif...
"%PY%" -m pip install --only-binary=:all: -r requirements.txt
if not "%errorlevel%"=="0" goto error
:listo
if /I "%~1"=="build" goto build
"%PY%" SacarFotos.py
if not "%errorlevel%"=="0" goto error
exit /b 0
:build
"%PY%" -m pip install "pyinstaller>=6.12"
if not "%errorlevel%"=="0" goto error
"%PY%" -m PyInstaller --clean --noconfirm --onedir --windowed --collect-all pillow_heif --name SacarFotosICloud SacarFotos.py
if not "%errorlevel%"=="0" goto error
echo Listo. Abra dist\SacarFotosICloud\SacarFotosICloud.exe. Conserve toda esa carpeta.
pause
exit /b 0
:error
echo No se ha completado el proceso. Revise las ultimas lineas de esta ventana.
echo Si falta Python 3.12 y usa el gestor de Python para Windows, ejecute en CMD: py install 3.12
pause
exit /b 1
