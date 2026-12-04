# Build completa: exe (PyInstaller) + copia modello/ffmpeg + installer (Inno Setup)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller
.\.venv\Scripts\python tools\make_logo.py
.\.venv\Scripts\python -m PyInstaller build\MediaTranscriber.spec --noconfirm --distpath dist --workpath build\work
# modello e ffmpeg accanto all'exe (versione portabile in dist\)
$app = "dist\Media Transcriber"
if (-not (Test-Path models\whisper\large-v3-turbo\model.bin)) { & .\tools\scarica_modello.ps1 }
New-Item -ItemType Directory -Force "$app\models\whisper", "$app\bin" | Out-Null
Copy-Item -Recurse -Force models\whisper\large-v3-turbo "$app\models\whisper\"
Copy-Item -Force bin\ffmpeg.exe "$app\bin\"
Copy-Item -Force scripts\* $app
& "$app\Media Transcriber.exe" --self-test | Out-Null
Get-Content "$app\self_test.json" -ErrorAction SilentlyContinue
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    # percorso corto (unita' virtuale) per evitare il limite di 260 caratteri di Windows
    $drv = (68..90 | ForEach-Object { [char]$_ + ":" } | Where-Object { -not (Test-Path "$_\") } | Select-Object -Last 1)
    subst $drv $PSScriptRoot
    try { & $iscc "$drv\build\MediaTranscriber.iss" } finally { subst $drv /D }
} else { Write-Warning "Inno Setup non trovato: installer non creato." }
# versione portatile (ZIP) per la release GitHub
.\.venv\Scripts\python tools\make_portable_zip.py
