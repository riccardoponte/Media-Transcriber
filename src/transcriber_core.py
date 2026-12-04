"""Motore di trascrizione di Media Transcriber.

Segue lo stesso metodo della skill "guarda-video":
  * il parlato viene trascritto in locale con faster-whisper (modello
    large-v3-turbo incluso nell'app), con filtro VAD dei silenzi e tempi;
  * l'audio viene decodificato in mono 16 kHz con PyAV (niente servizi cloud);
  * per i video si possono estrarre i fotogrammi (1 al secondo di base),
    scartare quelli quasi identici e comporli in fogli a griglia con l'orario
    stampato su ogni riquadro;
  * i sottotitoli testuali incorporati vengono estratti in .srt.

Il modulo non dipende dalla GUI: lo usano sia l'interfaccia sia la riga di
comando (--cli).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional

APP_NAME = "Media Transcriber"
APP_VERSION = "1.0.0"

AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".wma",
             ".amr", ".aiff", ".aif", ".mka", ".weba", ".3ga"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv",
             ".mpg", ".mpeg", ".ts", ".mts", ".m2ts", ".3gp", ".ogv"}
MEDIA_EXT = AUDIO_EXT | VIDEO_EXT

LANGUAGES = [
    ("Rilevamento automatico", None), ("Italiano", "it"), ("Inglese", "en"),
    ("Spagnolo", "es"), ("Francese", "fr"), ("Tedesco", "de"),
    ("Portoghese", "pt"), ("Olandese", "nl"), ("Rumeno", "ro"),
    ("Polacco", "pl"), ("Russo", "ru"), ("Ucraino", "uk"), ("Arabo", "ar"),
    ("Cinese", "zh"), ("Giapponese", "ja"), ("Coreano", "ko"),
    ("Turco", "tr"), ("Greco", "el"), ("Svedese", "sv"), ("Hindi", "hi"),
]

# beam_size per profilo di qualità
QUALITY = {"Veloce": 1, "Bilanciata": 3, "Massima": 5}

SIZES = ["large-v3-turbo", "large-v3", "turbo", "large-v2", "large", "medium",
         "medium.en", "small", "small.en", "base", "base.en", "tiny", "tiny.en"]
RANK = {"large-v3": 9, "large-v3-turbo": 8, "turbo": 8, "large-v2": 7, "large": 7,
        "medium": 5, "medium.en": 5, "small": 3, "small.en": 3,
        "base": 2, "base.en": 2, "tiny": 1, "tiny.en": 1}


# --------------------------------------------------------------------------- #
# Percorsi
# --------------------------------------------------------------------------- #
def app_dir() -> str:
    """Cartella dell'app: accanto all'exe se compilata, la radice del progetto
    se avviata dai sorgenti."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource(*parts: str) -> str:
    """Risorsa in sola lettura (logo, icone) dentro il bundle."""
    base = getattr(sys, "_MEIPASS", None) or app_dir()
    p = os.path.join(base, *parts)
    if not os.path.exists(p):
        p = os.path.join(app_dir(), *parts)
    return p


def bundled_models_dir() -> str:
    return os.path.join(app_dir(), "models", "whisper")


def user_models_dir() -> str:
    d = os.environ.get("WHISPER_MODELLI") or "~/claude-modelli/whisper"
    return os.path.abspath(os.path.expanduser(d))


_data_dir: Optional[str] = None


def data_dir() -> str:
    """Cartella dei dati dell'app (impostazioni, cache dell'interfaccia).

    Modalità portatile: `data` accanto all'app, così la cartella si può copiare
    su una chiavetta o su un altro PC portandosi dietro tutto. Se la cartella
    dell'app non è scrivibile si ricade su %APPDATA%. MT_DATA_DIR la forza.
    """
    global _data_dir
    if _data_dir:
        return _data_dir
    cands = [os.environ.get("MT_DATA_DIR"), os.path.join(app_dir(), "data"), legacy_data_dir()]
    for d in filter(None, cands):
        try:
            os.makedirs(d, exist_ok=True)
            probe_file = os.path.join(d, ".scrivibile")
            with open(probe_file, "w"):
                pass
            os.remove(probe_file)
            _data_dir = d
            return d
        except OSError:
            continue
    _data_dir = legacy_data_dir()
    return _data_dir


