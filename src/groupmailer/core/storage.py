"""Storage of groups, templates, send records and shared settings.

``Storage`` is the interface; ``FolderStorage`` keeps everything as JSON files
in a folder (normally inside the synced OneDrive folder). A Microsoft Graph
backend with eTag concurrency can implement the same protocol in v2.

Rules (docs/v1-design.md, "Data folder"):
- Every write is atomic: temp file in the same folder, then ``os.replace``.
- Every update passes the ``version`` it loaded. If the file on disk has a
  different version, ``ConflictError`` is raised. Saving increments it.
- OneDrive conflict copies (any file whose name isn't ``<its id>.json``) are
  reported by ``find_conflicts()`` and never loaded.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Literal, Protocol

from .models import ConflictError, GroupMailerError, NotFoundError, make_id, random_suffix, utc_now

Kind = Literal["groups", "templates"]
KINDS: tuple[Kind, ...] = ("groups", "templates")
SENDS_DIR = "sends"
OUTBOX_DIR = "outbox"
SETTINGS_FILE = "settings.json"

_NOUNS: dict[str, str] = {"groups": "group", "templates": "template"}


class Storage(Protocol):
    """What the Service needs from a storage backend."""

    @property
    def location(self) -> str:
        """Human-readable location (folder path or URL)."""
        ...

    def exists(self) -> bool: ...

    def list_records(self, kind: Kind) -> list[dict[str, Any]]: ...

    def get_record(self, kind: Kind, record_id: str) -> dict[str, Any]: ...

    def create_record(self, kind: Kind, record: dict[str, Any]) -> dict[str, Any]: ...

    def update_record(
        self, kind: Kind, record: dict[str, Any], expected_version: int
    ) -> dict[str, Any]: ...

    def delete_record(self, kind: Kind, record_id: str) -> None: ...

    def new_send_id(self, sent_at: str) -> str: ...

    def add_send(self, record: dict[str, Any]) -> None: ...

    def list_sends(self) -> list[dict[str, Any]]: ...

    def read_settings(self) -> dict[str, Any]: ...

    def write_settings(self, settings: dict[str, Any]) -> None: ...

    def find_conflicts(self) -> list[str]: ...


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------


def atomic_write_json(path: Path, data: Any, retries: int = 5) -> None:
    """Write JSON to ``path`` atomically (temp file in the same dir + replace).

    ``os.replace`` can briefly fail on Windows while OneDrive or an antivirus
    holds the target open, so it is retried a few times.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(retries):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == retries - 1:
                    raise
                time.sleep(0.1 * (attempt + 1))
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise GroupMailerError(
            f"Group Mailer couldn't save a file in {path.parent}. "
            "Check that the folder is available and try again."
        ) from exc


def read_json(path: Path) -> Any:
    """Read a JSON file (tolerates a UTF-8 BOM)."""
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def _is_data_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() == ".json" and not path.name.startswith(".")


# ---------------------------------------------------------------------------
# FolderStorage
# ---------------------------------------------------------------------------


