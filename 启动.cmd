@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "UV_HTTP_TIMEOUT=600"
set "UV_NATIVE_TLS=true"
where uv >nul 2>&1
if errorlevel 1 (
  echo Please install uv or follow README.md.
  pause
  exit /b 1
)
set "BASE=--no-project --python 3.12 --with-requirements requirements.txt"
if /i "%CYS2_DEVICE%"=="cpu" goto cpu
where nvidia-smi.exe >nul 2>&1
if errorlevel 1 goto cpu

set "CYS2_DEVICE=auto"
set "CUDA_MODULE_LOADING=LAZY"
uv run %BASE% --index https://download.pytorch.org/whl/cu130 --with torch==2.13.0+cu130 python -B -X utf8 app.py %*
if not errorlevel 1 exit /b 0
echo CUDA environment unavailable. Switching to CPU.

:cpu
set "CYS2_DEVICE=cpu"
uv run %BASE% python -B -X utf8 app.py %*
if errorlevel 1 (
  pause
  exit /b 1
)
