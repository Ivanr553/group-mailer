"""Group Mailer desktop window: the pywebview window plus the Api bridge.

JS calls ``window.pywebview.api.<method>(...)``. Every method returns either
``{"ok": True, "data": ...}`` or ``{"error": {"type": ..., "message": ...}}``
(see docs/v1-design.md, "Service API").
"""

from __future__ import annotations

import functools
import logging
import logging.handlers
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

APP_NAME = "Group Mailer"
WINDOW_SIZE = (1100, 760)
MIN_SIZE = (900, 640)

GENERIC_ERROR = (
    "Something went wrong and that didn't work. Please try again. "
    "If it keeps happening, close Group Mailer and open it again."
)
CORE_MISSING_ERROR = (
    "Group Mailer couldn't start its storage. Please close it and open it again."
)

log = logging.getLogger("groupmailer.app")


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def user_config_dir() -> Path:
    """Per-computer config dir (same place as local.json in the design)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "GroupMailer"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "GroupMailer"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "GroupMailer"


def ui_dir() -> Path:
    """Folder holding index.html, from source or from a PyInstaller bundle."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates += [Path(meipass) / "groupmailer" / "ui", Path(meipass) / "ui"]
    candidates.append(Path(__file__).resolve().parent / "ui")
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return candidates[-1]


def index_html() -> Path:
    return ui_dir() / "index.html"


def setup_logging() -> Path | None:
    """Log to <config dir>/groupmailer.log. Never fails the app."""
    try:
        folder = user_config_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "groupmailer.log"
        handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        root = logging.getLogger("groupmailer")
        if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
            root.addHandler(handler)
        root.setLevel(logging.INFO)
        return path
    except Exception:  # pragma: no cover - logging must never stop the app
        return None


# ---------------------------------------------------------------------------
# Core (imported lazily: the app must still open if core has a problem)
# ---------------------------------------------------------------------------

_ERROR_MODULES = (
    "groupmailer.core.errors",
    "groupmailer.core.models",
    "groupmailer.core.service",
    "groupmailer.core",
)


def _find_base_error() -> type[BaseException] | None:
    import importlib

    for name in _ERROR_MODULES:
        try:
            mod = importlib.import_module(name)
        except Exception:
            continue
        cls = getattr(mod, "GroupMailerError", None)
        if isinstance(cls, type) and issubclass(cls, BaseException):
            return cls
    return None


def _is_app_error(exc: BaseException, base: type[BaseException] | None) -> bool:
    if base is not None and isinstance(exc, base):
        return True
    # Fallback by name, in case the error classes live somewhere unexpected.
    return any(k.__name__ == "GroupMailerError" for k in type(exc).__mro__)


def _default_service_factory() -> Any:
    from groupmailer.core.service import Service

    return Service()


# ---------------------------------------------------------------------------
# Api
# ---------------------------------------------------------------------------

SERVICE_METHODS = (
    "get_status",
    "get_settings",
    "save_settings",
    "list_groups",
    "get_group",
    "create_group",
    "rename_group",
    "add_members",
    "remove_members",
    "delete_group",
    "list_templates",
    "get_template",
    "save_template",
    "delete_template",
    "scan_spreadsheet",
    "preview",
    "send",
    "list_history",
)


def _ok(data: Any) -> dict:
    return {"ok": True, "data": data}


def _err(type_: str, message: str) -> dict:
    return {"error": {"type": type_, "message": message}}


