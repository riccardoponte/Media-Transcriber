# Rimuove la voce "Trascrivi con Media Transcriber" dal menu contestuale (utente corrente).
$exts = ".mp3",".m4a",".wav",".ogg",".opus",".flac",".aac",".wma",".amr",".mp4",".mov",".mkv",".webm",".avi",".m4v",".wmv",".3gp"
foreach ($e in $exts) {
    Remove-Item -Path "HKCU:\Software\Classes\SystemFileAssociations\$e\shell\MediaTranscriber" -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host "Voce di menu rimossa." -ForegroundColor Green
