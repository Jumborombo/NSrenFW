# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one-file, windowed NSrenFW.exe with bundled llama.cpp."""

from pathlib import Path

ROOT = Path(SPECPATH).resolve()
VENDOR = ROOT / "vendor"
ICON = ROOT / "assets" / "icon.ico"
VERSION_FILE = ROOT / "version_info.txt"

datas = [(str(ROOT / "nsfw_dict.md"), ".")]
binaries = []

if ICON.is_file():
    datas.append((str(ICON), "assets"))

for backend in ("llama-vulkan", "llama-cpu"):
    source = VENDOR / backend
    if not source.is_dir():
        raise SystemExit(
            f"Missing {source}. Run scripts/fetch_llama.ps1 before building."
        )
    for file in source.rglob("*"):
        if not file.is_file():
            continue
        relative = file.relative_to(source)
        destination = (
            backend
            if relative.parent == Path(".")
            else f"{backend}/{relative.parent.as_posix()}"
        )
        if file.suffix.lower() in {".exe", ".dll"}:
            binaries.append((str(file), destination))
        else:
            datas.append((str(file), destination))

a = Analysis(
    [str(ROOT / "NSrenFW.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch",
        "torchvision",
        "tensorflow",
        "PySide6",
        "PyQt5",
        "PyQt6",
        "matplotlib",
        "pandas",
        "scipy",
        "PIL",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="NSrenFW",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.is_file() else None,
    version=str(VERSION_FILE) if VERSION_FILE.is_file() else None,
)
