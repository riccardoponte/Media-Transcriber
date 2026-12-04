<p align="center"><img src="assets/logo.svg" width="96" alt="Media Transcriber"></p>

<p align="center"><a href="README.md">Italiano</a> · <b>English</b></p>

# Media Transcriber 1.0.0

**Media Transcriber** is a Windows desktop app that transcribes **audio and video** to text, entirely **locally and offline**, using the **Whisper large-v3-turbo** model (faster-whisper / CTranslate2) bundled with the app. It follows the same method as the *guarda-video* skill: speech transcribed with timestamps, silence filtering (VAD), and for videos, grid contact sheets of frames with the time printed on every tile.

| Feature | Details |
|---|---|
| Input formats | mp3, m4a, wav, ogg, opus, flac, aac, wma, amr, aiff · mp4, mov, mkv, webm, avi, m4v, wmv, 3gp, ts… |
| Engine | Whisper **large-v3-turbo** running locally (int8 on CPU, optional CUDA GPU), audio decoded with PyAV to 16 kHz mono |
| Output per file | a `<name> - trascrizione` folder with **Markdown** (metadata + transcript), **TXT** `[mm:ss-mm:ss]`, **Plain text** in paragraphs without timestamps (`testo.txt`), **SRT**, optional **VTT** and `riepilogo.json` |
| Video | 3×3 frame contact sheets (from 1 every 10 s up to 2 per second), near-duplicate frames dropped; embedded text subtitles extracted to `.srt` |
| Languages | automatic detection or 19 selectable languages (Italian by default) |
| Privacy | no Internet connection, no cloud service: audio and text never leave your PC |

> The user interface is in Italian.

## Install or portable version

From the [Releases](../../releases) page you can download:

- **`Media-Transcriber-Portable-1.0.0.zip`**: extract the folder anywhere (even onto a USB stick) and run `Media Transcriber.exe`. Nothing to install.
- **`Media-Transcriber-Setup-1.0.0.exe`**: classic installer with Start menu shortcuts.

### What is in the folder (100% portable)

| Path | Contents |
|---|---|
| `Media Transcriber.exe` | the app |
| `_internal\` | **Python 3.14** (`python314.dll`, standard library in `base_library.zip`), faster-whisper, CTranslate2, PyAV, ONNX Runtime, Pillow, pywebview, Visual C++ runtime and the user interface (`ui\`) |
| `models\whisper\large-v3-turbo\` | Whisper model (~1.6 GB) |
| `bin\ffmpeg.exe` | portable FFmpeg |
| `data\` | settings and interface cache, created on first launch: they travel with the app |
| `*.cmd` / `*.ps1` | add or remove the right-click menu entry |

Always move or copy **the whole folder**: the exe alone will not start, because it needs `_internal`, `models` and `bin` next to it. The only component taken from Windows is Microsoft Edge **WebView2** (already included in Windows 11 and up-to-date Windows 10); on a PC without it, put the WebView2 "Fixed Version" runtime in a `webview2` subfolder next to the exe and the app will use it automatically.

The installer installs for the current user only (no administrator rights) and includes the app, the Whisper model (~1.6 GB) and FFmpeg: **no Python and no further downloads needed**. During setup you can add a **Trascrivi con Media Transcriber** ("Transcribe with Media Transcriber") entry to the right-click menu of audio/video files; in the portable version, add it with `Aggiungi al menu contestuale.cmd` (the entry points to the exe in that folder: if you move the folder, run it again).

## Usage

The app opens full screen on the **home screen**: a single upload area in the middle.

1. Drag files or folders onto the area (or click it to pick files): the app switches to the **workspace**.
2. The left column holds the queue (**+ File**, **+ Cartella**, **Rimuovi**, **Svuota**, status of each file). The **gear** button at the top right opens the settings: language, model, accuracy (Fast / Balanced / Maximum) on Automatic / CPU / GPU, output formats, destination, silence filter, timestamps in Markdown, frame contact sheets.
3. Press **▶ Trascrivi** (Transcribe): text appears in real time; the **Con tempi / Testo unico** switch shows sentences with timestamps or continuous text in paragraphs; **Copia**, **Apri .md** and **Apri cartella** take you to the results, and the **Registro** (log) tab shows processing details.

## Interface

"Dark Premium" interface with frosted-glass panels, animated sound waves and micro-animations, written in HTML/CSS (`src/ui`) and displayed with **pywebview** in the WebView2 engine built into Windows 10/11: no online resources. Animations are automatically reduced when Windows animation effects are turned off.

Shortcuts: `Ctrl+O` add files · `Ctrl+Enter` start/stop · `Del` remove from queue · `Ctrl+,` settings · `Esc` close settings.

Command line:

```powershell
& "Media Transcriber.exe" --self-test
& "Media Transcriber.exe" --cli interview.mp3 --lingua en --out C:\Transcripts
& "Media Transcriber.exe" --cli video.mp4 --fotogrammi --fps 0.2
```

## Run from source

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\tools\scarica_modello.ps1        # large-v3-turbo model (~1.6 GB) into models\whisper
.\"Avvia Media Transcriber.bat"
```

`Avvia Media Transcriber.bat` is the launcher: it uses the compiled exe if present, otherwise the installed app or the sources. FFmpeg (for frames) goes in `bin\ffmpeg.exe`, otherwise it is looked up on the PATH / in `imageio-ffmpeg`.

## Build

```powershell
.\build.ps1
```

Compiles the exe with PyInstaller (`build\MediaTranscriber.spec`), copies the model, FFmpeg and scripts into `dist\Media Transcriber` (portable version), and creates the installer with Inno Setup (`build\MediaTranscriber.iss`) and the portable ZIP (`tools\make_portable_zip.py`) in `release\`.

## Project layout

```
src/transcriber_core.py   engine: models, decoding, transcription, frames, output
src/media_transcriber.py  startup, command line and self-test
src/gui_webview.py        window, queue, settings, drag & drop, bridge to the interface
src/ui/                   interface: index.html, styles.css (design system), app.js
assets/                   logo (SVG/PNG/ICO)
models/whisper/           large-v3-turbo model (model.bin is downloaded with tools/scarica_modello.ps1)
bin/ffmpeg.exe            portable FFmpeg (release asset)
scripts/                  Windows right-click menu (.ps1 and .cmd) and LEGGIMI.txt for the portable version
build/                    PyInstaller spec and Inno Setup script
```

## Limitations

Automatic transcription can get proper names, numbers and rare terms wrong. Whisper does not tell speakers apart and, during silence or under music, it may repeat or invent sentences (the VAD filter reduces this). On CPU, a one-hour file takes several minutes.

## License

MIT. The Whisper model is by OpenAI (MIT); FFmpeg is distributed under its own LGPL/GPL license. See [LICENSE](LICENSE).
