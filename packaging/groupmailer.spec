# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for two onefile exes:
#   GroupMailer.exe       the windowed app (pywebview UI).
#   GroupMailerAgent.exe  a console build for AI apps: `mcp` (stdio MCP server,
#                         the default with no arguments) and `cli <command>`.
#                         No pywebview/pythonnet, so it's smaller.
#
# Build from the repo root, with the project installed (pip install -e ".[dev]"):
#
#     pyinstaller --noconfirm --clean packaging/groupmailer.spec
#
# Output: dist/GroupMailer.exe and dist/GroupMailerAgent.exe (no .exe suffix on
# macOS, for local checks only).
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


# ---------------------------------------------------------------------------
# GroupMailerAgent.exe: console build for AI apps (MCP over stdio, CLI).
# A windowed exe has no console handles, so stdin/stdout pipes from an AI app
# don't reach it; this build has console=True. It never imports pywebview.

def _not_mcp_cli(name):
    # mcp.cli is the SDK's developer CLI (needs typer etc.); never used here.
    return not (name == "mcp.cli" or name.startswith("mcp.cli."))


agent_hiddenimports = (
    collect_submodules("groupmailer.core")
    + collect_submodules("groupmailer.agent")
    # The SDK imports most of itself at top level, but collect it all (bar its
    # dev CLI) so lazily imported transports/types aren't missed.
    + collect_submodules("mcp", filter=_not_mcp_cli)
    + collect_submodules("mcp_types")
)
if is_win:
    agent_hiddenimports += [
        # pywin32, used by the Outlook (COM) sender.
        "win32com",
        "win32com.client",
        "pythoncom",
        "pywintypes",
        "win32timezone",
    ]

agent_excludes = [
    "webview",
    "clr",
    "clr_loader",
    "tkinter",
    "groupmailer.app",  # the pywebview window
    "mcp.cli",
]

agent_a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "agent_launcher.py")],  # noqa: F821
    pathex=[SRC],
    binaries=[],
    datas=[],
    hiddenimports=agent_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=agent_excludes,
    noarchive=False,
    optimize=0,
)

agent_pyz = PYZ(agent_a.pure)  # noqa: F821

agent_exe = EXE(  # noqa: F821
    agent_pyz,
    agent_a.scripts,
    agent_a.binaries,
    agent_a.datas,
    [],
    name="GroupMailerAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON if os.path.isfile(ICON) else None,
)
