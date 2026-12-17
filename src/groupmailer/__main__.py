"""Start Group Mailer: ``python -m groupmailer``.

``--browser-preview`` prints the path to ui/index.html; open it in a normal
browser and the UI runs against the in-memory fake API (mock-api.js).
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

# Modules the design (docs/v1-design.md, "Layout") puts in groupmailer.core.
CORE_MODULES = ("models", "storage", "variables", "scanner", "senders", "service")


def smoke_test() -> int:
    """Import everything the bundled exe needs, without opening a window.

    Used by CI as ``GroupMailer.exe --smoke-test``. The exe has no console, so
    the result ("ok" or a traceback) goes to $GROUPMAILER_SMOKE_LOG if set.
    """
    import importlib

    try:
        importlib.import_module("webview")
        importlib.import_module("openpyxl")
        app = importlib.import_module("groupmailer.app")
        importlib.import_module("groupmailer.core")
        for name in CORE_MODULES:
            importlib.import_module("groupmailer.core." + name)
        if sys.platform == "win32":
            importlib.import_module("webview.platforms.winforms")
            importlib.import_module("clr")
            importlib.import_module("win32com.client")
        index = app.index_html()
        if not index.is_file():
            raise FileNotFoundError(f"UI not found: {index}")
        result, code = "ok", 0
    except BaseException:  # noqa: BLE001 - report anything, including SystemExit
        result, code = traceback.format_exc(), 1
    log_path = os.environ.get("GROUPMAILER_SMOKE_LOG")
    if log_path:
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(result + ("\n" if not result.endswith("\n") else ""))
        except OSError:
            pass
    if sys.stdout is not None:
        try:
            print(result)
        except Exception:
            pass
    return code


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # AI-agent entry points; must run before argparse and never import pywebview.
    if argv[:1] == ["mcp"]:
        from groupmailer.agent.mcp_server import run as run_mcp
        return run_mcp(argv[1:])
    if argv[:1] == ["cli"]:
        from groupmailer.agent.cli import run as run_cli
        return run_cli(argv[1:])
    parser = argparse.ArgumentParser(prog="groupmailer", description="Group Mailer")
    parser.add_argument(
        "--browser-preview",
        action="store_true",
        help="print the path to ui/index.html for opening in a browser (mock data)",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="import everything and check the UI files, then exit (for CI)",
    )
    parser.add_argument("--debug", action="store_true", help="enable the web inspector")
    args = parser.parse_args(argv)

    if args.smoke_test:
        return smoke_test()

    # Absolute imports: PyInstaller runs this file as a script.
    from groupmailer.app import index_html, run

    if args.browser_preview:
        print(index_html())
        return 0

    run(debug=args.debug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
