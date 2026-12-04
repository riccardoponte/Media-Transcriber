# Aggiunge "Trascrivi con Media Transcriber" al menu contestuale dei file audio e video.
# Solo per l'utente corrente (HKCU), senza privilegi di amministratore.
# La voce punta all'exe che si trova NELLA STESSA CARTELLA di questo script:
# se in seguito sposti la cartella dell'app, rieseguilo dalla nuova posizione.
param([string]$AppExe = (Join-Path $PSScriptRoot "Media Transcriber.exe"))

if (-not (Test-Path -LiteralPath $AppExe)) {
    Write-Host "ERRORE: non trovo '$AppExe'." -ForegroundColor Red
    Write-Host "Esegui questo script dalla cartella che contiene 'Media Transcriber.exe'."
    exit 1
}
$AppExe = (Resolve-Path -LiteralPath $AppExe).Path
$exts = ".mp3",".m4a",".wav",".ogg",".opus",".flac",".aac",".wma",".amr",".mp4",".mov",".mkv",".webm",".avi",".m4v",".wmv",".3gp"
foreach ($e in $exts) {
    $k = "HKCU:\Software\Classes\SystemFileAssociations\$e\shell\MediaTranscriber"
    New-Item -Path "$k\command" -Force | Out-Null
    Set-ItemProperty -Path $k -Name "(default)" -Value "Trascrivi con Media Transcriber"
    Set-ItemProperty -Path $k -Name "Icon" -Value "`"$AppExe`",0"
    Set-ItemProperty -Path "$k\command" -Name "(default)" -Value "`"$AppExe`" `"%1`""
}
Write-Host "Voce 'Trascrivi con Media Transcriber' aggiunta per $($exts.Count) estensioni." -ForegroundColor Green
Write-Host "Punta a: $AppExe"