def legacy_data_dir() -> str:
    """Posizione usata dalle versioni non portatili (%APPDATA%/Media Transcriber)."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME)


def settings_path() -> str:
    return os.path.join(data_dir(), "settings.json")


def webview2_runtime_dir() -> Optional[str]:
    """Runtime WebView2 "Fixed Version" incluso nella cartella dell'app, se presente."""
    d = os.path.join(app_dir(), "webview2")
    return d if os.path.isfile(os.path.join(d, "msedgewebview2.exe")) else None


_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def ffmpeg_exe() -> Optional[str]:
    for cand in (os.path.join(app_dir(), "bin", "ffmpeg.exe"),
                 os.path.join(app_dir(), "bin", "ffmpeg")):
        if os.path.isfile(cand):
            return cand
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=_NO_WINDOW)


# --------------------------------------------------------------------------- #
# Formattazione tempi
# --------------------------------------------------------------------------- #
def fmt(t: float) -> str:
    m, s = divmod(int(t), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def srt_t(t: float, sep: str = ",") -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


# --------------------------------------------------------------------------- #
# Modelli
# --------------------------------------------------------------------------- #
def _size_of(name: str) -> Optional[str]:
    n = name.lower().removesuffix("-ct2")
    for sz in SIZES:
        if n.endswith("-" + sz) or n.endswith("_" + sz) or n == sz:
            return sz
    return None


def _is_ct2(d: str) -> bool:
    return (os.path.isfile(os.path.join(d, "model.bin"))
            and os.path.isfile(os.path.join(d, "config.json")))


def _hf_hub() -> str:
    home = os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface")
    return os.environ.get("HF_HUB_CACHE") or os.path.join(home, "hub")


@dataclass
class ModelInfo:
    size: str
    path: str
    origin: str  # "incluso", "utente", "cache"

    @property
    def label(self) -> str:
        tag = {"incluso": "incluso nell'app", "utente": "cartella utente",
               "cache": "cache Hugging Face"}.get(self.origin, self.origin)
        return f"{self.size}  ·  {tag}"


def find_models() -> list[ModelInfo]:
    """Modelli faster-whisper (CTranslate2) presenti sul computer.
    Ordine: inclusi nell'app, ~/claude-modelli/whisper, cache Hugging Face."""
    found: list[ModelInfo] = []
    seen: set[str] = set()
    for base, origin in ((bundled_models_dir(), "incluso"),
                         (user_models_dir(), "utente"), (_hf_hub(), "cache")):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            d = os.path.join(base, name)
            if not os.path.isdir(d):
                continue
            if "whisper" not in name.lower() and _size_of(name) is None:
                continue
            snaps = os.path.join(d, "snapshots")
            cands = ([os.path.join(snaps, x) for x in os.listdir(snaps)]
                     if os.path.isdir(snaps) else [d])
            for c in cands:
                if _is_ct2(c):
                    real = os.path.normcase(os.path.realpath(c))
                    if real in seen:
                        continue
                    seen.add(real)
                    size = _size_of(name.replace("models--", "").split("--")[-1]) or name
                    found.append(ModelInfo(size, c, origin))
    order = {"incluso": 0, "utente": 1, "cache": 2}
    found.sort(key=lambda m: (order.get(m.origin, 3), -RANK.get(m.size, 0)))
    return found


def cuda_available() -> bool:
    try:
        import ctranslate2  # type: ignore
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


_model_cache: dict = {}
_model_lock = threading.Lock()


def load_model(path: str, device: str = "auto"):
    """Carica (e tiene in cache) un WhisperModel. device: auto | cpu | cuda."""
    from faster_whisper import WhisperModel  # import pesante: solo quando serve
    import numpy as np

    def compute_for(dev: str) -> str:
        try:
            import ctranslate2  # type: ignore
            ok = ctranslate2.get_supported_compute_types(dev)
        except Exception:
            ok = set()
        for c in (("float16", "int8_float16", "int8", "float32") if dev == "cuda"
                  else ("int8", "int8_float32", "float32")):
            if c in ok:
                return c
        return "int8" if dev == "cpu" else "float32"

    # "auto" = CPU (int8): affidabile ovunque. La GPU si usa solo se scelta
    # esplicitamente, con ricaduta sulla CPU se CUDA/cuBLAS non funzionano.
    tries = ["cuda", "cpu"] if device == "cuda" else ["cpu"]
    last_err: Optional[Exception] = None
    with _model_lock:
        for dev in tries:
            compute = compute_for(dev)
            key = (os.path.normcase(path), dev, compute)
            if key in _model_cache:
                return _model_cache[key], dev, compute
            try:
                _model_cache.clear()  # un solo modello in memoria alla volta
                threads = max(1, (os.cpu_count() or 4) - 1)
                m = WhisperModel(path, device=dev, compute_type=compute,
                                 cpu_threads=threads if dev == "cpu" else 0)
                if dev == "cuda":  # verifica che CUDA/cuBLAS funzionino davvero
                    segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32), language="en",
                                           beam_size=1, vad_filter=False)
                    list(segs)
                _model_cache[key] = m
                return m, dev, compute
            except Exception as e:  # GPU non utilizzabile: si passa alla CPU
                last_err = e
                _model_cache.clear()
        raise RuntimeError(f"impossibile caricare il modello: {last_err}")


