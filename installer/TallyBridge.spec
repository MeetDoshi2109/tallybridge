# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for the TallyBridge Windows installer.

Bundles the engine source, the pre-built web frontend and the launcher into a
single TallyBridge-Setup.exe. Build it with:  installer\\build.ps1
"""
import os
from pathlib import Path

ROOT = Path(SPECPATH).resolve()          # .../installer
REPO = ROOT.parent                       # repo root

EXCLUDE_DIRS = {
    "venv", "__pycache__", "uploads", "temp", "node_modules", "tests",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", ".buildvenv",
    "build", "release", "dist", "logs",
}
# ".env" is excluded so a developer's own settings are never baked into the exe.
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".db", ".log", ".env")


def collect(root: Path, prefix: str):
    """Return PyInstaller (source, dest_dir) pairs for a directory tree."""
    datas = []
    if not root.exists():
        return datas
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for name in filenames:
            if name.endswith(EXCLUDE_SUFFIX) or "tallybridge.db" in name:
                continue
            src = Path(dirpath) / name
            rel_parent = src.relative_to(root).parent
            datas.append((str(src), str(Path(prefix) / rel_parent)))
    return datas


datas = []
datas += collect(REPO / "engine", "engine")
datas += collect(REPO / "apps" / "web" / "dist", "apps/web/dist")
datas.append((str(ROOT / "launcher.py"), "installer"))
datas.append((str(ROOT / "assets" / "tallybridge.ico"), "installer/assets"))

ICON = str(ROOT / "assets" / "tallybridge.ico")

analysis = Analysis(
    [str(ROOT / "install.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "tkinter", "tkinter.ttk", "tkinter.scrolledtext", "tkinter.messagebox",
        "tkinter.filedialog",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="TallyBridge-Setup",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
