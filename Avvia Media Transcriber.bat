@echo off
rem Launcher di Media Transcriber: usa l'exe compilato se presente,
rem altrimenti avvia i sorgenti con l'ambiente .venv (o il Python di sistema).
setlocal
cd /d "%~dp0"
if exist "dist\Media Transcriber\Media Transcriber.exe" (
    start "" "dist\Media Transcriber\Media Transcriber.exe" %*
    goto :eof
)
if exist "%LOCALAPPDATA%\Programs\Media Transcriber\Media Transcriber.exe" (
    start "" "%LOCALAPPDATA%\Programs\Media Transcriber\Media Transcriber.exe" %*
    goto :eof
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "src\media_transcriber.py" %*
    goto :eof
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    pythonw -m pip show faster-whisper >nul 2>nul || python -m pip install -r requirements.txt
    start "" pythonw "src\media_transcriber.py" %*
    goto :eof
)
echo Python non trovato. Installa Media Transcriber con il setup in "release\".
pause
