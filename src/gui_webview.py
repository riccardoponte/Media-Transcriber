"""Interfaccia grafica di Media Transcriber (pywebview + HTML/CSS in src/ui).

Il motore resta in transcriber_core.py; questo modulo gestisce la coda, le
impostazioni, i dialoghi di Windows, il drag & drop con percorsi completi e
inoltra all'interfaccia gli eventi della trascrizione.
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import traceback

import transcriber_core as core

DEVICES = {"Automatico": "auto", "CPU": "cpu", "GPU (CUDA)": "cuda"}
FPS_CHOICES = {"1 ogni 10 secondi": 0.1, "1 ogni 5 secondi": 0.2,
               "1 al secondo": 1.0, "2 al secondo": 2.0}
DEFAULTS = {
    "lingua": "Italiano", "qualita": "Bilanciata", "dispositivo": "Automatico",
    "vad": True, "fotogrammi": False, "fps": "1 al secondo", "tempi_md": True,
    "formati": ["md", "txt", "testo", "srt"], "vista": "tempi", "out_mode": "accanto",
    "out_dir": os.path.expanduser("~\\Documents"),
}


def ui_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base and os.path.isdir(os.path.join(base, "ui")):
        return os.path.join(base, "ui")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


# --------------------------------------------------------------------------- #
# Impostazioni
# --------------------------------------------------------------------------- #
def load_settings() -> dict:
    """Impostazioni salvate; se mancano nella cartella dati riprende quelle
    di una precedente installazione in %APPDATA%."""
    s = dict(DEFAULTS)
    legacy = os.path.join(core.legacy_data_dir(), "settings.json")
    for path in (core.settings_path(), legacy):
        try:
            with open(path, encoding="utf-8") as fh:
                s.update(json.load(fh))
            break
        except Exception:
            continue
    return s


def save_settings(d: dict) -> None:
    try:
        os.makedirs(os.path.dirname(core.settings_path()), exist_ok=True)
        with open(core.settings_path(), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Sistema
# --------------------------------------------------------------------------- #
def open_path(p: str) -> None:
    try:
        os.startfile(p)  # type: ignore[attr-defined]
    except Exception:
        subprocess.Popen(["explorer", p])


def set_clipboard(text: str) -> bool:
    """Copia testo Unicode negli appunti di Windows (CF_UNICODETEXT)."""
    if os.name != "nt":
        return False
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    data = text.encode("utf-16-le") + b"\0\0"
    for _ in range(5):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        return bool(u32.SetClipboardData(13, h))  # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


def reduced_motion() -> bool:
    """True se in Windows sono disattivati gli effetti di animazione."""
    if os.name != "nt":
        return False
    try:
        v = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0)  # SPI_GETCLIENTAREAANIMATION
        return not v.value
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# API esposta all'interfaccia
# --------------------------------------------------------------------------- #
class Api:
    def __init__(self, initial_files: list[str]):
        self._window = None
        self._lock = threading.RLock()
        self._items: list[dict] = []
        self._next_id = 1
        self._settings = load_settings()
        self._models = core.find_models()
        self._labels = [m.label for m in self._models]
        if self._settings.get("modello") not in self._labels and self._labels:
            self._settings["modello"] = self._labels[0]
        self._cancel = threading.Event()
        self._worker: threading.Thread | None = None
        self._events: "queue.Queue[dict]" = queue.Queue()
        self._ready = threading.Event()
        self._boot_log: list[dict] = []
        self._initial = initial_files
        threading.Thread(target=self._dispatch, daemon=True).start()

    # ---------------- eventi verso l'interfaccia ----------------
    def _emit(self, ev: dict) -> None:
        self._events.put(ev)

    def _dispatch(self) -> None:
        """Invia gli eventi a gruppi (max ~12 al secondo) per non rallentare la trascrizione."""
        self._ready.wait()
        while True:
            batch = [self._events.get()]
            time.sleep(0.08)
            while True:
                try:
                    batch.append(self._events.get_nowait())
                except queue.Empty:
                    break
            # tiene solo l'ultimo "progress" di ogni gruppo
            last_prog = max((i for i, e in enumerate(batch) if e["type"] == "progress"), default=-1)
            batch = [e for i, e in enumerate(batch) if e["type"] != "progress" or i == last_prog]
            try:
                if self._window is not None:
                    self._window.evaluate_js(f"MT.emitMany({json.dumps(batch, ensure_ascii=False)})")
            except Exception:
                pass

    def _log(self, text: str, tag: str = "dim") -> None:
        ev = {"type": "log", "text": text, "tag": tag, "time": time.strftime("%H:%M:%S")}
        if self._ready.is_set():
            self._emit(ev)
        else:
            self._boot_log.append(ev)

    # ---------------- serializzazione ----------------
    def _pub(self, it: dict) -> dict:
        return {k: it[k] for k in ("id", "path", "name", "kind", "size", "status", "info",
                                   "progress", "error", "duration")}

    def _snapshot(self) -> list[dict]:
        with self._lock:
            return [self._pub(i) for i in self._items]

    def _dest_label(self) -> str:
        if self._settings.get("out_mode") == "cartella":
            return self._settings.get("out_dir") or "Cartella scelta"
        return "Accanto al file originale"

    # ---------------- inizializzazione ----------------
    def init(self) -> dict:
        if not self._models:
            self._log("Nessun modello Whisper trovato. Copia 'large-v3-turbo' in "
                      f"{core.bundled_models_dir()}", "err")
        else:
            self._log("Modelli disponibili: " + ", ".join(self._labels), "ok")
        ff = core.ffmpeg_exe()
        self._log(f"ffmpeg: {ff or 'non trovato (fogli fotogrammi non disponibili)'}")
        if self._initial:
            self._add(self._initial)
            self._initial = []
        model = self._models[0].size if self._models else "nessun modello"
        cur = self._settings.get("modello")
        if cur in self._labels:
            model = self._models[self._labels.index(cur)].size
        return {
            "version": core.APP_VERSION, "models": self._labels,
            "model_pill": f"Whisper {model}",
            "languages": [n for n, _ in core.LANGUAGES], "qualities": list(core.QUALITY),
            "devices": list(DEVICES), "fps_choices": list(FPS_CHOICES),
            "settings": self._settings, "dest_label": self._dest_label(),
            "items": self._snapshot(), "log": self._boot_log,
            "reduced_motion": reduced_motion(),
        }

    def ui_ready(self) -> bool:
        self._ready.set()
        return True

    # ---------------- coda ----------------
    def _add(self, paths) -> dict:
        added = ignored = 0
        with self._lock:
            known = {os.path.normcase(i["path"]) for i in self._items}

            def add_one(p: str) -> None:
                nonlocal added, ignored
                p = os.path.abspath(p)
                if os.path.isdir(p):
                    for dp, _, fs in os.walk(p):
                        for f in sorted(fs):
                            if os.path.splitext(f)[1].lower() in core.MEDIA_EXT:
                                add_one(os.path.join(dp, f))
                    return
                if not os.path.isfile(p) or os.path.normcase(p) in known:
                    return
                ext = os.path.splitext(p)[1].lower()
                if ext not in core.MEDIA_EXT:
                    ignored += 1
                    self._log(f"Ignorato (formato non supportato): {os.path.basename(p)}", "err")
                    return
                self._items.append({
                    "id": self._next_id, "path": p, "name": os.path.basename(p),
                    "kind": "video" if ext in core.VIDEO_EXT else "audio",
                    "size": core.human_size(os.path.getsize(p)), "status": "attesa",
                    "info": "", "progress": 0.0, "error": None, "duration": None,
                    "result": None})
                self._next_id += 1
                known.add(os.path.normcase(p))
                added += 1

            for p in paths:
                if p:
                    add_one(p)
        if added:
            self._log(f"{added} file aggiunti alla coda")
        return {"items": self._snapshot(), "added": added, "ignored": ignored}

    def add_paths(self, paths: list) -> dict:
        return self._add(paths)

    def add_files_dialog(self) -> dict | None:
        exts = ";".join(f"*{e}" for e in sorted(core.MEDIA_EXT))
        import webview
        res = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True,
            file_types=(f"Audio e video ({exts})", "Tutti i file (*.*)"))
        return self._add(res) if res else {"items": self._snapshot(), "added": 0, "ignored": 0}

    def add_folder_dialog(self) -> dict | None:
        import webview
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return self._add(res) if res else {"items": self._snapshot(), "added": 0, "ignored": 0}

    def remove(self, ids: list) -> dict:
        with self._lock:
            if not self._running():
                ids = set(ids)
                self._items = [i for i in self._items if i["id"] not in ids]
        return {"items": self._snapshot()}

    def clear(self) -> dict:
        with self._lock:
            if not self._running():
                self._items.clear()
        return {"items": self._snapshot()}

    # ---------------- impostazioni ----------------
    def save_settings(self, s: dict) -> bool:
        self._settings.update(s or {})
        save_settings(self._settings)
        return True

    def choose_output(self) -> dict | None:
        import webview
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER,
                                              directory=self._settings.get("out_dir") or "")
        if res:
            self._settings.update(out_mode="cartella", out_dir=os.path.normpath(res[0]))
        elif self._settings.get("out_mode") == "cartella":
            if _ask_yes_no(self._window, "Salvare le trascrizioni accanto ai file originali?"):
                self._settings["out_mode"] = "accanto"
        save_settings(self._settings)
        return {"settings": self._settings, "label": self._dest_label()}

    # ---------------- risultati ----------------
    def _find(self, iid) -> dict | None:
        with self._lock:
            return next((i for i in self._items if i["id"] == iid), None)

    @staticmethod
    def _meta(r: core.Result) -> str:
        lang = core.LANG_NAMES.get(r.language or "", r.language or "n/d")
        return (f"{os.path.basename(r.source)}  ·  {core.fmt(r.duration or 0)}  ·  {lang}  ·  "
                f"{len(r.segments)} segmenti  ·  elaborato in {core.fmt(r.elapsed)}")

    def get_result(self, iid) -> dict | None:
        it = self._find(iid)
        r = it and it.get("result")
        if not r:
            return None
        return {"meta": self._meta(r), "audio": bool(r.info.get("audio")),
                "segments": [[core.fmt(a), t, round(a, 2), round(b, 2)] for a, b, t in r.segments],
                "files": r.files, "out_dir": r.out_dir}

    def open_result(self, iid, kind: str) -> dict:
        it = self._find(iid)
        r = it and it.get("result")
        if not r:
            return {"error": "Il file selezionato non ha ancora un risultato."}
        if kind == "dir":
            open_path(r.out_dir)
        else:
            p = r.files.get("md") or r.files.get("txt")
            if not p:
                return {"error": "Nessun file Markdown generato (formato disattivato)."}
            open_path(p)
        return {}

    def copy_text(self, text: str) -> bool:
        try:
            return set_clipboard(text)
        except Exception:
            return False

    # ---------------- trascrizione ----------------
    def _running(self) -> bool:
        return bool(self._worker and self._worker.is_alive())

    def _options(self) -> core.Options:
        s = self._settings
        m = self._models[self._labels.index(s["modello"])] if s.get("modello") in self._labels \
            else self._models[0]
        return core.Options(
            model_path=m.path, model_size=m.size,
            language=dict(core.LANGUAGES).get(s.get("lingua")),
            quality=s.get("qualita", "Bilanciata"), vad=bool(s.get("vad", True)),
            device=DEVICES.get(s.get("dispositivo"), "auto"),
            formats=tuple(s.get("formati") or ["md"]),
            frames=bool(s.get("fotogrammi")), frames_fps=FPS_CHOICES.get(s.get("fps"), 1.0),
            output_dir=None if s.get("out_mode") != "cartella" else s.get("out_dir"),
            timestamps_in_md=bool(s.get("tempi_md", True)))

    def start(self, force: bool = False) -> dict:
        if self._running():
            return {}
        if not self._models:
            return {"error": "Nessun modello Whisper trovato: copialo in "
                             f"{core.bundled_models_dir()}\\large-v3-turbo"}
        with self._lock:
            todo = [i for i in self._items if i["status"] in ("attesa", "errore", "annullato")]
            if not todo and self._items:
                if not _ask_yes_no(self._window, "Tutti i file sono già stati trascritti. Rifarli?"):
                    return {}
                todo = list(self._items)
        if not todo:
            return {"error": "La coda è vuota."}
        opts = self._options()
        self._cancel.clear()
        self._log(f"Avvio: {len(todo)} file · modello {opts.model_size} · qualità {opts.quality} · "
                  f"lingua {opts.language or 'automatica'} · {self._settings.get('dispositivo')}", "ok")
        self._worker = threading.Thread(target=self._work, args=(todo, opts), daemon=True)
        self._worker.start()
        self._emit({"type": "running", "value": True})
        return {}

    def stop(self) -> bool:
        self._cancel.set()
        return True

    def _update(self, it: dict, **kw) -> None:
        with self._lock:
            it.update(kw)
            pub = self._pub(it)
        self._emit({"type": "item", "item": pub})

    def _work(self, todo: list[dict], opts: core.Options) -> None:
        n = len(todo)
        ok = err = 0
        for k, it in enumerate(todo):
            if self._cancel.is_set():
                break
            self._update(it, status="corso", progress=0.0, error=None, info="")
            self._emit({"type": "start", "id": it["id"], "name": it["name"]})
            last = [0.0]

            def on_progress(p, s, it=it, k=k):
                overall = (k + p) / n
                self._emit({"type": "progress", "id": it["id"], "p": p, "overall": overall,
                            "text": f"[{k + 1}/{n}] {it['name']} — {s}"})
                if p - last[0] >= 0.01 or p >= 1:
                    last[0] = p
                    self._update(it, progress=p)

            try:
                res = core.transcribe_file(
                    it["path"], opts, on_progress=on_progress,
                    on_segment=lambda a, b, t, it=it: self._emit(
                        {"type": "segment", "id": it["id"], "ts": core.fmt(a), "text": t,
                         "a": round(a, 2), "b": round(b, 2)}),
                    log=self._log, cancel=self._cancel)
                it["result"] = res
                self._update(it, status="ok", progress=1.0,
                             duration=core.fmt(res.duration or 0),
                             info=f"{core.fmt(res.duration or 0)} · {len(res.segments)} seg.")
                self._emit({"type": "result", "id": it["id"], "meta": self._meta(res)})
                ok += 1
            except core.Cancelled:
                self._update(it, status="annullato", progress=0.0)
                self._log("Trascrizione interrotta dall'utente.", "err")
                break
            except Exception as e:
                err += 1
                msg = f"{type(e).__name__}: {e}"
                self._update(it, status="errore", error=msg)
                self._log(f"{it['name']}: {msg}", "err")
                self._log(traceback.format_exc(), "err")
        if self._cancel.is_set():
            self._emit({"type": "status", "state": "stop", "text": "Interrotto.", "pct": None})
        elif err:
            self._emit({"type": "status", "state": "error", "pct": 1.0,
                        "text": f"Fatto: {ok} completati, {err} con errori (vedi Registro)."})
        else:
            self._emit({"type": "status", "state": "ok", "pct": 1.0,
                        "text": f"Fatto: {ok} {'file trascritto' if ok == 1 else 'file trascritti'}."})
        self._emit({"type": "running", "value": False})

    # ---------------- drag & drop ----------------
    def _on_drop(self, e: dict) -> None:
        files = (e.get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        res = self._add(paths)
        self._emit({"type": "added", **res})


# --------------------------------------------------------------------------- #
# Finestra
# --------------------------------------------------------------------------- #
def _style_native_window(window) -> None:
    """Barra del titolo scura e icona dell'app (WinForms)."""
    if os.name != "nt":
        return
    try:
        form = window.native
        hwnd = int(str(form.Handle))
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)          # modalità scura
        cap = ctypes.c_int(0x00200D07)                                     # #070D20 in BGR
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), 4)          # colore barra
        txt = ctypes.c_int(0x00FFF5F1)
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt), 4)          # colore testo
    except Exception:
        pass
    try:
        ico = core.resource("assets", "app.ico")
        if os.path.isfile(ico):
            from System import Action  # type: ignore
            from System.Drawing import Icon  # type: ignore
            form = window.native
            form.Invoke(Action(lambda: setattr(form, "Icon", Icon(ico))))
    except Exception:
        pass