class FolderStorage:
    """Storage backed by a (OneDrive-synced) folder of JSON files."""

    def __init__(self, root: Path | str, actor: str) -> None:
        self.root = Path(root)
        self.actor = actor  # written to updatedBy

    @property
    def location(self) -> str:
        return str(self.root)

    def exists(self) -> bool:
        return self.root.is_dir()

    # -- paths ------------------------------------------------------------

    def _dir(self, kind: str) -> Path:
        return self.root / kind

    def _path(self, kind: Kind, record_id: str) -> Path:
        if not record_id or "/" in record_id or "\\" in record_id or record_id.startswith("."):
            raise NotFoundError(f"That {_NOUNS[kind]} couldn't be found.")
        return self._dir(kind) / f"{record_id}.json"

    def outbox_dir(self, send_id: str) -> Path:
        return self.root / OUTBOX_DIR / send_id

    # -- scanning a folder -----------------------------------------------

    def _scan_kind(self, kind: str) -> tuple[list[dict[str, Any]], list[str]]:
        """Return (canonical records, conflict paths) for one folder.

        A file is canonical when its name is ``<id>.json`` for the ``id``
        inside it. Anything else (OneDrive conflict copies such as
        ``x-DESKTOP-ABC.json``, files that can't be read) is a conflict.
        """
        folder = self._dir(kind)
        if not folder.is_dir():
            return [], []
        records: list[dict[str, Any]] = []
        conflicts: list[str] = []
        for path in sorted(folder.iterdir()):
            if not _is_data_file(path):
                continue
            try:
                data = read_json(path)
            except (OSError, ValueError):
                conflicts.append(str(path))
                continue
            if not isinstance(data, dict) or data.get("id") != path.stem:
                conflicts.append(str(path))
                continue
            records.append(data)
        return records, conflicts

    def find_conflicts(self) -> list[str]:
        conflicts: list[str] = []
        for kind in KINDS:
            conflicts.extend(self._scan_kind(kind)[1])
        folder = self._dir(SENDS_DIR)
        if folder.is_dir():
            for path in sorted(folder.iterdir()):
                if not _is_data_file(path):
                    continue
                try:
                    data = read_json(path)
                except (OSError, ValueError):
                    conflicts.append(str(path))
                    continue
                if not isinstance(data, dict) or data.get("id") != path.stem:
                    conflicts.append(str(path))
        return conflicts

    # -- groups and templates ---------------------------------------------

    def list_records(self, kind: Kind) -> list[dict[str, Any]]:
        return self._scan_kind(kind)[0]

    def get_record(self, kind: Kind, record_id: str) -> dict[str, Any]:
        path = self._path(kind, record_id)
        try:
            data = read_json(path)
        except FileNotFoundError:
            raise NotFoundError(
                f"That {_NOUNS[kind]} couldn't be found. Someone may have deleted it."
            ) from None
        except (OSError, ValueError) as exc:
            raise GroupMailerError(
                f"The file for that {_NOUNS[kind]} can't be read right now. "
                "If OneDrive is still syncing, wait a moment and try again."
            ) from exc
        if not isinstance(data, dict) or data.get("id") != record_id:
            raise GroupMailerError(f"The file for that {_NOUNS[kind]} looks damaged.")
        return data

    def new_id(self, kind: Kind, name: str) -> str:
        fallback = _NOUNS[kind]
        while True:
            record_id = make_id(name, fallback)
            if not self._path(kind, record_id).exists():
                return record_id

    def create_record(self, kind: Kind, record: dict[str, Any]) -> dict[str, Any]:
        """Save a new record. Assigns id (unless given), timestamps, version 1."""
        now = utc_now()
        new = dict(record)
        new["id"] = new.get("id") or self.new_id(kind, str(new.get("name", "")))
        new["createdAt"] = now
        new["updatedAt"] = now
        new["updatedBy"] = self.actor
        new["version"] = 1
        path = self._path(kind, new["id"])
        if path.exists():
            raise ConflictError(f"A {_NOUNS[kind]} with that id already exists.")
        atomic_write_json(path, new)
        return new

    def update_record(
        self, kind: Kind, record: dict[str, Any], expected_version: int
    ) -> dict[str, Any]:
        """Save changes to an existing record if nobody else saved it first."""
        current = self.get_record(kind, str(record.get("id", "")))
        if current.get("version") != expected_version:
            who = current.get("updatedBy") or "another computer"
            raise ConflictError(
                f"This {_NOUNS[kind]} was changed on {who} after you opened it. "
                "It has been reloaded with the latest changes; please make your change again."
            )
        new = dict(record)
        new["createdAt"] = current.get("createdAt", new.get("createdAt"))
        new["updatedAt"] = utc_now()
        new["updatedBy"] = self.actor
        new["version"] = int(expected_version) + 1
        atomic_write_json(self._path(kind, new["id"]), new)
        return new

    def delete_record(self, kind: Kind, record_id: str) -> None:
        path = self._path(kind, record_id)
        try:
            path.unlink()
        except FileNotFoundError:
            raise NotFoundError(
                f"That {_NOUNS[kind]} couldn't be found. Someone may have deleted it already."
            ) from None
        except OSError as exc:
            raise GroupMailerError(
                f"That {_NOUNS[kind]} couldn't be deleted right now. Please try again."
            ) from exc

    # -- sends ------------------------------------------------------------

    def new_send_id(self, sent_at: str) -> str:
        """'<yyyymmdd-hhmmss>-<6 random>' from an ISO timestamp."""
        stamp = sent_at.replace("-", "").replace(":", "").replace("Z", "")
        date_part, _, time_part = stamp.partition("T")
        return f"{date_part}-{time_part[:6]}-{random_suffix()}"

    def add_send(self, record: dict[str, Any]) -> None:
        atomic_write_json(self._dir(SENDS_DIR) / f"{record['id']}.json", record)

    def list_sends(self) -> list[dict[str, Any]]:
        """All readable send records, newest first."""
        folder = self._dir(SENDS_DIR)
        if not folder.is_dir():
            return []
        sends: list[dict[str, Any]] = []
        for path in folder.iterdir():
            if not _is_data_file(path):
                continue
            try:
                data = read_json(path)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("id") == path.stem:
                sends.append(data)
        sends.sort(key=lambda s: (str(s.get("sentAt", "")), str(s.get("id", ""))), reverse=True)
        return sends

    # -- shared settings --------------------------------------------------

    def read_settings(self) -> dict[str, Any]:
        path = self.root / SETTINGS_FILE
        try:
            data = read_json(path)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def write_settings(self, settings: dict[str, Any]) -> None:
        atomic_write_json(self.root / SETTINGS_FILE, settings)