# --------------------------------------------------------------------------- #
# Lettura media
# --------------------------------------------------------------------------- #
def probe(path: str) -> dict:
    """Metadati con PyAV: durata, tracce audio/video, sottotitoli, tag."""
    import av  # type: ignore
    info: dict = {"durata_s": None, "audio": False, "video": False, "sottotitoli": [],
                  "tag": {}, "dimensione": human_size(os.path.getsize(path)),
                  "formato": None}
    with av.open(path) as c:
        info["formato"] = c.format.long_name or c.format.name
        if c.duration and c.duration > 0:
            info["durata_s"] = round(c.duration / 1e6, 2)
        info["tag"] = {k: v for k, v in dict(c.metadata).items()
                       if k.lower() in ("title", "artist", "album", "date",
                                        "creation_time", "comment", "genre")}
        a = next((s for s in c.streams if s.type == "audio"), None)
        if a is not None:
            info.update(audio=True, codec_audio=a.codec_context.name,
                        canali=a.channels, frequenza_hz=a.sample_rate)
        def _cover(s) -> bool:  # copertina di un mp3/m4a: non è un video
            try:
                return bool(s.disposition & av.stream.Disposition.attached_pic)
            except Exception:
                return False
        v = next((s for s in c.streams if s.type == "video" and not _cover(s)), None)
        if v is not None:
            info.update(video=True, codec_video=v.codec_context.name,
                        larghezza=v.width, altezza=v.height,
                        fps=round(float(v.average_rate), 2) if v.average_rate else None)
        info["sottotitoli"] = [
            {"indice": i, "lingua": st.metadata.get("language"),
             "codec": st.codec_context.name if st.codec_context else None}
            for i, st in enumerate(c.streams.subtitles)]
    return info


def decode_audio(path: str, rate: int = 16000, cancel: Optional[threading.Event] = None):
    """Decodifica in float32 mono 16 kHz con PyAV (come la skill: evita il bug
    metadata_errors di faster-whisper 1.2.1 con PyAV 19)."""
    import av  # type: ignore
    import numpy as np
    parts = []
    with av.open(path) as c:
        stream = next(s for s in c.streams if s.type == "audio")
        res = av.AudioResampler(format="s16", layout="mono", rate=rate)
        for frame in c.decode(stream):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            frame.pts = None
            parts += [f.to_ndarray().reshape(-1) for f in res.resample(frame)]
        parts += [f.to_ndarray().reshape(-1) for f in res.resample(None)]
    if not parts:
        raise ValueError("nessun campione audio")
    return np.concatenate(parts).astype(np.float32) / 32768.0


