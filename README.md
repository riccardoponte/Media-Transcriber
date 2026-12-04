<p align="center"><img src="assets/logo.svg" width="96" alt="Media Transcriber"></p>

<p align="center"><b>Italiano</b> · <a href="README.en.md">English</a></p>

# Media Transcriber 1.0.0

**Media Transcriber** è un'app desktop per Windows che trascrive **audio e video** in testo, interamente **in locale e offline**, con il modello **Whisper large-v3-turbo** (faster-whisper / CTranslate2) incluso nell'app. Segue lo stesso metodo della skill *guarda-video*: parlato trascritto con i tempi, filtro dei silenzi (VAD), e per i video fogli di fotogrammi a griglia con l'orario stampato su ogni riquadro.

| Funzione | Dettagli |
|---|---|
| Formati in ingresso | mp3, m4a, wav, ogg, opus, flac, aac, wma, amr, aiff · mp4, mov, mkv, webm, avi, m4v, wmv, 3gp, ts… |
| Motore | Whisper **large-v3-turbo** in locale (int8 su CPU, GPU CUDA opzionale), decodifica audio con PyAV a 16 kHz mono |
| Output per file | cartella `<nome> - trascrizione` con **Markdown** (metadati + trascrizione), **TXT** `[mm:ss-mm:ss]`, **Testo unico** in paragrafi senza tempi (`testo.txt`), **SRT**, **VTT** opzionale e `riepilogo.json` |
| Video | fogli fotogrammi 3×3 (1 ogni 10 s → 2 al secondo) con scarto dei fotogrammi quasi identici; estrazione dei sottotitoli testuali incorporati in `.srt` |
| Lingue | rilevamento automatico o 19 lingue a scelta (italiano predefinito) |
| Privacy | nessuna connessione Internet, nessun servizio cloud: audio e testo restano sul PC |

## Installazione o versione portatile

Dalla pagina [Releases](../../releases) puoi scaricare:

- **`Media-Transcriber-Portable-1.0.0.zip`**: estrai la cartella dove vuoi (anche su una chiavetta) e avvia `Media Transcriber.exe`. Nessuna installazione.
- **`Media-Transcriber-Setup-1.0.0.exe`**: installer classico con collegamenti nel menu Start.

### Cosa c'è nella cartella (100% portatile)

| Percorso | Contenuto |
|---|---|
| `Media Transcriber.exe` | l'app |
| `_internal\` | **Python 3.14** (`python314.dll`, libreria standard in `base_library.zip`), faster-whisper, CTranslate2, PyAV, ONNX Runtime, Pillow, pywebview, runtime Visual C++ e l'interfaccia (`ui\`) |
| `models\whisper\large-v3-turbo\` | modello Whisper (~1,6 GB) |
| `bin\ffmpeg.exe` | FFmpeg portabile |
| `data\` | impostazioni e cache dell'interfaccia, create al primo avvio: viaggiano con l'app |
| `*.cmd` / `*.ps1` | aggiunta e rimozione della voce nel menu del tasto destro |

Sposta o copia **sempre l'intera cartella**: l'exe da solo non parte, perché ha bisogno di `_internal`, `models` e `bin` accanto. L'unico componente preso da Windows è Microsoft Edge **WebView2** (già presente in Windows 11 e nei Windows 10 aggiornati); per un PC che ne fosse privo basta mettere il runtime WebView2 "Fixed Version" in una sottocartella `webview2` accanto all'exe.

L'installazione è per l'utente corrente (nessun privilegio di amministratore) e comprende l'app, il modello Whisper (~1,6 GB) e FFmpeg: **non serve Python né alcun download successivo**. Durante il setup puoi aggiungere la voce **Trascrivi con Media Transcriber** al menu contestuale dei file audio/video; nella versione portatile si aggiunge con `Aggiungi al menu contestuale.cmd` (la voce punta all'exe di quella cartella: se la sposti, rieseguilo).

## Uso

L'app si apre a tutto schermo sulla **schermata iniziale**: un'unica area di caricamento al centro.

1. Trascina file o cartelle sull'area (oppure cliccala per scegliere i file): l'app passa all'**area di lavoro**.
2. Nella colonna sinistra trovi la coda (**+ File**, **+ Cartella**, **Rimuovi**, **Svuota**, stato di ogni file). L'**ingranaggio** in alto a destra apre le impostazioni: lingua, modello, precisione (Veloce / Bilanciata / Massima) su Automatico / CPU / GPU, formati, destinazione, filtro silenzi, tempi nel Markdown, fogli fotogrammi.
3. Premi **▶ Trascrivi**: il testo compare in tempo reale; il selettore **Con tempi / Testo unico** mostra le frasi con il minutaggio o un testo continuo in paragrafi; **Copia**, **Apri .md** e **Apri cartella** portano ai risultati, la scheda **Registro** mostra i dettagli dell'elaborazione.

## Interfaccia

Interfaccia "Dark Premium" con pannelli in vetro smerigliato, onde sonore animate e microanimazioni, scritta in HTML/CSS (`src/ui`) e mostrata con **pywebview** nel motore WebView2 già incluso in Windows 10/11: nessuna risorsa online. Le animazioni si riducono automaticamente se in Windows sono disattivati gli effetti di animazione.

Scorciatoie: `Ctrl+O` aggiungi file · `Ctrl+Invio` avvia/interrompi · `Canc` rimuovi dalla coda · `Ctrl+,` impostazioni · `Esc` chiude le impostazioni.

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

Compila l'exe con PyInstaller (`build\MediaTranscriber.spec`), copia modello, FFmpeg e script in `dist\Media Transcriber` (versione portatile), crea l'installer con Inno Setup (`build\MediaTranscriber.iss`) e lo ZIP portatile (`tools\make_portable_zip.py`) in `release\`.

## Struttura

```
src/transcriber_core.py   motore: modelli, decodifica, trascrizione, fotogrammi, output
src/media_transcriber.py  avvio, riga di comando e self-test
src/gui_webview.py        finestra, coda, impostazioni, drag & drop, ponte verso l'interfaccia
src/ui/                   interfaccia: index.html, styles.css (design system), app.js
assets/                   logo (SVG/PNG/ICO)
models/whisper/           modello large-v3-turbo (model.bin si scarica con tools/scarica_modello.ps1)
bin/ffmpeg.exe            FFmpeg portabile (asset della release)
scripts/                  menu contestuale Windows (.ps1 e .cmd) e LEGGIMI.txt della versione portatile
build/                    spec PyInstaller e script Inno Setup
```

## Limiti

La trascrizione automatica può sbagliare nomi propri, numeri e termini rari. Whisper non distingue chi parla e, nei silenzi o sotto la musica, può ripetere o inventare frasi (il filtro VAD riduce il problema). Su CPU un file di un'ora richiede diversi minuti.

## Licenza

MIT. Il modello Whisper è di OpenAI (MIT); FFmpeg è distribuito secondo la sua licenza LGPL/GPL. Vedi [LICENSE](LICENSE).