class Api:
    """Exposed to JS as window.pywebview.api. Public methods only."""

    def __init__(self, service_factory: Callable[[], Any] | None = None) -> None:
        self._service_factory = service_factory or _default_service_factory
        self._service_obj: Any = None
        self._base_error: type[BaseException] | None = None
        self._lock = threading.RLock()  # pywebview runs each call in its own thread
        self._window: Any = None

    # -- plumbing -----------------------------------------------------------

    def _service(self) -> Any:
        if self._service_obj is None:
            self._service_obj = self._service_factory()
            self._base_error = _find_base_error()
        return self._service_obj

    def _call(self, method: str, *args: Any) -> dict:
        with self._lock:
            try:
                service = self._service()
            except Exception:
                log.exception("Could not create Service")
                return _err("StartupError", CORE_MISSING_ERROR)
            try:
                fn = getattr(service, method)
            except AttributeError:
                log.error("Service has no method %s", method)
                return _err("UnexpectedError", GENERIC_ERROR)
            try:
                return _ok(fn(*args))
            except Exception as exc:  # noqa: BLE001
                if _is_app_error(exc, self._base_error):
                    message = str(getattr(exc, "message", "") or exc).strip() or GENERIC_ERROR
                    return _err(type(exc).__name__, message)
                log.exception("Unexpected error in %s", method)
                return _err("UnexpectedError", GENERIC_ERROR)

    # -- Service methods, 1:1 ----------------------------------------------

    def get_status(self) -> dict:
        return self._call("get_status")

    def get_settings(self) -> dict:
        return self._call("get_settings")

    def save_settings(self, settings: dict) -> dict:
        return self._call("save_settings", settings)

    def list_groups(self) -> dict:
        return self._call("list_groups")

    def get_group(self, group_id: str) -> dict:
        return self._call("get_group", group_id)

    def create_group(self, name: str, members: list | None = None) -> dict:
        return self._call("create_group", name, members or [])

    def rename_group(self, group_id: str, name: str, version: int) -> dict:
        return self._call("rename_group", group_id, name, version)

    def add_members(self, group_id: str, members: list, version: int) -> dict:
        return self._call("add_members", group_id, members, version)

    def remove_members(self, group_id: str, emails: list, version: int) -> dict:
        return self._call("remove_members", group_id, emails, version)

    def delete_group(self, group_id: str) -> dict:
        return self._call("delete_group", group_id)

    def list_templates(self) -> dict:
        return self._call("list_templates")

    def get_template(self, template_id: str) -> dict:
        return self._call("get_template", template_id)

    def save_template(self, template: dict) -> dict:
        return self._call("save_template", template)

    def delete_template(self, template_id: str) -> dict:
        return self._call("delete_template", template_id)

    def scan_spreadsheet(self, path: str) -> dict:
        return self._call("scan_spreadsheet", path)

    def preview(self, group_id: str, subject: str, body: str, email_vars: dict | None = None) -> dict:
        return self._call("preview", group_id, subject, body, email_vars or {})

    def send(
        self,
        group_id: str,
        subject: str,
        body: str,
        email_vars: dict | None = None,
        template_name: str | None = None,
        skip_missing: bool = False,
    ) -> dict:
        return self._call(
            "send", group_id, subject, body, email_vars or {}, template_name, bool(skip_missing)
        )

    def list_history(self, limit: int = 50) -> dict:
        return self._call("list_history", limit)

    # -- UI-only methods -----------------------------------------------------

    def _dialog(self, kind: str, file_types: tuple[str, ...] = ()) -> dict:
        try:
            import webview

            window = self._window or (webview.windows[0] if webview.windows else None)
            if window is None:
                return _err("UnexpectedError", GENERIC_ERROR)
            enum = getattr(webview, "FileDialog", None)
            if enum is not None:
                dialog_type = enum.OPEN if kind == "open" else enum.FOLDER
            else:  # older pywebview
                dialog_type = webview.OPEN_DIALOG if kind == "open" else webview.FOLDER_DIALOG
            result = window.create_file_dialog(
                dialog_type, allow_multiple=False, file_types=file_types
            )
            if not result:
                return _ok(None)
            if isinstance(result, (list, tuple)):
                return _ok(str(result[0]))
            return _ok(str(result))
        except Exception:
            log.exception("File dialog failed")
            return _err("UnexpectedError", "The file window couldn't open. Please try again.")

    def pick_spreadsheet(self) -> dict:
        return self._dialog(
            "open", ("Spreadsheets (*.xlsx;*.xlsm;*.csv)", "All files (*.*)")
        )

    def pick_folder(self) -> dict:
        return self._dialog("folder")

    def open_folder(self, path: str) -> dict:
        try:
            if not path or not Path(path).exists():
                return _err("NotFoundError", "That folder doesn't exist any more.")
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return _ok(None)
        except Exception:
            log.exception("open_folder failed for %s", path)
            return _err("UnexpectedError", "The folder couldn't be opened. Please try again.")


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------

def run(debug: bool = False) -> None:
    setup_logging()
    import webview

    api = Api()
    index = index_html()
    log.info("Starting Group Mailer, UI at %s", index)
    # A plain local path makes pywebview serve the ui folder over its built-in
    # http server; the page uses that (http:, not file:) to know it's in the app.
    window = webview.create_window(
        APP_NAME,
        url=str(index),
        js_api=api,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=MIN_SIZE,
        text_select=True,
    )
    api._window = window
    gui = "edgechromium" if sys.platform == "win32" else None
    webview.start(gui=gui, debug=debug)
