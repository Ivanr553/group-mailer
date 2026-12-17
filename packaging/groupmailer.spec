# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for one folder ("onedir") holding two exes:
#   GroupMailer.exe       the windowed app (pywebview UI).
#   GroupMailerAgent.exe  a console build for AI apps: `mcp` (stdio MCP server,
#                         the default with no arguments) and `cli <command>`.
#                         It never imports pywebview/pythonnet.
# Both exes share one _internal folder (Python runtime, DLLs, UI files), and
# packaging/installer.iss turns the folder into GroupMailer-Setup.exe.
#
# Build from the repo root, with the project installed (pip install -e ".[dev]"):
#
#     pyinstaller --noconfirm --clean packaging/groupmailer.spec
#
# Output: dist/GroupMailer/ containing GroupMailer.exe, GroupMailerAgent.exe and
# _internal/ (no .exe suffix on macOS, for local checks only).
#
# Why onedir and not onefile: a onefile exe unpacks a Python runtime into %TEMP%
# and runs it, which is exactly what antivirus heuristics look for; Windows
# Defender flagged the onefile GroupMailer.exe. A normal installed folder with
# a version resource looks like any other app.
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
# - Each exe gets a Windows version resource (Properties > Details), generated
#   into the work folder from groupmailer.__version__ by make_version_info.py.
# - Sharing one COLLECT: each exe embeds its own Python modules (PYZ), so the
#   agent still never loads pywebview; only binaries/data files are shared, and
#   both Analyses run on the same Python, so same-named files are identical.

import os
import sys

from PyInstaller.compat import is_win
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))  # noqa: F821 (SPECPATH is set by PyInstaller)
SRC = os.path.join(ROOT, "src")
UI_DIR = os.path.join(SRC, "groupmailer", "ui")
ICON = os.path.join(SPECPATH, "groupmailer.ico")  # noqa: F821

sys.path.insert(0, SPECPATH)  # noqa: F821
import make_version_info  # noqa: E402  (packaging/make_version_info.py)

GUI_VERSION_FILE = make_version_info.write_version_file(
    os.path.join(workpath, "version-GroupMailer.txt"),  # noqa: F821 (workpath is set by PyInstaller)
    "GroupMailer",
    "Group Mailer",
)
AGENT_VERSION_FILE = make_version_info.write_version_file(
    os.path.join(workpath, "version-GroupMailerAgent.txt"),  # noqa: F821
    "GroupMailerAgent",
    "Group Mailer for AI apps (MCP server and command line)",
)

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
    [],
    exclude_binaries=True,  # onedir: binaries and datas go to COLLECT below
    name="GroupMailer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON if os.path.isfile(ICON) else None,
    version=GUI_VERSION_FILE,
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
    [],
    exclude_binaries=True,
    name="GroupMailerAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON if os.path.isfile(ICON) else None,
    version=AGENT_VERSION_FILE,
)


# ---------------------------------------------------------------------------
# One folder, both exes: dist/GroupMailer/{GroupMailer.exe, GroupMailerAgent.exe,
# _internal/}. COLLECT drops duplicate destination names, so files both builds
# need (python3xx.dll, base_library.zip, ...) are stored once.

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    agent_exe,
    agent_a.binaries,
    agent_a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="GroupMailer",
)
