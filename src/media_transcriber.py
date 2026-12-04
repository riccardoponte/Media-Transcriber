"""Media Transcriber — trascrizione locale di audio e video con Whisper.

Avvio:
  python media_transcriber.py [file ...]        apre l'interfaccia (file in coda)
  python media_transcriber.py --cli FILE ...     trascrive senza interfaccia
        [--lingua it] [--qualita Bilanciata] [--fotogrammi] [--fps 1] [--out DIR]
  python media_transcriber.py --self-test        verifica librerie, modello e interfaccia
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import transcriber_core as core


def run_cli(args) -> int:
    models = core.find_models()
    if not models:
        print("ERRORE: nessun modello Whisper trovato", file=sys.stderr)
        return 2
    m = models[0]
    opts = core.Options(model_path=m.path, model_size=m.size, language=args.lingua,
                        quality=args.qualita, frames=args.fotogrammi,
                        frames_fps=args.fps, output_dir=args.out,
                        formats=("md", "txt", "testo", "srt", "vtt"))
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


def self_test() -> dict:
    rep = core.self_test()
    try:
        import webview  # noqa: F401
        from gui_webview import ui_dir
        ui = ui_dir()
        missing = [f for f in ("index.html", "styles.css", "app.js")
                   if not os.path.isfile(os.path.join(ui, f))]
        rep["interfaccia"] = {"cartella": ui, "mancanti": missing}
        if missing:
            rep["stato"] = "ERRORE"
    except Exception as e:
        rep["interfaccia"] = f"ERRORE: {e}"
        rep["stato"] = "ERRORE"
    return rep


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
        rep = self_test()
        out = json.dumps(rep, ensure_ascii=False, indent=2)
        if sys.stdout is not None:
            print(out)
        else:  # exe senza console: scrive il report accanto all'app
            with open(os.path.join(core.app_dir(), "self_test.json"), "w", encoding="utf-8") as fh:
                fh.write(out)
        return 0 if rep["stato"] == "OK" else 1
    if args.cli:
        return run_cli(args)
    from gui_webview import run_gui
    run_gui(args.files)
    return 0


if __name__ == "__main__":
    sys.exit(main())
