@echo off
setlocal
rem pushd: a folder on the network (\\nas\...) gets a drive letter while the Studio runs; cd cannot go there
pushd "%~dp0"

rem started from inside the ZIP (Windows only unpacks this one file) or from an incomplete copy
if not exist "app\server.py" goto :nozip

set "PY="
rem the Python inside the release ZIP (python.org's embeddable package): nothing to install
if not exist "python\python.exe" goto :installed
"python\python.exe" -c "import sys" >nul 2>nul && set "PY=python\python.exe"
:installed
rem else an installed Python 3.8 or newer: "where python" also finds the Microsoft Store placeholder
if not defined PY py -3 -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul && set "PY=python"
if not defined PY goto :nopython

set "APPWIN="
for %%B in ("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe") do (
  if exist %%B if not defined APPWIN set "APPWIN=%%~B"
)

rem the server opens the window itself once it listens (on 4444, or on another port when that one is taken)
%PY% -I app\server.py --port 4444 --open "%APPWIN%"
set "RC=%errorlevel%"
pause
popd
exit /b %RC%

:nozip
echo PS5 Theme Studio: the folder "app" was not found.
echo Unzip the whole ZIP first (right-click, "Extract All"), then start Start-Studio.bat in the unzipped folder.
echo.
echo Der Ordner "app" fehlt. Bitte zuerst die ganze ZIP entpacken (Rechtsklick, "Alle extrahieren")
echo und dann Start-Studio.bat im entpackten Ordner starten.
pause
popd
exit /b 1

:nopython
echo No working Python was found: neither the one in the folder "python" of the release ZIP
echo nor an installed Python 3.8 or newer.
echo Install Python from https://www.python.org/downloads/
echo When installing, tick "Add python.exe to PATH", then start Start-Studio.bat again.
echo.
echo Kein funktionierendes Python gefunden: weder das im Ordner "python" der Release-ZIP
echo noch ein installiertes Python ab 3.8.
echo Python von https://www.python.org/downloads/ installieren.
echo Beim Installieren "Add python.exe to PATH" ankreuzen, danach Start-Studio.bat neu starten.
pause
popd
exit /b 1