# --------------------------------------------------------------------------- #
# Fotogrammi (fogli a griglia)
# --------------------------------------------------------------------------- #
_FONTS = ["C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/seguisb.ttf",
          "C:/Windows/Fonts/arialbd.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]


def _font(size: int):
    from PIL import ImageFont
    for p in _FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def extract_frames(video: str, out: str, fps: float = 1.0, grid: str = "3x3",
                   width: int = 512, threshold: float = 2.0,
                   cancel: Optional[threading.Event] = None,
                   log: Callable[[str], None] = lambda s: None) -> dict:
    """Estrae i fotogrammi e compone i fogli a griglia con l'orario."""
    from PIL import Image, ImageChops, ImageDraw, ImageStat
    ff = ffmpeg_exe()
    if not ff:
        raise RuntimeError("ffmpeg non trovato: impossibile estrarre i fotogrammi")
    frames_dir = os.path.join(out, "frame")
    sheets_dir = os.path.join(out, "fogli")
    for d in (frames_dir, sheets_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)
    vf = f"fps={fps},scale='min({width * 2},iw)':-2"
    r = run([ff, "-v", "error", "-y", "-i", video, "-vf", vf, "-q:v", "3",
             os.path.join(frames_dir, "f_%06d.jpg")])
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr.strip()[-300:])
    files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))
    if not files:
        raise RuntimeError("nessun fotogramma estratto")

    def diff(a, b):
        ta = a.convert("L").resize((64, 36))
        tb = b.convert("L").resize((64, 36))
        return ImageStat.Stat(ImageChops.difference(ta, tb)).mean[0]

    frames, prev, dropped = [], None, 0
    for i, f in enumerate(files):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        t = i / fps
        src = os.path.join(frames_dir, f)
        img = Image.open(src)
        img.load()
        if prev is not None and diff(prev, img) < threshold:
            os.remove(src)
            dropped += 1
            frames[-1]["fino_a"] = round(t, 2)
            continue
        name = f"t{int(round(t)):06d}s.jpg" if fps <= 1 else f"t{t:010.2f}s.jpg"
        dst = os.path.join(frames_dir, name)
        os.replace(src, dst)
        frames.append({"t": round(t, 2), "file": dst, "fino_a": round(t, 2)})
        prev = img

    cols, rows = (int(x) for x in grid.lower().split("x"))
    per = cols * rows
    first = Image.open(frames[0]["file"])
    th = max(1, round(width * first.height / first.width))
    font = _font(max(14, width // 22))
    pad = 6
    sheets = []
    for s in range(0, len(frames), per):
        chunk = frames[s:s + per]
        nr = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * width + (cols + 1) * pad,
                                  nr * th + (nr + 1) * pad), (11, 16, 32))
        draw = ImageDraw.Draw(sheet)
        for k, fr in enumerate(chunk):
            im = Image.open(fr["file"]).convert("RGB").resize((width, th))
            x = pad + (k % cols) * (width + pad)
            y = pad + (k // cols) * (th + pad)
            sheet.paste(im, (x, y))
            label = fmt(fr["t"])
            if fr["fino_a"] > fr["t"]:
                label += f"-{fmt(fr['fino_a'])}"
            bb = draw.textbbox((0, 0), label, font=font)
            bw, bh = bb[2] - bb[0], bb[3] - bb[1]
            draw.rectangle([x, y, x + bw + 12, y + bh + 12], fill=(11, 16, 32))
            draw.text((x + 6, y + 6 - bb[1]), label, font=font, fill=(34, 211, 238))
        p = os.path.join(sheets_dir, f"foglio_{len(sheets) + 1:03d}.jpg")
        sheet.save(p, quality=85)
        sheets.append({"file": p, "da": chunk[0]["t"], "a": chunk[-1]["fino_a"],
                       "frame": len(chunk)})
    log(f"Fotogrammi: {len(files)} estratti, {len(frames)} tenuti, "
        f"{dropped} quasi identici scartati, {len(sheets)} fogli")
    return {"frame_estratti": len(files), "frame_tenuti": len(frames),
            "scartati": dropped, "fogli": sheets, "cartella_frame": frames_dir}


def extract_subtitles(video: str, out: str, subs: list[dict]) -> list[str]:
    ff = ffmpeg_exe()
    res = []
    if not ff:
        return res
    for st in subs:
        if st.get("codec") in ("dvd_subtitle", "hdmv_pgs_subtitle", "dvb_subtitle"):
            continue  # sottotitoli immagine: non convertibili in .srt
        dst = os.path.join(out, f"sottotitoli_{st['indice']}_{st.get('lingua') or 'und'}.srt")
        r = run([ff, "-v", "error", "-y", "-i", video, "-map", f"0:s:{st['indice']}", dst])
        if r.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 0:
            res.append(dst)
    return res


# --------------------------------------------------------------------------- #
# Trascrizione
# --------------------------------------------------------------------------- #
class Cancelled(Exception):
    pass


@dataclass
class Options:
    model_path: str
    model_size: str = "large-v3-turbo"
    language: Optional[str] = None
    quality: str = "Bilanciata"
    vad: bool = True
    device: str = "auto"
    formats: tuple = ("md", "txt", "testo", "srt")
    frames: bool = False
    frames_fps: float = 1.0
    frames_grid: str = "3x3"
    output_dir: Optional[str] = None  # None = accanto al file
    timestamps_in_md: bool = True


@dataclass
class Result:
    source: str
    out_dir: str
    language: Optional[str] = None
    language_prob: float = 0.0
    duration: Optional[float] = None
    segments: list = field(default_factory=list)
    files: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)
    frames: Optional[dict] = None
    subtitles: list = field(default_factory=list)
    elapsed: float = 0.0
    model: str = ""
    device: str = ""

    @property
    def text(self) -> str:
        return "\n".join(f"[{fmt(a)}-{fmt(b)}] {t}" for a, b, t in self.segments)


