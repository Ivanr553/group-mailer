# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for GroupMailer.exe (onefile, windowed).
#
# Build from the repo root, with the project installed (pip install -e ".[dev]"):
#
#     pyinstaller --noconfirm --clean packaging/groupmailer.spec
#
# Output: dist/GroupMailer.exe (dist/GroupMailer on macOS, for local checks only).
#
# Notes:
# - pywebview ships its own PyInstaller hook (webview/__pyinstaller, plus one in
#   pyinstaller-hooks-contrib) that collects the WebView2 DLLs from webview/lib
#   and the JS in webview/js. pyinstaller-hooks-contrib also has hooks for
#   clr / clr_loader (pythonnet, including Python.Runtime.dll) and win32com.
#   The hidden imports below cover what those hooks can't see: the Windows GUI
#   backend is imported inside a function in webview.guilib, and win32com is
#   only imported lazily by the Outlook sender.
# - UPX is off: UPX-packed exes trigger far more antivirus false positives.

import os
import sys

from PyInstaller.compat import is_win
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))  # noqa: F821 (SPECPATH is set by PyInstaller)
SRC = os.path.join(ROOT, "src")
UI_DIR = os.path.join(SRC, "groupmailer", "ui")
ICON = os.path.join(SPECPATH, "groupmailer.ico")  # noqa: F821

if not os.path.isfile(os.path.join(UI_DIR, "index.html")):
    raise SystemExit(f"groupmailer.spec: UI assets not found at {UI_DIR} (expected index.html)")

# Make the package importable for collect_submodules even without an editable install.
if SRC not in sys.path:
    sys.path.insert(0, SRC)

hiddenimports = collect_submodules("groupmailer")

if is_win:
    hiddenimports += [
        # pywebview Windows backend (WinForms host + Edge WebView2).
        "webview.platforms.winforms",
        "webview.platforms.edgechromium",
        # pythonnet, used by the WinForms backend.
        "clr",
        "clr_loader",
        # pywin32, used by the Outlook (COM) sender.
        "win32com",
        "win32com.client",
        "pythoncom",
        "pywintypes",
        "win32timezone",
    ]

excludes = [
    # pywebview backends we never use; keeps PyInstaller from chasing Qt/GTK/CEF.
    "webview.platforms.android",
    "webview.platforms.cef",
    "webview.platforms.gtk",
    "webview.platforms.qt",
    "tkinter",
]
if is_win:
    excludes.append("webview.platforms.cocoa")

a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "launcher.py")],  # noqa: F821
    pathex=[SRC],
    binaries=[],
    datas=[(UI_DIR, "groupmailer/ui")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GroupMailer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON if os.path.isfile(ICON) else None,
)
