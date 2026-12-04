# -*- mode: python ; coding: utf-8 -*-
# Build:  .venv\Scripts\python -m PyInstaller build\MediaTranscriber.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [(os.path.join(ROOT, "assets"), "assets"), (os.path.join(ROOT, "src", "ui"), "ui")]
binaries = []
hiddenimports = []
for pkg in ("faster_whisper", "ctranslate2", "av", "onnxruntime", "tokenizers",
            "webview", "clr_loader", "pythonnet"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [os.path.join(ROOT, "src", "media_transcriber.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "torch", "tensorflow", "matplotlib", "pandas", "scipy", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Media Transcriber",
    console=False,
    icon=os.path.join(ROOT, "assets", "app.ico"),
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Media Transcriber")
