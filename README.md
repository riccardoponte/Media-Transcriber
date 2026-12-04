<p align="center"><img src="assets/logo.svg" width="96" alt="Media Transcriber"></p>

# Media Transcriber 1.0.0

**Media Transcriber** è un'app desktop per Windows che trascrive **audio e video** in testo, interamente **in locale e offline**, con il modello **Whisper large-v3-turbo** (faster-whisper / CTranslate2) incluso nell'app. Segue lo stesso metodo della skill *guarda-video*: parlato trascritto con i tempi, filtro dei silenzi (VAD), e per i video fogli di fotogrammi a griglia con l'orario stampato su ogni riquadro.

| Funzione | Dettagli |
|---|---|
| Formati in ingresso | mp3, m4a, wav, ogg, opus, flac, aac, wma, amr, aiff · mp4, mov, mkv, webm, avi, m4v, wmv, 3gp, ts… |
| Motore | Whisper **large-v3-turbo** in locale (int8 su CPU, GPU CUDA opzionale), decodifica audio con PyAV a 16 kHz mono |
| Output per file | cartella `<nome> - trascrizione` con **Markdown** (metadati + trascrizione), **TXT** `[mm:ss-mm:ss]`, **SRT**, **VTT** opzionale e `riepilogo.json` |
| Video | fogli fotogrammi 3×3 (1 ogni 10 s → 2 al secondo) con scarto dei fotogrammi quasi identici; estrazione dei sottotitoli testuali incorporati in `.srt` |
| Lingue | rilevamento automatico o 19 lingue a scelta (italiano predefinito) |
| Privacy | nessuna connessione Internet, nessun servizio cloud: audio e testo restano sul PC |

## Installazione

Scarica `Media-Transcriber-Setup-1.0.0.exe` dalla pagina [Releases](../../releases) ed eseguilo. L'installazione è per l'utente corrente (nessun privilegio di amministratore) e comprende l'app, il modello Whisper (~1,6 GB) e FFmpeg: **non serve Python né alcun download successivo**. Durante il setup puoi aggiungere la voce **Trascrivi con Media Transcriber** al menu contestuale dei file audio/video.

## Uso

L'app si apre a tutto schermo sulla **schermata iniziale**: un'unica area di caricamento al centro.

1. Trascina file o cartelle sull'area (oppure cliccala per scegliere i file): l'app passa all'**area di lavoro**.
2. Nella colonna sinistra trovi la coda (**+ File**, **+ Cartella**, **Rimuovi**, **Svuota**, stato di ogni file) e le impostazioni: lingua, modello, precisione (Veloce / Bilanciata / Massima) su Automatico / CPU / GPU, formati, destinazione, filtro silenzi, tempi nel Markdown, fogli fotogrammi.
3. Premi **▶ Trascrivi**: il testo compare in tempo reale con i tempi; **Copia**, **Apri .md** e **Apri cartella** portano ai risultati, la scheda **Registro** mostra i dettagli dell'elaborazione.

## Interfaccia

Interfaccia "Dark Premium" con pannelli in vetro smerigliato, onde sonore animate e microanimazioni, scritta in HTML/CSS (`src/ui`) e mostrata con **pywebview** nel motore WebView2 già incluso in Windows 10/11: nessuna risorsa online. Le animazioni si riducono automaticamente se in Windows sono disattivati gli effetti di animazione.

Scorciatoie: `Ctrl+O` aggiungi file · `Ctrl+Invio` avvia/interrompi · `Canc` rimuovi dalla coda.

Riga di comando:

```powershell
& "Media Transcriber.exe" --self-test
& "Media Transcriber.exe" --cli intervista.mp3 --lingua it --out C:\Trascrizioni
& "Media Transcriber.exe" --cli video.mp4 --fotogrammi --fps 0.2
```

## Avviare dai sorgenti

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\tools\scarica_modello.ps1        # modello large-v3-turbo (~1,6 GB) in models\whisper
.\"Avvia Media Transcriber.bat"
```

`Avvia Media Transcriber.bat` è il launcher: usa l'exe compilato se presente, altrimenti l'app installata o i sorgenti. FFmpeg (per i fotogrammi) va in `bin\ffmpeg.exe`, oppure viene cercato nel PATH / in `imageio-ffmpeg`.

## Build

```powershell
.\build.ps1
```

Compila l'exe con PyInstaller (`build\MediaTranscriber.spec`), copia modello e FFmpeg in `dist\Media Transcriber` (versione portabile) e crea l'installer con Inno Setup (`build\MediaTranscriber.iss`) in `release\`.

## Struttura

```
src/transcriber_core.py   motore: modelli, decodifica, trascrizione, fotogrammi, output
src/media_transcriber.py  avvio, riga di comando e self-test
src/gui_webview.py        finestra, coda, impostazioni, drag & drop, ponte verso l'interfaccia
src/ui/                   interfaccia: index.html, styles.css (design system), app.js
assets/                   logo (SVG/PNG/ICO)
models/whisper/           modello large-v3-turbo (model.bin pubblicato come asset della release)
bin/ffmpeg.exe            FFmpeg portabile (asset della release)
scripts/                  menu contestuale Windows
build/                    spec PyInstaller e script Inno Setup
```

## Limiti

La trascrizione automatica può sbagliare nomi propri, numeri e termini rari. Whisper non distingue chi parla e, nei silenzi o sotto la musica, può ripetere o inventare frasi (il filtro VAD riduce il problema). Su CPU un file di un'ora richiede diversi minuti.

## Licenza

MIT. Il modello Whisper è di OpenAI (MIT); FFmpeg è distribuito secondo la sua licenza LGPL/GPL. Vedi [LICENSE](LICENSE).
