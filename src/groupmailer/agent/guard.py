"""Preview tokens: an agent can only send exactly what it previewed.

``preview_email`` issues a one-time ``preview_id`` bound to a hash of what
would go out: the group (id and version), the subject, body, per-email
variables and skip-missing choice, plus the sending mode and signature in force
at preview time. ``send_email`` must present that id, within 15 minutes, with
identical inputs and ``confirm=True``. Anything else is refused with a message
telling the agent to preview again and get the person's approval.

The MCP server is one long-lived process, but every CLI call is its own
process, so pending previews are kept in a small JSON file in the per-computer
config dir (``agent-previews.json``), pruned whenever it is touched.

This is a guard rail for well-meaning agents, not a security boundary: an
agent with unrestricted shell access to this computer could edit these files.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groupmailer.core.models import ValidationError
from groupmailer.core.storage import atomic_write_json, read_json

PREVIEWS_FILE = "agent-previews.json"
PREVIEW_TTL_SECONDS = 15 * 60
_LOCK_STALE_SECONDS = 30.0
_LOCK_WAIT_SECONDS = 10.0

PREVIEW_AGAIN = (
    "Please call preview_email (CLI: `preview`) again with exactly what you want to send, show that preview "
    "to the person, and send only after they clearly approve it."
)


class PreviewRequiredError(ValidationError):
    """send_email was called without a valid, matching, confirmed preview."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"{reason} {PREVIEW_AGAIN}")
        self.reason = reason


# ---------------------------------------------------------------------------
# Fingerprints
# ---------------------------------------------------------------------------


def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _clean_vars(email_vars: Mapping[str, Any] | None) -> dict[str, str]:
    if not email_vars:
        return {}
    return {str(k).strip(): "" if v is None else str(v) for k, v in email_vars.items()}


@dataclass(frozen=True)
class Fingerprint:
    """Hashes of the parts of a send, kept apart so a refusal can say what changed."""

    group_id: str
    group: str
    content: str
    settings: str

    @property
    def combined(self) -> str:
        return _digest([self.group_id, self.group, self.content, self.settings])

    def as_dict(self) -> dict[str, str]:
        return {"groupId": self.group_id, "group": self.group, "content": self.content, "settings": self.settings}


def fingerprint(
    *,
    group_id: str,
    group_version: Any,
    subject: str,
    body: str,
    email_vars: Mapping[str, Any] | None,
    skip_missing: bool,
    sender_mode: str = "",
    signature: str = "",
) -> Fingerprint:
    """Hash everything that decides who gets what, and how it goes out."""
    return Fingerprint(
        group_id=str(group_id),
        group=_digest([str(group_id), group_version]),
        content=_digest(
            {
                "subject": subject or "",
                "body": (body or "").replace("\r\n", "\n").replace("\r", "\n"),
                "emailVars": _clean_vars(email_vars),
                "skipMissing": bool(skip_missing),
            }
        ),
        settings=_digest({"senderMode": sender_mode or "", "signature": signature or ""}),
    )


# ---------------------------------------------------------------------------
# The guard
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IssuedPreview:
    preview_id: str
    expires_at: float

    @property
    def expires_at_iso(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.expires_at))


class PreviewGuard:
    def __init__(
        self,
        config_dir: str | Path,
        *,
        ttl_seconds: int = PREVIEW_TTL_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(config_dir) / PREVIEWS_FILE
        self.ttl_seconds = ttl_seconds
        self._clock = clock

    # -- file handling -------------------------------------------------------

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Cross-process lock (a lock file created exclusively)."""
        lock = self.path.with_name(self.path.name + ".lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + _LOCK_WAIT_SECONDS
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > _LOCK_STALE_SECONDS:
                        lock.unlink(missing_ok=True)
                        continue
                except OSError:
                    continue
                if time.monotonic() > deadline:
                    raise ValidationError(
                        "Group Mailer is busy with another request. Please try again in a moment."
                    ) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            lock.unlink(missing_ok=True)

    def _load(self) -> dict[str, Any]:
        try:
            data = read_json(self.path)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        pending = data.get("pending") if isinstance(data.get("pending"), dict) else {}
        used = data.get("used") if isinstance(data.get("used"), dict) else {}
        return {"pending": pending, "used": used}

    def _prune(self, data: dict[str, Any], now: float) -> None:
        data["pending"] = {
            k: v
            for k, v in data["pending"].items()
            if isinstance(v, dict) and isinstance(v.get("expiresAt"), (int, float)) and v["expiresAt"] > now
        }
        # Remember used ids for one more TTL so a reuse gets a clear message.
        data["used"] = {
            k: v for k, v in data["used"].items() if isinstance(v, (int, float)) and v + self.ttl_seconds > now
        }

    def _save(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.path, data)

    # -- public API ------------------------------------------------------------

    def issue(self, fp: Fingerprint) -> IssuedPreview:
        now = self._clock()
        preview_id = "pv_" + secrets.token_hex(6)
        expires = now + self.ttl_seconds
        with self._locked():
            data = self._load()
            self._prune(data, now)
            data["pending"][preview_id] = {
                "createdAt": now,
                "expiresAt": expires,
                "fingerprint": fp.combined,
                "parts": fp.as_dict(),
            }
            self._save(data)
        return IssuedPreview(preview_id, expires)

    def redeem(self, preview_id: Any, fp: Fingerprint, confirm: Any) -> None:
        """Consume ``preview_id`` if it matches ``fp``; raise PreviewRequiredError otherwise.

        The id is consumed only on success, so a refused attempt never burns
        the preview the person actually approved.
        """
        pid = "" if preview_id is None else str(preview_id).strip()
        if not pid:
            raise PreviewRequiredError("Sending needs a preview_id from preview_email, and none was given.")
        if confirm is not True:
            raise PreviewRequiredError(
                "Sending needs confirm=true (CLI: --confirm), set only after the person has seen the preview "
                "and explicitly said to send it."
            )
        now = self._clock()
        with self._locked():
            data = self._load()
            entry = data["pending"].get(pid)  # looked up before pruning, to report expiry
            self._prune(data, now)
            if pid in data["used"]:
                self._save(data)
                raise PreviewRequiredError("That preview was already used for a send, and each preview works once.")
            if entry is None:
                self._save(data)
                raise PreviewRequiredError("That preview_id isn't one Group Mailer knows about.")
            if not isinstance(entry.get("expiresAt"), (int, float)) or entry["expiresAt"] <= now:
                self._save(data)
                minutes = self.ttl_seconds // 60
                raise PreviewRequiredError(f"That preview has expired (previews last {minutes} minutes).")
            if entry.get("fingerprint") != fp.combined:
                parts = entry.get("parts") or {}
                if parts.get("groupId") != fp.group_id:
                    reason = "That preview was for a different group."
                elif parts.get("group") != fp.group:
                    reason = "The group's members changed since that preview."
                elif parts.get("content") != fp.content:
                    reason = (
                        "The subject, body, variables or skip-missing choice are not exactly "
                        "the same as in that preview."
                    )
                elif parts.get("settings") != fp.settings:
                    reason = "The sending mode or the signature changed since that preview."
                else:
                    reason = "What you're sending doesn't match that preview."
                self._save(data)
                raise PreviewRequiredError(reason)
            del data["pending"][pid]
            data["used"][pid] = now
            self._save(data)
