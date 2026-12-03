# Scarica il modello faster-whisper large-v3-turbo (circa 1,6 GB) in models\whisper\large-v3-turbo
$dest = Join-Path $PSScriptRoot "..\models\whisper\large-v3-turbo"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$base = "https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main"
foreach ($f in "config.json","preprocessor_config.json","tokenizer.json","vocabulary.json","model.bin") {
    Write-Host "Scarico $f..."
    curl.exe -L --fail -o "$dest\$f" "$base/$f"
}
