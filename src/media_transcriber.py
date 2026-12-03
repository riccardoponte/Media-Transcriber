"""Media Transcriber — GUI Windows per trascrivere audio e video in locale.

Avvio:
  python media_transcriber.py [file ...]        apre la GUI (file in coda)
  python media_transcriber.py --cli FILE ...     trascrive senza GUI
        [--lingua it] [--qualita Bilanciata] [--fotogrammi] [--out DIR]
  python media_transcriber.py --self-test        verifica librerie e modello
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import traceback

import transcriber_core as core

# --------------------------------------------------------------------------- #
# Palette "Night Signal": blu notte + gradiente viola/ciano
# --------------------------------------------------------------------------- #
BG = "#0B1020"
SURFACE = "#131A2E"
SURFACE_2 = "#1A2340"
SURFACE_3 = "#222C4D"
BORDER = "#28335A"
TEXT = "#E8ECF8"
MUTED = "#8C96B5"
FAINT = "#5C6688"
ACCENT = "#22D3EE"      # ciano
ACCENT_2 = "#8B5CF6"    # viola
ACCENT_DK = "#0E7490"
SUCCESS = "#34D399"
ERROR = "#F87171"
WARN = "#FBBF24"

FONT = "Segoe UI"
FONT_DISPLAY = "Segoe UI Semibold"
FONT_MONO = "Cascadia Mono"

STATUS_ICON = {"attesa": "○", "corso": "◐", "ok": "●", "errore": "✕", "annullato": "–"}
STATUS_COLOR = {"attesa": MUTED, "corso": ACCENT, "ok": SUCCESS, "errore": ERROR,
                "annullato": WARN}


def load_settings() -> dict:
    try:
        with open(core.settings_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_settings(d: dict) -> None:
    try:
        os.makedirs(os.path.dirname(core.settings_path()), exist_ok=True)
        with open(core.settings_path(), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


def open_path(p: str) -> None:
    try:
        os.startfile(p)  # type: ignore[attr-defined]
    except Exception:
        subprocess.Popen(["explorer", p])


# --------------------------------------------------------------------------- #
# GUI
# --------------------------------------------------------------------------- #
def run_gui(initial_files: list[str]) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
        root = TkinterDnD.Tk()
        dnd = True
    except Exception:
        root = tk.Tk()
        dnd = False

    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MediaTranscriber.App")
        except Exception:
            pass

    root.title(f"{core.APP_NAME}")
    root.configure(bg=BG)
    root.geometry("1280x820")
    root.minsize(1060, 680)
    try:
        root.iconbitmap(core.resource("assets", "app.ico"))
    except Exception:
        pass

    # Barra del titolo scura (Windows 11)
    def dark_titlebar():
        if os.name != "nt":
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            val = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
            col = ctypes.c_int(0x00201008)  # BGR di BG
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(col), 4)
        except Exception:
            pass
    root.after(10, dark_titlebar)

    settings = load_settings()

    # ---------------- stile ttk ----------------
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=SURFACE_2,
                 bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                 troughcolor=SURFACE_2, font=(FONT, 10))
    st.configure("TCombobox", fieldbackground=SURFACE_2, background=SURFACE_2,
                 foreground=TEXT, arrowcolor=ACCENT, bordercolor=BORDER, padding=6,
                 selectbackground=SURFACE_2, selectforeground=TEXT)
    st.map("TCombobox", fieldbackground=[("readonly", SURFACE_2)],
           foreground=[("readonly", TEXT)], bordercolor=[("focus", ACCENT)],
           selectbackground=[("readonly", SURFACE_2)])
    root.option_add("*TCombobox*Listbox.background", SURFACE_2)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_DK)
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    st.configure("Vertical.TScrollbar", background=SURFACE_3, troughcolor=SURFACE,
                 bordercolor=SURFACE, arrowcolor=MUTED, gripcount=0, width=10)
    st.map("Vertical.TScrollbar", background=[("active", BORDER)])
    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                 rowheight=34, borderwidth=0, font=(FONT, 10))
    st.map("Treeview", background=[("selected", SURFACE_3)], foreground=[("selected", TEXT)])
    st.configure("Treeview.Heading", background=SURFACE, foreground=FAINT,
                 font=(FONT, 9), borderwidth=0, relief="flat")
    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    # ---------------- widget helper ----------------
    def card(parent, **kw):
        f = tk.Frame(parent, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER, **kw)
        return f

    def label(parent, text, size=10, color=TEXT, bold=False, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or parent["bg"], fg=color,
                        font=(FONT_DISPLAY if bold else FONT, size), **kw)

    class Button(tk.Label):
        """Pulsante piatto con hover."""
        def __init__(self, parent, text, cmd, kind="ghost", size=10, padx=14, pady=7):
            colors = {
                "primary": (ACCENT, "#0B1020", "#67E8F9"),
                "ghost": (SURFACE_2, TEXT, SURFACE_3),
                "danger": ("#3A1A24", ERROR, "#4A2030"),
                "link": (parent["bg"], ACCENT, parent["bg"]),
            }[kind]
            self._bg, self._fg, self._hover = colors
            super().__init__(parent, text=text, bg=self._bg, fg=self._fg, cursor="hand2",
                             font=(FONT_DISPLAY if kind == "primary" else FONT, size),
                             padx=padx, pady=pady)
            self._cmd = cmd
            self._enabled = True
            self.bind("<Enter>", lambda e: self._enabled and self.config(bg=self._hover))
            self.bind("<Leave>", lambda e: self.config(bg=self._bg))
            self.bind("<Button-1>", lambda e: self._enabled and self._cmd())

        def set_enabled(self, on: bool):
            self._enabled = on
            self.config(fg=self._fg if on else FAINT, cursor="hand2" if on else "arrow")

        def set(self, text=None, kind=None):
            if text:
                self.config(text=text)
            if kind:
                self._bg, self._fg, self._hover = {
                    "primary": (ACCENT, "#0B1020", "#67E8F9"),
                    "danger": ("#3A1A24", ERROR, "#4A2030")}[kind]
                self.config(bg=self._bg, fg=self._fg)

    class Toggle(tk.Frame):
        """Interruttore on/off disegnato su canvas."""
        def __init__(self, parent, text, var: tk.BooleanVar, hint=None, command=None):
            super().__init__(parent, bg=parent["bg"])
            self.var = var
            self.command = command
            self.cv = tk.Canvas(self, width=38, height=22, bg=parent["bg"],
                                highlightthickness=0, cursor="hand2")
            self.cv.pack(side="left")
            box = tk.Frame(self, bg=parent["bg"])
            box.pack(side="left", padx=(10, 0), fill="x")
            l1 = label(box, text, 10)
            l1.pack(anchor="w")
            if hint:
                label(box, hint, 8, FAINT).pack(anchor="w")
            for w in (self.cv, l1):
                w.bind("<Button-1>", self.flip)
            var.trace_add("write", lambda *a: self.draw())
            self.draw()

        def flip(self, _=None):
            self.var.set(not self.var.get())
            if self.command:
                self.command()

        def draw(self):
            c = self.cv
            c.delete("all")
            on = self.var.get()
            fill = ACCENT if on else SURFACE_3
            c.create_oval(1, 1, 21, 21, fill=fill, outline=fill)
            c.create_oval(17, 1, 37, 21, fill=fill, outline=fill)
            c.create_rectangle(11, 1, 27, 21, fill=fill, outline=fill)
            x = 27 if on else 11
            c.create_oval(x - 8, 3, x + 8, 19, fill="#0B1020" if on else MUTED, outline="")

    # ---------------- stato ----------------
    items: list[dict] = []            # {path, status, iid, result, error}
    msgq: "queue.Queue[tuple]" = queue.Queue()
    cancel_ev = threading.Event()
    worker: dict = {"t": None}
    shown = {"iid": None}

    models = core.find_models()
    model_labels = [m.label for m in models]

    v_lang = tk.StringVar(value=settings.get("lingua", "Italiano"))
    v_model = tk.StringVar(value=settings.get("modello") if settings.get("modello") in model_labels
                           else (model_labels[0] if model_labels else "Nessun modello trovato"))
    v_quality = tk.StringVar(value=settings.get("qualita", "Bilanciata"))
    v_device = tk.StringVar(value=settings.get("dispositivo", "Automatico"))
    v_vad = tk.BooleanVar(value=settings.get("vad", True))
    v_frames = tk.BooleanVar(value=settings.get("fotogrammi", False))
    v_fps = tk.StringVar(value=settings.get("fps", "1 al secondo"))
    v_ts = tk.BooleanVar(value=settings.get("tempi_md", True))
    v_fmt = {k: tk.BooleanVar(value=k in settings.get("formati", ["md", "txt", "srt"]))
             for k in ("md", "txt", "srt", "vtt")}
    v_outmode = tk.StringVar(value=settings.get("out_mode", "accanto"))
    v_outdir = tk.StringVar(value=settings.get("out_dir", os.path.expanduser("~\\Documents")))

    FPS_CHOICES = {"1 ogni 10 secondi": 0.1, "1 ogni 5 secondi": 0.2,
                   "1 al secondo": 1.0, "2 al secondo": 2.0}

    def persist():
        save_settings({
            "lingua": v_lang.get(), "modello": v_model.get(), "qualita": v_quality.get(),
            "dispositivo": v_device.get(), "vad": v_vad.get(), "fotogrammi": v_frames.get(),
            "fps": v_fps.get(), "tempi_md": v_ts.get(),
            "formati": [k for k, v in v_fmt.items() if v.get()],
            "out_mode": v_outmode.get(), "out_dir": v_outdir.get(),
        })

    # ======================================================================= #
    # HEADER
    # ======================================================================= #
    header = tk.Frame(root, bg=BG)
    header.pack(fill="x", padx=24, pady=(18, 10))
    try:
        logo_img = tk.PhotoImage(file=core.resource("assets", "logo_40.png"))
        tk.Label(header, image=logo_img, bg=BG).pack(side="left")
        root._logo = logo_img  # type: ignore[attr-defined]
    except Exception:
        pass
    tbox = tk.Frame(header, bg=BG)
    tbox.pack(side="left", padx=12)
    label(tbox, core.APP_NAME, 17, TEXT, bold=True).pack(anchor="w")
    label(tbox, "Trascrizione locale di audio e video con Whisper", 9, MUTED).pack(anchor="w")

    pills = tk.Frame(header, bg=BG)
    pills.pack(side="right")

    def pill(text, color):
        f = tk.Frame(pills, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
        f.pack(side="left", padx=4)
        tk.Label(f, text="●", fg=color, bg=SURFACE, font=(FONT, 8)).pack(side="left", padx=(10, 4), pady=5)
        tk.Label(f, text=text, fg=TEXT, bg=SURFACE, font=(FONT, 9)).pack(side="left", padx=(0, 10))
        return f
    pill("100% offline", SUCCESS)
    pill("Whisper large-v3-turbo", ACCENT_2)
    pill(f"v{core.APP_VERSION}", MUTED)

    # Gradiente sottile sotto l'header
    gl = tk.Canvas(root, height=2, bg=BG, highlightthickness=0)
    gl.pack(fill="x", padx=24)

    def draw_gradient_line(e=None):
        gl.delete("all")
        w = gl.winfo_width()
        steps = 120
        for i in range(steps):
            t = i / (steps - 1)
            c1 = (139, 92, 246)
            c2 = (34, 211, 238)
            col = "#%02x%02x%02x" % tuple(int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3))
            gl.create_rectangle(w * i / steps, 0, w * (i + 1) / steps + 1, 2, fill=col, outline="")
    gl.bind("<Configure>", draw_gradient_line)

    # ======================================================================= #
    # CORPO: sinistra (coda + impostazioni) | destra (anteprima)
    # ======================================================================= #
    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=24, pady=(14, 0))
    body.columnconfigure(0, weight=0, minsize=430)
    body.columnconfigure(1, weight=1)
    body.rowconfigure(0, weight=1)

    left = tk.Frame(body, bg=BG, width=430)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
    left.grid_propagate(False)
    left.pack_propagate(False)

    # --- Drop zone ---
    drop = tk.Canvas(left, height=118, bg=BG, highlightthickness=0, cursor="hand2")
    drop.pack(fill="x")

    def draw_drop(e=None, hover=False):
        drop.delete("all")
        w, h = drop.winfo_width(), 118
        col = ACCENT if hover else BORDER
        drop.create_rectangle(2, 2, w - 2, h - 2, outline=col, dash=(6, 4), width=2,
                              fill=SURFACE if not hover else SURFACE_2)
        drop.create_text(w / 2, 40, text="⇪", fill=ACCENT, font=(FONT, 20))
        drop.create_text(w / 2, 72, text="Trascina qui audio e video" if dnd
                         else "Clicca per aggiungere audio e video",
                         fill=TEXT, font=(FONT_DISPLAY, 11))
        drop.create_text(w / 2, 94, text="mp3 · m4a · wav · ogg · opus · mp4 · mov · mkv · webm …",
                         fill=FAINT, font=(FONT, 8))
    drop.bind("<Configure>", draw_drop)
    drop.bind("<Enter>", lambda e: draw_drop(hover=True))
    drop.bind("<Leave>", lambda e: draw_drop(hover=False))

    # --- Coda ---
    qcard = card(left)
    qcard.pack(fill="both", expand=True, pady=(12, 0))
    qhead = tk.Frame(qcard, bg=SURFACE)
    qhead.pack(fill="x", padx=14, pady=(12, 6))
    label(qhead, "Coda", 11, TEXT, bold=True).pack(side="left")
    q_count = label(qhead, "0 file", 9, FAINT)
    q_count.pack(side="left", padx=8)
    Button(qhead, "Svuota", lambda: clear_queue(), "link", 9, 4, 2).pack(side="right")
    Button(qhead, "Rimuovi", lambda: remove_selected(), "link", 9, 4, 2).pack(side="right")
    Button(qhead, "＋ Cartella", lambda: add_folder(), "link", 9, 4, 2).pack(side="right")
    Button(qhead, "＋ File", lambda: add_dialog(), "link", 9, 4, 2).pack(side="right")

    tv_wrap = tk.Frame(qcard, bg=SURFACE)
    tv_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 8))
    tree = ttk.Treeview(tv_wrap, columns=("stato", "nome", "info"), show="", selectmode="extended")
    tree.column("stato", width=30, anchor="center", stretch=False)
    tree.column("nome", width=250, anchor="w")
    tree.column("info", width=110, anchor="e", stretch=False)
    for s, c in STATUS_COLOR.items():
        tree.tag_configure(s, foreground=c)
    tree.tag_configure("name", foreground=TEXT)
    sb = ttk.Scrollbar(tv_wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    empty_lbl = tk.Label(tv_wrap, text="La coda è vuota", bg=SURFACE, fg=FAINT, font=(FONT, 9))

    # --- Impostazioni ---
    scard = card(left)
    qcard.pack_forget()  # le impostazioni restano sempre visibili in basso
    scard.pack(side="bottom", fill="x", pady=(12, 0))
    qcard.pack(fill="both", expand=True, pady=(12, 0))
    sin = tk.Frame(scard, bg=SURFACE)
    sin.pack(fill="x", padx=14, pady=12)
    sin.columnconfigure(1, weight=1)
    label(sin, "Impostazioni", 11, TEXT, bold=True).grid(row=0, column=0, columnspan=2,
                                                         sticky="w", pady=(0, 8))

    def row(r, text, widget):
        label(sin, text, 9, MUTED).grid(row=r, column=0, sticky="w", pady=4, padx=(0, 12))
        widget.grid(row=r, column=1, sticky="ew", pady=4)

    row(1, "Lingua parlata", ttk.Combobox(sin, textvariable=v_lang, state="readonly",
                                         values=[n for n, _ in core.LANGUAGES]))
    row(2, "Modello", ttk.Combobox(sin, textvariable=v_model, state="readonly",
                                  values=model_labels or ["Nessun modello trovato"]))
    qrow = tk.Frame(sin, bg=SURFACE)
    ttk.Combobox(qrow, textvariable=v_quality, state="readonly", width=12,
                 values=list(core.QUALITY)).pack(side="left", fill="x", expand=True)
    label(qrow, "  su  ", 9, MUTED).pack(side="left")
    ttk.Combobox(qrow, textvariable=v_device, state="readonly", width=11,
                 values=["Automatico", "CPU", "GPU (CUDA)"]).pack(side="left", fill="x", expand=True)
    row(3, "Precisione", qrow)

    fmt_row = tk.Frame(sin, bg=SURFACE)
    for k, txt in (("md", "Markdown"), ("txt", "TXT"), ("srt", "SRT"), ("vtt", "VTT")):
        cb = tk.Checkbutton(fmt_row, text=txt, variable=v_fmt[k], bg=SURFACE, fg=TEXT,
                            selectcolor=SURFACE_3, activebackground=SURFACE,
                            activeforeground=ACCENT, font=(FONT, 9), bd=0,
                            highlightthickness=0, command=persist)
        cb.pack(side="left", padx=(0, 8))
    row(4, "Formati", fmt_row)

    out_row = tk.Frame(sin, bg=SURFACE)
    out_lbl = label(out_row, "", 9, TEXT, anchor="w")
    out_lbl.pack(side="left", fill="x", expand=True)
    Button(out_row, "Cambia", lambda: choose_out(), "link", 9, 4, 0).pack(side="right")
    row(5, "Destinazione", out_row)

    tg = tk.Frame(sin, bg=SURFACE)
    tg.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    Toggle(tg, "Filtro silenzi (VAD)", v_vad, "evita frasi inventate nelle pause",
           command=persist).pack(anchor="w", pady=3)
    Toggle(tg, "Tempi nel Markdown", v_ts, "[mm:ss] su ogni frase, altrimenti paragrafi",
           command=persist).pack(anchor="w", pady=3)
    fr_line = tk.Frame(tg, bg=SURFACE)
    fr_line.pack(fill="x", pady=3)
    Toggle(fr_line, "Fogli fotogrammi (video)", v_frames, "griglie 3×3 con l'orario su ogni riquadro",
           command=persist).pack(side="left")
    ttk.Combobox(fr_line, textvariable=v_fps, state="readonly", width=15,
                 values=list(FPS_CHOICES)).pack(side="right")

    def refresh_out_label():
        if v_outmode.get() == "accanto":
            out_lbl.config(text="Accanto al file originale")
        else:
            p = v_outdir.get()
            out_lbl.config(text=p if len(p) < 38 else "…" + p[-36:])
    refresh_out_label()

    def choose_out():
        d = filedialog.askdirectory(title="Cartella di destinazione",
                                    initialdir=v_outdir.get() or os.path.expanduser("~"))
        if d:
            v_outdir.set(os.path.normpath(d))
            v_outmode.set("cartella")
        else:
            if messagebox.askyesno(core.APP_NAME, "Salvare le trascrizioni accanto ai file originali?"):
                v_outmode.set("accanto")
        refresh_out_label()
        persist()

    for v in (v_lang, v_model, v_quality, v_device, v_fps):
        v.trace_add("write", lambda *a: persist())

    # ======================================================================= #
    # DESTRA: anteprima
    # ======================================================================= #
    right = card(body)
    right.grid(row=0, column=1, sticky="nsew")
    rhead = tk.Frame(right, bg=SURFACE)
    rhead.pack(fill="x", padx=18, pady=(14, 4))
    tabs = tk.Frame(rhead, bg=SURFACE)
    tabs.pack(side="left")
    tab_btns: dict = {}
    cur_tab = {"v": "trascrizione"}

    def set_tab(name):
        cur_tab["v"] = name
        for n, (b, u) in tab_btns.items():
            on = n == name
            b.config(fg=TEXT if on else MUTED)
            u.config(bg=ACCENT if on else SURFACE)
        txt_frame.pack_forget()
        log_frame.pack_forget()
        (txt_frame if name == "trascrizione" else log_frame).pack(fill="both", expand=True,
                                                                  padx=18, pady=(6, 14))

    for n, t in (("trascrizione", "Trascrizione"), ("registro", "Registro")):
        f = tk.Frame(tabs, bg=SURFACE)
        f.pack(side="left", padx=(0, 18))
        b = tk.Label(f, text=t, bg=SURFACE, fg=MUTED, font=(FONT_DISPLAY, 11), cursor="hand2")
        b.pack()
        u = tk.Frame(f, height=2, bg=SURFACE)
        u.pack(fill="x", pady=(4, 0))
        b.bind("<Button-1>", lambda e, n=n: set_tab(n))
        tab_btns[n] = (b, u)

    tools = tk.Frame(rhead, bg=SURFACE)
    tools.pack(side="right")
    b_copy = Button(tools, "⧉ Copia", lambda: copy_text(), "ghost", 9, 10, 5)
    b_copy.pack(side="left", padx=3)
    b_md = Button(tools, "Apri .md", lambda: open_result("md"), "ghost", 9, 10, 5)
    b_md.pack(side="left", padx=3)
    b_dir = Button(tools, "Apri cartella", lambda: open_result("dir"), "ghost", 9, 10, 5)
    b_dir.pack(side="left", padx=3)

    meta = label(right, "Seleziona o trascrivi un file per vedere qui il risultato.", 9, FAINT,
                 anchor="w", bg=SURFACE)
    meta.pack(fill="x", padx=18)

    def text_area(parent, mono=False):
        fr = tk.Frame(parent, bg=SURFACE_2, highlightthickness=1, highlightbackground=BORDER)
        t = tk.Text(fr, bg=SURFACE_2, fg=TEXT, insertbackground=ACCENT, relief="flat",
                    wrap="word", padx=18, pady=14, bd=0, selectbackground=ACCENT_DK,
                    font=(FONT_MONO if mono else FONT, 10 if mono else 11), spacing1=2, spacing3=6)
        s = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=s.set)
        s.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("ts", foreground=ACCENT, font=(FONT_MONO, 9))
        t.tag_configure("dim", foreground=MUTED)
        t.tag_configure("err", foreground=ERROR)
        t.tag_configure("ok", foreground=SUCCESS)
        t.tag_configure("h", foreground=TEXT, font=(FONT_DISPLAY, 12))
        return fr, t

    txt_frame, txt = text_area(right)
    log_frame, logt = text_area(right, mono=True)
    txt.config(state="disabled")
    logt.config(state="disabled")
    set_tab("trascrizione")

    # ======================================================================= #
    # FOOTER: progresso + azione
    # ======================================================================= #
    footer = tk.Frame(root, bg=BG)
    footer.pack(fill="x", padx=24, pady=16)
    pbox = tk.Frame(footer, bg=BG)
    pbox.pack(side="left", fill="x", expand=True, padx=(0, 20))
    status = label(pbox, "Pronto. Aggiungi file audio o video alla coda.", 10, TEXT, anchor="w")
    status.pack(fill="x")
    pbar = tk.Canvas(pbox, height=8, bg=BG, highlightthickness=0)
    pbar.pack(fill="x", pady=(8, 0))
    sub = label(pbox, "", 8, FAINT, anchor="w")
    sub.pack(fill="x", pady=(4, 0))
    prog = {"v": 0.0}

    def draw_progress():
        pbar.delete("all")
        w = max(1, pbar.winfo_width())
        pbar.create_rectangle(0, 0, w, 8, fill=SURFACE_2, outline="")
        fw = int(w * prog["v"])
        if fw > 0:
            steps = 60
            c1, c2 = (139, 92, 246), (34, 211, 238)
            for i in range(steps):
                t = i / (steps - 1)
                col = "#%02x%02x%02x" % tuple(int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3))
                x0 = fw * i / steps
                pbar.create_rectangle(x0, 0, fw * (i + 1) / steps + 1, 8, fill=col, outline="")
    pbar.bind("<Configure>", lambda e: draw_progress())

    go = Button(footer, "▶  Trascrivi", lambda: start_or_stop(), "primary", 12, 28, 12)
    go.pack(side="right")

    # ======================================================================= #
    # Logica coda
    # ======================================================================= #
    def update_count():
        n = len(items)
        done = sum(1 for i in items if i["status"] == "ok")
        q_count.config(text=f"{n} file" + (f" · {done} completati" if done else ""))
        if n == 0:
            empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        else:
            empty_lbl.place_forget()

    def add_paths(paths):
        added = 0
        known = {os.path.normcase(i["path"]) for i in items}
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isdir(p):
                for dp, _, fs in os.walk(p):
                    for f in sorted(fs):
                        if os.path.splitext(f)[1].lower() in core.MEDIA_EXT:
                            add_paths([os.path.join(dp, f)])
                continue
            if not os.path.isfile(p) or os.path.normcase(p) in known:
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext not in core.MEDIA_EXT:
                log(f"Ignorato (formato non supportato): {os.path.basename(p)}", "err")
                continue
            kind = "video" if ext in core.VIDEO_EXT else "audio"
            size = core.human_size(os.path.getsize(p))
            iid = tree.insert("", "end", values=(STATUS_ICON["attesa"], os.path.basename(p),
                                                 f"{kind} · {size}"), tags=("attesa",))
            items.append({"path": p, "status": "attesa", "iid": iid, "result": None,
                          "error": None, "kind": kind})
            known.add(os.path.normcase(p))
            added += 1
        update_count()
        if added:
            set_status(f"{added} file aggiunti alla coda.")

    def add_dialog():
        exts = " ".join(f"*{e}" for e in sorted(core.MEDIA_EXT))
        fs = filedialog.askopenfilenames(title="Aggiungi audio e video",
                                         filetypes=[("Audio e video", exts), ("Tutti i file", "*.*")])
        if fs:
            add_paths(root.tk.splitlist(fs) if isinstance(fs, str) else fs)

    def add_folder():
        d = filedialog.askdirectory(title="Aggiungi una cartella di audio e video")
        if d:
            add_paths([d])

    def remove_selected():
        if worker["t"] and worker["t"].is_alive():
            return
        for iid in tree.selection():
            tree.delete(iid)
            items[:] = [i for i in items if i["iid"] != iid]
        update_count()

    def clear_queue():
        if worker["t"] and worker["t"].is_alive():
            return
        for i in items:
            tree.delete(i["iid"])
        items.clear()
        update_count()

    drop.bind("<Button-1>", lambda e: add_dialog())
    if dnd:
        def on_drop(e):
            add_paths(root.tk.splitlist(e.data))
            draw_drop(hover=False)
        for w in (root,):
            w.drop_target_register(DND_FILES)  # type: ignore[attr-defined]
            w.dnd_bind("<<Drop>>", on_drop)  # type: ignore[attr-defined]
            w.dnd_bind("<<DropEnter>>", lambda e: (draw_drop(hover=True), e.action)[1])  # type: ignore
            w.dnd_bind("<<DropLeave>>", lambda e: (draw_drop(hover=False), e.action)[1])  # type: ignore

    def set_item(it, status, info=None):
        it["status"] = status
        vals = list(tree.item(it["iid"], "values"))
        vals[0] = STATUS_ICON[status]
        if info is not None:
            vals[2] = info
        tree.item(it["iid"], values=vals, tags=(status,))
        update_count()

    # ======================================================================= #
    # Anteprima e registro
    # ======================================================================= #
    def log(msg, tag="dim"):
        logt.config(state="normal")
        import time as _t
        logt.insert("end", _t.strftime("%H:%M:%S  "), "ts")
        logt.insert("end", msg + "\n", tag)
        logt.see("end")
        logt.config(state="disabled")

    def set_status(s):
        status.config(text=s)

    def preview_clear():
        txt.config(state="normal")
        txt.delete("1.0", "end")
        txt.config(state="disabled")

    def preview_seg(a, b, t):
        txt.config(state="normal")
        txt.insert("end", f"{core.fmt(a)} ", "ts")
        txt.insert("end", t + "\n")
        txt.see("end")
        txt.config(state="disabled")

    def show_result(it):
        shown["iid"] = it["iid"]
        preview_clear()
        r = it.get("result")
        if it["status"] == "errore":
            txt.config(state="normal")
            txt.insert("end", "Errore durante la trascrizione\n\n", "h")
            txt.insert("end", it.get("error") or "", "err")
            txt.config(state="disabled")
            meta.config(text=os.path.basename(it["path"]))
            return
        if not r:
            meta.config(text=f"{os.path.basename(it['path'])} · in attesa")
            return
        lang = core.LANG_NAMES.get(r.language or "", r.language or "n/d")
        meta.config(text=f"{os.path.basename(r.source)}  ·  {core.fmt(r.duration or 0)}  ·  "
                         f"{lang}  ·  {len(r.segments)} segmenti  ·  elaborato in {core.fmt(r.elapsed)}")
        for a, b, t in r.segments:
            preview_seg(a, b, t)
        if not r.segments:
            txt.config(state="normal")
            txt.insert("end", "Nessun parlato riconosciuto." if r.info.get("audio")
                       else "Il file non contiene una traccia audio.", "dim")
            txt.config(state="disabled")
        txt.see("1.0")

    def on_select(_=None):
        sel = tree.selection()
        if not sel:
            return
        it = next((i for i in items if i["iid"] == sel[0]), None)
        if it and it["status"] != "corso":
            show_result(it)
    tree.bind("<<TreeviewSelect>>", on_select)
    tree.bind("<Double-1>", lambda e: open_result("md"))

    def current_item():
        return next((i for i in items if i["iid"] == shown["iid"]), None)

    def copy_text():
        content = txt.get("1.0", "end").strip()
        if content:
            root.clipboard_clear()
            root.clipboard_append(content)
            set_status("Trascrizione copiata negli appunti.")

    def open_result(kind):
        it = current_item()
        r = it.get("result") if it else None
        if not r:
            return
        if kind == "dir":
            open_path(r.out_dir)
        elif r.files.get("md"):
            open_path(r.files["md"])
        elif r.files.get("txt"):
            open_path(r.files["txt"])

    # ======================================================================= #
    # Worker
    # ======================================================================= #
    def gather_options():
        if not models:
            return None
        m = models[model_labels.index(v_model.get())] if v_model.get() in model_labels else models[0]
        formats = tuple(k for k, v in v_fmt.items() if v.get()) or ("md",)
        dev = {"Automatico": "auto", "CPU": "cpu", "GPU (CUDA)": "cuda"}[v_device.get()]
        return core.Options(
            model_path=m.path, model_size=m.size,
            language=dict(core.LANGUAGES).get(v_lang.get()),
            quality=v_quality.get(), vad=v_vad.get(), device=dev, formats=formats,
            frames=v_frames.get(), frames_fps=FPS_CHOICES.get(v_fps.get(), 1.0),
            output_dir=None if v_outmode.get() == "accanto" else v_outdir.get(),
            timestamps_in_md=v_ts.get())

    def work(todo, opts):
        for it in todo:
            if cancel_ev.is_set():
                break
            msgq.put(("start", it))
            try:
                res = core.transcribe_file(
                    it["path"], opts,
                    on_progress=lambda p, s, it=it: msgq.put(("prog", it, p, s)),
                    on_segment=lambda a, b, t: msgq.put(("seg", a, b, t)),
                    log=lambda s: msgq.put(("log", s, "dim")),
                    cancel=cancel_ev)
                msgq.put(("done", it, res))
            except core.Cancelled:
                msgq.put(("cancel", it))
                break
            except Exception as e:
                msgq.put(("err", it, f"{type(e).__name__}: {e}", traceback.format_exc()))
        msgq.put(("end",))

    state = {"n": 0, "i": 0}

    def start_or_stop():
        if worker["t"] and worker["t"].is_alive():
            cancel_ev.set()
            set_status("Interruzione in corso…")
            go.set_enabled(False)
            return
        if not models:
            messagebox.showerror(core.APP_NAME,
                                 "Nessun modello Whisper trovato.\n\nCopia il modello "
                                 "faster-whisper 'large-v3-turbo' in:\n"
                                 f"{core.bundled_models_dir()}\\large-v3-turbo")
            return
        todo = [i for i in items if i["status"] in ("attesa", "errore", "annullato")]
        if not todo:
            if items and messagebox.askyesno(core.APP_NAME,
                                             "Tutti i file sono già stati trascritti. Rifarli?"):
                todo = list(items)
            else:
                if not items:
                    add_dialog()
                return
        opts = gather_options()
        persist()
        cancel_ev.clear()
        state.update(n=len(todo), i=0)
        go.set("■  Interrompi", "danger")
        log(f"Avvio: {len(todo)} file · modello {opts.model_size} · qualità {opts.quality} · "
            f"lingua {opts.language or 'automatica'}", "ok")
        worker["t"] = threading.Thread(target=work, args=(todo, opts), daemon=True)
        worker["t"].start()

    def pump():
        try:
            while True:
                m = msgq.get_nowait()
                kind = m[0]
                if kind == "start":
                    it = m[1]
                    state["i"] += 1
                    set_item(it, "corso")
                    tree.selection_set(it["iid"])
                    tree.see(it["iid"])
                    shown["iid"] = it["iid"]
                    preview_clear()
                    meta.config(text=f"{os.path.basename(it['path'])} · trascrizione in corso…")
                    set_tab("trascrizione")
                elif kind == "prog":
                    _, it, p, s = m
                    overall = ((state["i"] - 1) + p) / max(1, state["n"])
                    prog["v"] = overall
                    draw_progress()
                    set_status(f"[{state['i']}/{state['n']}] {os.path.basename(it['path'])} — {s}")
                    sub.config(text=f"{overall:.0%} complessivo")
                    set_item(it, "corso", f"{p:.0%}")
                elif kind == "seg":
                    preview_seg(m[1], m[2], m[3])
                elif kind == "log":
                    log(m[1], m[2])
                elif kind == "done":
                    it, res = m[1], m[2]
                    it["result"] = res
                    set_item(it, "ok", f"{core.fmt(res.duration or 0)} · {len(res.segments)} seg.")
                    show_result(it)
                elif kind == "err":
                    it = m[1]
                    it["error"] = m[2]
                    set_item(it, "errore", "errore")
                    log(f"{os.path.basename(it['path'])}: {m[2]}", "err")
                    log(m[3], "err")
                elif kind == "cancel":
                    set_item(m[1], "annullato", "interrotto")
                    log("Trascrizione interrotta dall'utente.", "err")
                elif kind == "end":
                    go.set("▶  Trascrivi", "primary")
                    go.set_enabled(True)
                    ok = sum(1 for i in items if i["status"] == "ok")
                    err = sum(1 for i in items if i["status"] == "errore")
                    if cancel_ev.is_set():
                        set_status("Interrotto.")
                    else:
                        prog["v"] = 1.0
                        draw_progress()
                        set_status(f"Fatto: {ok} completati" + (f", {err} con errori" if err else "") + ".")
                    sub.config(text="")
        except queue.Empty:
            pass
        root.after(60, pump)

    # ---------------- avvio ----------------
    update_count()
    if not models:
        log("Nessun modello Whisper trovato. Copia 'large-v3-turbo' in "
            f"{core.bundled_models_dir()}", "err")
    else:
        log(f"Modelli disponibili: {', '.join(m.label for m in models)}", "ok")
    log(f"ffmpeg: {core.ffmpeg_exe() or 'non trovato (fotogrammi non disponibili)'}")
    if not dnd:
        log("Trascinamento file non disponibile: usa i pulsanti ＋ File / ＋ Cartella.")
    if initial_files:
        add_paths(initial_files)

    root.bind("<Control-o>", lambda e: add_dialog())
    root.bind("<Control-Return>", lambda e: start_or_stop())
    root.bind("<Delete>", lambda e: remove_selected())

    def on_close():
        persist()
        if worker["t"] and worker["t"].is_alive():
            if not messagebox.askyesno(core.APP_NAME, "Una trascrizione è in corso. Uscire comunque?"):
                return
            cancel_ev.set()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.after(60, pump)
    root.mainloop()


# --------------------------------------------------------------------------- #
# Riga di comando
# --------------------------------------------------------------------------- #
def run_cli(args) -> int:
    models = core.find_models()
    if not models:
        print("ERRORE: nessun modello Whisper trovato", file=sys.stderr)
        return 2
    m = models[0]
    opts = core.Options(model_path=m.path, model_size=m.size, language=args.lingua,
                        quality=args.qualita, frames=args.fotogrammi,
                        frames_fps=args.fps, output_dir=args.out,
                        formats=("md", "txt", "srt", "vtt"))
    rc = 0
    for f in args.files:
        try:
            r = core.transcribe_file(
                f, opts, log=lambda s: print(s, file=sys.stderr),
                on_progress=lambda p, s: print(f"  {p:5.0%}  {s}", file=sys.stderr))
            print(json.dumps({"file": f, "cartella": r.out_dir, "lingua": r.language,
                              "segmenti": len(r.segments), "file_generati": r.files},
                             ensure_ascii=False))
        except Exception as e:
            print(f"ERRORE {f}: {type(e).__name__}: {e}", file=sys.stderr)
            rc = 1
    return rc


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(prog=core.APP_NAME)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--cli", action="store_true", help="trascrive senza interfaccia grafica")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--lingua", default=None)
    ap.add_argument("--qualita", default="Bilanciata", choices=list(core.QUALITY))
    ap.add_argument("--fotogrammi", action="store_true")
    ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.self_test:
        rep = core.self_test()
        out = json.dumps(rep, ensure_ascii=False, indent=2)
        if sys.stdout is not None:
            print(out)
        else:  # exe senza console: scrive il report accanto all'app
            with open(os.path.join(core.app_dir(), "self_test.json"), "w", encoding="utf-8") as fh:
                fh.write(out)
        return 0 if rep["stato"] == "OK" else 1
    if args.cli:
        return run_cli(args)
    run_gui(args.files)
    return 0


if __name__ == "__main__":
    sys.exit(main())
