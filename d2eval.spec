# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for d2eval - D2R Item Evaluator."""

import sys
from pathlib import Path

block_cipher = None

a = Analysis(
    ["src/d2eval/__main__.py"],
    pathex=["src"],
    binaries=[],
    datas=[
        ("data/d2data", "data/d2data"),
        ("data/config.default.toml", "data"),
    ],
    hiddenimports=[
        "d2eval.platform.windows",
        "d2eval.platform.linux",
        "mss",
        "mss.windows",
        "mss.linux",
        "cv2",
        "pytesseract",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["paddleocr", "paddlepaddle"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="d2eval",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="assets/d2eval.ico" if sys.platform == "win32" else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="d2eval",
)
