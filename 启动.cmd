@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "UV_HTTP_TIMEOUT=300"
where uv >nul 2>&1
if errorlevel 1 (
  echo Please install uv or follow README.md.
  pause
  exit /b 1
)
uv run --no-project --python 3.12 --with-requirements requirements.txt python -B -X utf8 app.py %*
if errorlevel 1 pause
