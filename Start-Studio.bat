@echo off
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3 was not found. Please install it from https://www.python.org
  pause
  exit /b 1
)

set "URL=http://127.0.0.1:4444/"
set "APPWIN="
for %%B in ("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe") do (
  if exist %%B if not defined APPWIN set "APPWIN=%%~B"
)

echo PS5 Theme Studio is running on %URL%  (close this window to stop it)
if defined APPWIN (
  start "" cmd /c "timeout /t 2 /nobreak >nul & start "" "%APPWIN%" --app=%URL% --window-size=1440,900"
) else (
  start "" cmd /c "timeout /t 2 /nobreak >nul & start %URL%"
)
%PY% -I app\server.py --port 4444
pause
