"""Ways to send an email: practice mode (.eml files), classic Outlook, Graph.

Every sender follows the same steps: ``start(send_id)`` once (may raise
SendError if sending can't happen at all), ``send(email, index)`` per
recipient (raises SendError for that one recipient), ``finish()`` at the end.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any, Protocol

from .models import SendError

PRACTICE_FROM_ADDRESS = "practice-mode@groupmailer.invalid"


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    to_name: str
    subject: str
    text: str
    html: str


class Sender(Protocol):
    mode: str

    def start(self, send_id: str) -> None: ...

    def send(self, email: OutgoingEmail, index: int) -> None: ...

    def finish(self) -> None: ...

    @property
    def outbox_folder(self) -> Path | None: ...


def build_message(email: OutgoingEmail, from_name: str = "") -> EmailMessage:
    """An RFC 5322 message with a plain-text part and an HTML alternative."""
    msg = EmailMessage()
    msg["From"] = Address(display_name=from_name or "Group Mailer", addr_spec=PRACTICE_FROM_ADDRESS)
    msg["To"] = Address(display_name=email.to_name, addr_spec=email.to)
    msg["Subject"] = email.subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="groupmailer.invalid")
    msg["X-Unsent"] = "1"  # Outlook opens it as a draft rather than a received mail
    msg.set_content(email.text)
    msg.add_alternative(email.html, subtype="html")
    return msg


_UNSAFE_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def eml_filename(index: int, address: str) -> str:
    """'<n>-<email>.eml' with characters Windows can't use replaced."""
    return f"{index}-{_UNSAFE_FILENAME.sub('_', address)}.eml"


class DryRunSender:
    """Practice mode: writes each email as a .eml file instead of sending."""

    mode = "dryrun"

    def __init__(self, outbox_root: Path | str, from_name: str = "") -> None:
        self.outbox_root = Path(outbox_root)
        self.from_name = from_name
        self._folder: Path | None = None

    @property
    def outbox_folder(self) -> Path | None:
        return self._folder

    def start(self, send_id: str) -> None:
        folder = self.outbox_root / send_id
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SendError(
                f"The practice outbox folder couldn't be created at {folder}. "
                "Check that the Group Mailer folder is available."
            ) from exc
        self._folder = folder

    def send(self, email: OutgoingEmail, index: int) -> None:
        if self._folder is None:
            raise SendError("Practice sending wasn't started.")
        path = self._folder / eml_filename(index, email.to)
        try:
            path.write_bytes(bytes(build_message(email, self.from_name)))
        except OSError as exc:
            raise SendError("This email couldn't be saved to the practice outbox.") from exc

    def finish(self) -> None:
        pass


OUTLOOK_NOT_WINDOWS = (
    "Sending through Outlook only works on a Windows PC with the classic Outlook app. "
    "Switch to Practice mode in Settings, or use a Windows PC."
)
OUTLOOK_NOT_AVAILABLE = (
    "Group Mailer couldn't open Outlook. It needs the classic desktop Outlook app, "
    "installed and signed in. The \"new Outlook\" app can't be used for this. "
    "If you have both, turn off the \"New Outlook\" switch at the top of Outlook, "
    "or switch to Practice mode in Settings."
)


def _com_error_text(exc: BaseException) -> str:
    """Best-effort readable text from a pywintypes.com_error."""
    args: tuple[Any, ...] = getattr(exc, "args", ())
    if len(args) >= 3 and isinstance(args[2], tuple) and len(args[2]) >= 3 and args[2][2]:
        return str(args[2][2]).strip()
    if len(args) >= 2 and args[1]:
        return str(args[1]).strip()
    return str(exc).strip()


class OutlookSender:
    """Sends through classic desktop Outlook via COM (Windows only)."""

    mode = "outlook"

    def __init__(self) -> None:
        self._app: Any = None
        self._pythoncom: Any = None

    @property
    def outbox_folder(self) -> Path | None:
        return None

    def start(self, send_id: str) -> None:
        if sys.platform != "win32":
            raise SendError(OUTLOOK_NOT_WINDOWS)
        try:
            import pythoncom  # type: ignore[import-not-found]
            import win32com.client  # type: ignore[import-not-found]
        except ImportError as exc:
            raise SendError(OUTLOOK_NOT_AVAILABLE) from exc
        # pywebview runs API calls on worker threads; COM needs initialising per thread.
        pythoncom.CoInitialize()
        self._pythoncom = pythoncom
        try:
            self._app = win32com.client.Dispatch("Outlook.Application")
        except Exception as exc:  # pywintypes.com_error and friends
            self.finish()
            raise SendError(OUTLOOK_NOT_AVAILABLE) from exc

    def send(self, email: OutgoingEmail, index: int) -> None:
        if self._app is None:
            raise SendError(OUTLOOK_NOT_AVAILABLE)
        try:
            item = self._app.CreateItem(0)  # olMailItem
            item.To = email.to
            item.Subject = email.subject
            item.BodyFormat = 2  # olFormatHTML; Outlook adds the plain-text part
            item.HTMLBody = email.html
            item.Send()
        except Exception as exc:
            detail = _com_error_text(exc)
            raise SendError(
                "Outlook couldn't send this email." + (f" Outlook said: {detail}" if detail else "")
            ) from exc

    def finish(self) -> None:
        self._app = None
        if self._pythoncom is not None:
            try:
                self._pythoncom.CoUninitialize()
            finally:
                self._pythoncom = None


def outlook_available() -> bool:
    """True when classic Outlook is registered for automation (Windows only).

    Reads the registry only, so it never starts Outlook.
    """
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Outlook.Application\CLSID"):
            return True
    except OSError:
        return False


class GraphSender:
    """Microsoft Graph sending: planned for v2."""

    mode = "graph"

    @property
    def outbox_folder(self) -> Path | None:
        return None

    def start(self, send_id: str) -> None:
        raise NotImplementedError("Graph sending is planned for a later version.")

    def send(self, email: OutgoingEmail, index: int) -> None:
        raise NotImplementedError("Graph sending is planned for a later version.")

    def finish(self) -> None:
        pass