def unique_dir(path: str) -> str:
    if not os.path.exists(path):
        return path
    i = 2
    while os.path.exists(f"{path} ({i})"):
        i += 1
    return f"{path} ({i})"


def transcribe_file(path: str, opts: Options,
                    on_progress: Callable[[float, str], None] = lambda p, s: None,
                    on_segment: Callable[[float, float, str], None] = lambda a, b, t: None,
                    log: Callable[[str], None] = lambda s: None,
                    cancel: Optional[threading.Event] = None) -> Result:
    import time
    t0 = time.time()
    cancel = cancel or threading.Event()
    path = os.path.abspath(path)
    base = os.path.splitext(os.path.basename(path))[0]

    on_progress(0.01, "Analisi del file…")
    info = probe(path)
    log(f"{os.path.basename(path)}: {info.get('formato')}, "
        f"durata {fmt(info['durata_s']) if info.get('durata_s') else 'n/d'}, "
        f"audio={'sì' if info['audio'] else 'no'}, video={'sì' if info['video'] else 'no'}")

    parent = opts.output_dir or os.path.dirname(path)
    out = unique_dir(os.path.join(parent, f"{base} - trascrizione"))
    os.makedirs(out, exist_ok=True)
    res = Result(source=path, out_dir=out, info=info, duration=info.get("durata_s"))

    # Fotogrammi (solo video)
    if info["video"] and opts.frames:
        on_progress(0.03, "Estrazione fotogrammi…")
        try:
            res.frames = extract_frames(path, out, fps=opts.frames_fps,
                                        grid=opts.frames_grid, cancel=cancel, log=log)
        except Cancelled:
            raise
        except Exception as e:
            log(f"Fotogrammi non disponibili: {e}")
    if info["video"] and info["sottotitoli"]:
        res.subtitles = extract_subtitles(path, out, info["sottotitoli"])
        if res.subtitles:
            log(f"Sottotitoli incorporati estratti: {len(res.subtitles)}")

    if not info["audio"]:
        log("Il file non contiene una traccia audio: nessun parlato da trascrivere.")
        res.elapsed = time.time() - t0
        write_outputs(res, opts)
        on_progress(1.0, "Completato (nessuna traccia audio)")
        return res

    on_progress(0.06, "Caricamento del modello Whisper…")
    model, device, compute = load_model(opts.model_path, opts.device)
    res.model, res.device = opts.model_size, f"{device} ({compute})"
    if cancel.is_set():
        raise Cancelled()

    on_progress(0.10, "Decodifica dell'audio…")
    audio = decode_audio(path, cancel=cancel)
    duration = len(audio) / 16000.0
    res.duration = res.duration or round(duration, 2)

    on_progress(0.12, "Trascrizione in corso…")
    beam = QUALITY.get(opts.quality, 3)
    segments, winfo = model.transcribe(
        audio, language=opts.language, vad_filter=opts.vad, beam_size=beam,
        best_of=max(1, beam), condition_on_previous_text=False,
        vad_parameters={"min_silence_duration_ms": 500} if opts.vad else None)
    res.language = winfo.language
    res.language_prob = float(getattr(winfo, "language_probability", 0.0) or 0.0)
    log(f"Lingua: {winfo.language} ({res.language_prob:.0%}) · modello {opts.model_size} su {res.device}")
    for s in segments:
        if cancel.is_set():
            raise Cancelled()
        text = s.text.strip()
        if not text:
            continue
        res.segments.append((s.start, s.end, text))
        on_segment(s.start, s.end, text)
        frac = min(1.0, s.end / duration) if duration else 0
        on_progress(0.12 + 0.86 * frac, f"Trascrizione {fmt(s.end)} / {fmt(duration)}")

    res.elapsed = time.time() - t0
    write_outputs(res, opts)
    on_progress(1.0, "Completato")
    log(f"Completato in {fmt(res.elapsed)} · {len(res.segments)} segmenti · {out}")
    return res


