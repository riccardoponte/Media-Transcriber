# Aggiunge "Trascrivi con Media Transcriber" al menu contestuale (utente corrente, senza admin)
param([string]$AppExe = (Join-Path $PSScriptRoot "Media Transcriber.exe"))
$exts = ".mp3",".m4a",".wav",".ogg",".opus",".flac",".aac",".wma",".amr",".mp4",".mov",".mkv",".webm",".avi",".m4v",".wmv",".3gp"
foreach ($e in $exts) {
    $k = "HKCU:\Software\Classes\SystemFileAssociations\$e\shell\MediaTranscriber"
    New-Item -Path "$k\command" -Force | Out-Null
    Set-ItemProperty -Path $k -Name "(default)" -Value "Trascrivi con Media Transcriber"
    Set-ItemProperty -Path $k -Name "Icon" -Value "`"$AppExe`",0"
    Set-ItemProperty -Path "$k\command" -Name "(default)" -Value "`"$AppExe`" `"%1`""
}
Write-Host "Voce di menu installata per $($exts.Count) estensioni."