def _ask_yes_no(window, text: str) -> bool:
    """Domanda sì/no nativa (sicura da qualsiasi thread)."""
    try:
        hwnd = int(str(window.native.Handle))
    except Exception:
        hwnd = 0
    return ctypes.windll.user32.MessageBoxW(hwnd, text, core.APP_NAME, 0x24) == 6


def run_gui(initial_files: list[str]) -> None:
    import webview
    from webview.dom import DOMEventHandler

    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MediaTranscriber.App")
        except Exception:
            pass

    api = Api(initial_files)
    window = webview.create_window(
        core.APP_NAME, url=os.path.join(ui_dir(), "index.html"), js_api=api,
        width=1360, height=820, min_size=(1000, 640), background_color="#070D20",
        text_select=True, maximized=True)  # si apre a tutto schermo
    api._window = window

    def on_loaded():
        window.dom.document.events.drop += DOMEventHandler(api._on_drop, True, True)

    def on_shown():
        _style_native_window(window)

    def on_closing():
        if api._running():
            if not _ask_yes_no(window, "Una trascrizione è in corso. Uscire comunque?"):
                return False
            api._cancel.set()
        save_settings(api._settings)
        return True

    window.events.loaded += on_loaded
    window.events.shown += on_shown
    window.events.closing += on_closing
    runtime = core.webview2_runtime_dir()
    if runtime:  # WebView2 portatile incluso nella cartella dell'app
        webview.settings["WEBVIEW2_RUNTIME_PATH"] = runtime
    storage = os.path.join(core.data_dir(), "webview")
    webview.start(gui="edgechromium", private_mode=False, storage_path=storage,
                  debug=bool(os.environ.get("MT_DEBUG")))