# --------------------------------------------------------------------------- #
# File di output
# --------------------------------------------------------------------------- #
LANG_NAMES = {code: name for name, code in LANGUAGES if code}


def plain_paragraphs(segments, gap: float = 2.0) -> list[str]:
    """Testo unico senza tempi: unisce i segmenti in paragrafi e va a capo
    dopo una pausa più lunga di `gap` secondi."""
    paras, cur, prev_end = [], [], None
    for a, b, t in segments:
        if prev_end is not None and a - prev_end > gap and cur:
            paras.append(" ".join(cur))
            cur = []
        cur.append(t)
        prev_end = b
    if cur:
        paras.append(" ".join(cur))
    return paras


def write_outputs(res: Result, opts: Options) -> None:
    out = res.out_dir
    name = os.path.splitext(os.path.basename(res.source))[0]
    segs = res.segments

    if "txt" in opts.formats:
        p = os.path.join(out, "trascrizione.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(f"# lingua: {res.language}\n")
            for a, b, t in segs:
                fh.write(f"[{fmt(a)}-{fmt(b)}] {t}\n")
        res.files["txt"] = p
    if "testo" in opts.formats:
        p = os.path.join(out, "testo.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("\n\n".join(plain_paragraphs(segs)) + "\n")
        res.files["testo"] = p
    if "srt" in opts.formats:
        p = os.path.join(out, "trascrizione.srt")
        with open(p, "w", encoding="utf-8") as fh:
            for i, (a, b, t) in enumerate(segs, 1):
                fh.write(f"{i}\n{srt_t(a)} --> {srt_t(b)}\n{t}\n\n")
        res.files["srt"] = p
    if "vtt" in opts.formats:
        p = os.path.join(out, "trascrizione.vtt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("WEBVTT\n\n")
            for a, b, t in segs:
                fh.write(f"{srt_t(a, '.')} --> {srt_t(b, '.')}\n{t}\n\n")
        res.files["vtt"] = p
    if "md" in opts.formats:
        p = os.path.join(out, f"{name}.md")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(markdown(res, opts))
        res.files["md"] = p

    summary = {
        "app": f"{APP_NAME} {APP_VERSION}",
        "file": res.source, "cartella_output": out,
        "info": res.info, "lingua": res.language,
        "probabilita_lingua": round(res.language_prob, 3),
        "modello": res.model, "dispositivo": res.device,
        "segmenti": len(segs), "tempo_elaborazione_s": round(res.elapsed, 1),
        "file_generati": res.files, "fotogrammi": res.frames,
        "sottotitoli_srt": res.subtitles,
        "data": _dt.datetime.now().isoformat(timespec="seconds"),
    }
    with open(os.path.join(out, "riepilogo.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    res.files["json"] = os.path.join(out, "riepilogo.json")


def markdown(res: Result, opts: Options) -> str:
    i = res.info
    name = os.path.basename(res.source)
    lines = [f"# Trascrizione — {name}", ""]
    rows = [("File", name), ("Formato", i.get("formato") or "n/d"),
            ("Durata", fmt(res.duration) if res.duration else "n/d"),
            ("Dimensione", i.get("dimensione", "n/d"))]
    if i.get("video"):
        rows.append(("Video", f"{i.get('larghezza')}×{i.get('altezza')} · "
                              f"{i.get('codec_video')} · {i.get('fps') or '?'} fps"))
    if i.get("audio"):
        rows.append(("Audio", f"{i.get('codec_audio')} · {i.get('canali')} can. · "
                              f"{i.get('frequenza_hz')} Hz"))
    for k, v in (i.get("tag") or {}).items():
        rows.append((k.capitalize(), str(v)))
    if res.language:
        rows.append(("Lingua rilevata", f"{LANG_NAMES.get(res.language, res.language)} "
                                        f"(`{res.language}`, {res.language_prob:.0%})"))
    if res.model:
        rows.append(("Modello", f"Whisper {res.model} (faster-whisper, locale) · {res.device}"))
    rows.append(("Elaborato il", _dt.datetime.now().strftime("%d/%m/%Y %H:%M")))
    lines += ["| Campo | Valore |", "|---|---|"]
    lines += [f"| {k} | {str(v).replace('|', '/')} |" for k, v in rows]
    lines.append("")

    if res.frames and res.frames.get("fogli"):
        lines += ["## Fotogrammi", "",
                  f"{res.frames['frame_tenuti']} fotogrammi distinti "
                  f"({res.frames['scartati']} quasi identici scartati), "
                  f"raccolti in {len(res.frames['fogli'])} fogli.", ""]
        for k, sh in enumerate(res.frames["fogli"], 1):
            rel = os.path.relpath(sh["file"], res.out_dir).replace("\\", "/")
            lines.append(f"![Foglio {k} · {fmt(sh['da'])}-{fmt(sh['a'])}](<{rel}>)")
        lines.append("")
    if res.subtitles:
        lines += ["## Sottotitoli incorporati", ""]
        lines += [f"- `{os.path.basename(s)}`" for s in res.subtitles]
        lines.append("")

    lines += ["## Trascrizione", ""]
    if not i.get("audio"):
        lines.append("*Il file non contiene una traccia audio.*")
    elif not res.segments:
        lines.append("*Nessun parlato riconosciuto.*")
    elif opts.timestamps_in_md:
        for a, b, t in res.segments:
            lines.append(f"**[{fmt(a)}–{fmt(b)}]** {t}  ")
    else:
        for para in plain_paragraphs(res.segments):
            lines += [para, ""]
    lines += ["", "---", "",
              "> Trascrizione automatica generata in locale con Whisper: nomi propri, "
              "numeri e termini rari possono contenere errori. Whisper non distingue "
              "chi parla e può ripetere o inventare frasi nei silenzi o sotto la musica.",
              ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Diagnostica
# --------------------------------------------------------------------------- #
def self_test() -> dict:
    rep: dict = {"app": f"{APP_NAME} {APP_VERSION}", "cartella_app": app_dir()}
    ok = True
    try:
        import av, ctranslate2, faster_whisper, numpy, onnxruntime  # noqa: F401
        from PIL import Image  # noqa: F401
        rep["librerie"] = {"faster_whisper": faster_whisper.__version__,
                           "ctranslate2": ctranslate2.__version__, "av": av.__version__,
                           "onnxruntime": onnxruntime.__version__}
    except Exception as e:
        rep["librerie"] = f"ERRORE: {e}"
        ok = False
    rep["ffmpeg"] = ffmpeg_exe()
    models = find_models()
    rep["modelli"] = [m.__dict__ for m in models]
    rep["modello_incluso"] = any(m.origin == "incluso" for m in models)
    rep["cuda"] = cuda_available()
    rep["cartella_dati"] = data_dir()
    rep["webview2"] = webview2_runtime_dir() or "runtime di Windows"
    ok = ok and bool(models)
    rep["stato"] = "OK" if ok else "ERRORE"
    return rep
