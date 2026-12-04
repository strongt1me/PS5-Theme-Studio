@echo off
setlocal
cd /d "%~dp0"
set "PY="
rem a real Python 3: "where python" also finds the Microsoft Store placeholder
py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info[0] != 3)" >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3 wurde nicht gefunden.
  pause
  exit /b 1
)
%PY% -I -X utf8 tools\build_editor.py
pause
