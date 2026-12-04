"""Crea release/Media-Transcriber-Portable-<versione>.zip dalla cartella dist.

Lo ZIP contiene la cartella "Media Transcriber" completa (Python, librerie,
interfaccia, modello Whisper, FFmpeg, script): si estrae dove si vuole e si
avvia "Media Transcriber.exe", senza installare nulla.
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from transcriber_core import APP_VERSION  # noqa: E402

SRC = os.path.join(ROOT, "dist", "Media Transcriber")
OUT = os.path.join(ROOT, "release", f"Media-Transcriber-Portable-{APP_VERSION}.zip")
SKIP_DIRS = {"data"}                     # dati locali del PC di build
STORE = {".bin", ".zip", ".onnx", ".pyd", ".dll"}  # già compressi o poco comprimibili

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with zipfile.ZipFile(OUT, "w", allowZip64=True) as z:
    for dp, dns, fns in os.walk(SRC):
        dns[:] = [d for d in dns if not (dp == SRC and d in SKIP_DIRS)]
        for f in fns:
            if f == "self_test.json":
                continue
            p = os.path.join(dp, f)
            arc = os.path.join("Media Transcriber", os.path.relpath(p, SRC))
            comp = zipfile.ZIP_STORED if os.path.splitext(f)[1].lower() in STORE else zipfile.ZIP_DEFLATED
            z.write(p, arc, compress_type=comp, compresslevel=6)
print(OUT, round(os.path.getsize(OUT) / 2**20), "MB")
