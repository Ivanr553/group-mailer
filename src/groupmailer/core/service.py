"""The Service: every operation the app (and agents) can perform.

Method names, arguments and return shapes follow docs/v1-design.md
("Service API"). Every method takes and returns JSON-serializable values and
raises ``GroupMailerError`` subclasses with plain-language messages.
"""

from __future__ import annotations

import os
import platform
import sys
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from . import scanner, variables
from .models import (
    SENDER_MODES,
    GroupMailerError,
    Member,
    SendError,
    ValidationError,
    is_valid_email,
    normalize_email,
    to_snake_case,
    utc_now,
)
from .senders import DryRunSender, GraphSender, OutgoingEmail, OutlookSender, Sender, outlook_available
from .storage import OUTBOX_DIR, FolderStorage, atomic_write_json, read_json

APP_FOLDER_NAME = "GroupMailer"
LOCAL_SETTINGS_FILE = "local.json"
DEFAULT_SHARED_SETTINGS: dict[str, Any] = {"signature": "", "fromName": ""}
DEFAULT_SENDER_MODE = "dryrun"

SenderFactory = Callable[[str, Path, str], Sender]
"""(mode, outbox root, from name) -> Sender"""


# ---------------------------------------------------------------------------
# Per-computer locations
# ---------------------------------------------------------------------------


def user_config_dir() -> Path:
    """Where per-computer settings live (local.json)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_FOLDER_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_FOLDER_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_FOLDER_NAME


def _onedrive_roots() -> list[Path]:
    roots = []
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(var)
        if value:
            roots.append(Path(value))
    return roots


def default_data_folder() -> Path:
    """%OneDrive%\\GroupMailer, else ~/OneDrive/GroupMailer if ~/OneDrive exists, else ~/GroupMailer."""
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        return Path(onedrive) / APP_FOLDER_NAME
    home_onedrive = Path.home() / "OneDrive"
    if home_onedrive.is_dir():
        return home_onedrive / APP_FOLDER_NAME
    return Path.home() / APP_FOLDER_NAME


def is_onedrive_path(path: Path) -> bool:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        resolved = path
    for root in _onedrive_roots():
        try:
            resolved.relative_to(root.expanduser().resolve())
            return True
        except (ValueError, OSError):
            continue
    return any(part.lower().startswith("onedrive") for part in resolved.parts)


def default_computer_name() -> str:
    name = os.environ.get("COMPUTERNAME") or platform.node() or "this computer"
    return name.removesuffix(".local")


def _default_sender_factory(mode: str, outbox_root: Path, from_name: str) -> Sender:
    if mode == "outlook":
        return OutlookSender()
    if mode == "graph":
        return GraphSender()
    return DryRunSender(outbox_root, from_name)


# ---------------------------------------------------------------------------
# Input cleaning
# ---------------------------------------------------------------------------


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _clean_member(raw: Any) -> tuple[Member | None, str]:
    """(member, original value). member is None when the address is invalid."""
    if isinstance(raw, str):
        raw = {"email": raw}
    if not isinstance(raw, Mapping):
        return None, _text(raw)
    original = _text(raw.get("email"))
    email = normalize_email(original)
    if not is_valid_email(email):
        return None, original
    fields: dict[str, str] = {}
    for key, value in (raw.get("fields") or {}).items():
        clean_key = to_snake_case(str(key))
        clean_value = _text(value)
        if clean_key and clean_value and not clean_key[0].isdigit():
            fields.setdefault(clean_key, clean_value)
    member: Member = {
        "email": email,
        "firstName": _text(raw.get("firstName")),
        "lastName": _text(raw.get("lastName")),
        "fields": fields,
    }
    return member, original


def _merge_into(first: Member, later: Member) -> None:
    """Fill gaps in ``first`` from a later duplicate; never overwrite."""
    if not first["firstName"] and not first["lastName"]:
        first["firstName"], first["lastName"] = later["firstName"], later["lastName"]
    for key, value in later["fields"].items():
        first["fields"].setdefault(key, value)


def _clean_members(raws: Iterable[Any]) -> tuple[list[Member], list[str]]:
    """(unique valid members in order, invalid original values)."""
    members: list[Member] = []
    by_email: dict[str, Member] = {}
    invalid: list[str] = []
    for raw in raws or []:
        member, original = _clean_member(raw)
        if member is None:
            if original:
                invalid.append(original)
            continue
        existing = by_email.get(member["email"])
        if existing is None:
            by_email[member["email"]] = member
            members.append(member)
        else:
            _merge_into(existing, member)
    return members, invalid


def _list_some(items: list[str], limit: int = 5) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "")


def _display_name(member: Mapping[str, Any]) -> str:
    name = f"{_text(member.get('firstName'))} {_text(member.get('lastName'))}".strip()
    return name or str(member.get("email", ""))


def _clean_email_vars(email_vars: Any) -> dict[str, str]:
    if not isinstance(email_vars, Mapping):
        return {}
    return {str(k).strip(): "" if v is None else str(v) for k, v in email_vars.items()}


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class Service:
    def __init__(
        self,
        data_folder: str | Path | None = None,
        config_dir: str | Path | None = None,
        *,
        computer_name: str | None = None,
        sender_factory: SenderFactory | None = None,
        via_agent: bool = False,
    ) -> None:
        """
        data_folder: use this folder instead of the saved or default one.
        config_dir: where local.json lives (default: the user config dir).
        sender_factory: build the Sender for a mode (tests inject fakes).
        via_agent: sends are recorded as "<computer> via agent" (MCP / CLI).
        """
        self.config_dir = Path(config_dir) if config_dir else user_config_dir()
        self.computer_name = computer_name or default_computer_name()
        self.via_agent = via_agent
        self._sender_factory = sender_factory or _default_sender_factory
        self._data_folder_override = Path(data_folder).expanduser() if data_folder else None
        self._create_default_folder()
        self.storage = FolderStorage(self.data_folder, self.computer_name)

    def _create_default_folder(self) -> None:
        """On first run, create the default GroupMailer folder (e.g. inside OneDrive).

        Only the default location is created automatically, and only when its
        parent (the OneDrive folder) exists. A folder the user chose that has
        gone missing is left missing, so Settings can say so instead of quietly
        starting over with an empty folder.
        """
        if self._data_folder_override is not None:
            return
        if _text(self._read_local().get("dataFolder")):
            return
        folder = default_data_folder()
        if folder.is_dir() or not folder.parent.is_dir():
            return
        try:
            folder.mkdir(exist_ok=True)
        except OSError:
            pass

    # -- locations and settings --------------------------------------------

    @property
    def _local_path(self) -> Path:
        return self.config_dir / LOCAL_SETTINGS_FILE

    def _read_local(self) -> dict[str, Any]:
        try:
            data = read_json(self._local_path)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def data_folder(self) -> Path:
        if self._data_folder_override is not None:
            return self._data_folder_override
        saved = _text(self._read_local().get("dataFolder"))
        return Path(saved).expanduser() if saved else default_data_folder()

    def _shared_settings(self) -> dict[str, Any]:
        settings = dict(DEFAULT_SHARED_SETTINGS)
        stored = self.storage.read_settings()
        for key in DEFAULT_SHARED_SETTINGS:
            if isinstance(stored.get(key), str):
                settings[key] = stored[key]
        return settings

    @property
    def sender_mode(self) -> str:
        """Per-computer sending mode from local.json (Outlook is installed per PC).

        A senderMode left in an old shared settings.json is ignored.
        """
        mode = self._read_local().get("senderMode")
        return mode if mode in SENDER_MODES else DEFAULT_SENDER_MODE

    def get_status(self) -> dict[str, Any]:
        folder = self.data_folder
        return {
            "dataFolder": str(folder),
            "dataFolderExists": folder.is_dir(),
            "isOneDrive": is_onedrive_path(folder),
            "senderMode": self.sender_mode,
            "outlookAvailable": outlook_available(),
            "conflicts": self.storage.find_conflicts(),
            "computerName": self.computer_name,
        }

    def get_settings(self) -> dict[str, Any]:
        shared = self._shared_settings()
        return {
            "dataFolder": str(self.data_folder),
            "senderMode": self.sender_mode,
            "signature": shared["signature"],
            "fromName": shared["fromName"],
        }

    def save_settings(self, settings: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(settings, Mapping):
            raise ValidationError("Those settings couldn't be saved. Please try again.")

        # Validate everything before writing anything.
        mode: str | None = None
        if "senderMode" in settings:
            mode = _text(settings.get("senderMode"))
            if mode == "graph":
                raise ValidationError(
                    "Sending through Microsoft 365 online isn't available yet. "
                    "Please choose Practice mode or Outlook on this PC."
                )
            if mode not in SENDER_MODES:
                raise ValidationError("Please choose Practice mode or Outlook on this PC.")

        local_changes: dict[str, str] = {}
        if mode is not None:
            local_changes["senderMode"] = mode
        if "dataFolder" in settings:
            folder_text = _text(settings.get("dataFolder"))
            if not folder_text:
                raise ValidationError("Please choose a folder for Group Mailer's data.")
            folder = Path(folder_text).expanduser()
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ValidationError(
                    f"Group Mailer can't use the folder {folder}. Please choose another folder."
                ) from exc
            local_changes["dataFolder"] = str(folder)
            self._data_folder_override = None if self._data_folder_override is None else folder
            self.storage = FolderStorage(folder, self.computer_name)

        if local_changes:
            local = self._read_local()
            local.update(local_changes)
            atomic_write_json(self._local_path, local)

        shared_changes: dict[str, str] = {}
        for key in ("signature", "fromName"):
            if key in settings:
                value = settings.get(key)
                shared_changes[key] = "" if value is None else str(value).strip("\r\n ")
        if shared_changes:
            stored = self.storage.read_settings()
            stored.update(shared_changes)
            self.storage.write_settings(stored)
        return self.get_settings()

    # -- groups ------------------------------------------------------------

    def _check_name(self, kind: str, name: Any, own_id: str | None = None) -> str:
        noun = "group" if kind == "groups" else "template"
        clean = " ".join(_text(name).split())
        if not clean:
            raise ValidationError(f"Please give the {noun} a name.")
        if len(clean) > 100:
            raise ValidationError(f"Please use a shorter {noun} name (100 characters at most).")
        for record in self.storage.list_records(kind):  # type: ignore[arg-type]
            if record.get("id") != own_id and _text(record.get("name")).casefold() == clean.casefold():
                raise ValidationError(f"There's already a {noun} called “{clean}”. Please pick another name.")
        return clean

    def list_groups(self) -> list[dict[str, Any]]:
        groups = [
            {
                "id": g.get("id"),
                "name": g.get("name", ""),
                "memberCount": len(g.get("members") or []),
                "updatedAt": g.get("updatedAt"),
                "updatedBy": g.get("updatedBy"),
            }
            for g in self.storage.list_records("groups")
        ]
        return sorted(groups, key=lambda g: (str(g["name"]).casefold(), str(g["id"])))

    def get_group(self, group_id: str) -> dict[str, Any]:
        return self.storage.get_record("groups", group_id)

    def create_group(self, name: str, members: list[Any]) -> dict[str, Any]:
        clean_name = self._check_name("groups", name)
        clean, invalid = _clean_members(members)
        if invalid:
            raise ValidationError(
                f"These email addresses don't look right: {_list_some(invalid)}. "
                "Please fix or remove them and try again."
            )
        return self.storage.create_record("groups", {"name": clean_name, "members": clean})

    def rename_group(self, group_id: str, name: str, version: int) -> dict[str, Any]:
        group = self.get_group(group_id)
        group["name"] = self._check_name("groups", name, own_id=group_id)
        return self.storage.update_record("groups", group, version)

    def add_members(self, group_id: str, members: list[Any], version: int) -> dict[str, Any]:
        group = self.get_group(group_id)
        clean, invalid = _clean_members(members)
        present = {m["email"] for m in group.get("members") or []}
        added = [m for m in clean if m["email"] not in present]
        result_group = group
        if added:
            group["members"] = list(group.get("members") or []) + added
            result_group = self.storage.update_record("groups", group, version)
        elif group.get("version") != version:
            # Nothing to save, but still tell the user their copy is stale.
            self.storage.update_record("groups", group, version)
        return {
            "group": result_group,
            "addedCount": len(added),
            "alreadyPresentCount": len(clean) - len(added),
            "invalid": [{"value": value} for value in invalid],
        }

    def remove_members(self, group_id: str, emails: list[str], version: int) -> dict[str, Any]:
        group = self.get_group(group_id)
        to_remove = {normalize_email(str(e)) for e in emails or []}
        before = list(group.get("members") or [])
        kept = [m for m in before if m.get("email") not in to_remove]
        group["members"] = kept
        saved = self.storage.update_record("groups", group, version)
        return {"group": saved, "removedCount": len(before) - len(kept)}

    def delete_group(self, group_id: str) -> dict[str, Any]:
        self.storage.delete_record("groups", group_id)
        return {"deleted": group_id}

    # -- templates -----------------------------------------------------------

    @staticmethod
    def _with_variables(template: dict[str, Any]) -> dict[str, Any]:
        out = dict(template)
        out["variables"] = variables.parse_variables(template.get("subject"), template.get("body"))
        return out

    def list_templates(self) -> list[dict[str, Any]]:
        items = [
            {
                "id": t.get("id"),
                "name": t.get("name", ""),
                "subject": t.get("subject", ""),
                "variables": variables.parse_variables(t.get("subject"), t.get("body")),
                "updatedAt": t.get("updatedAt"),
            }
            for t in self.storage.list_records("templates")
        ]
        return sorted(items, key=lambda t: (str(t["name"]).casefold(), str(t["id"])))

    def get_template(self, template_id: str) -> dict[str, Any]:
        return self._with_variables(self.storage.get_record("templates", template_id))

    def save_template(self, template: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(template, Mapping):
            raise ValidationError("That template couldn't be saved. Please try again.")
        template_id = _text(template.get("id")) or None
        subject = " ".join(_text(template.get("subject")).split())
        body = variables.normalize_newlines("" if template.get("body") is None else str(template["body"]))
        bad = variables.invalid_placeholders(subject, body)
        if bad:
            raise ValidationError(variables.invalid_placeholder_message(bad))
        name = self._check_name("templates", template.get("name"), own_id=template_id)
        if template_id is None:
            saved = self.storage.create_record(
                "templates", {"name": name, "subject": subject, "body": body}
            )
            return self._with_variables(saved)
        version = template.get("version")
        if not isinstance(version, int) or isinstance(version, bool):
            raise ValidationError("That template couldn't be saved. Please reopen it and try again.")
        current = self.storage.get_record("templates", template_id)
        current.update({"name": name, "subject": subject, "body": body})
        return self._with_variables(self.storage.update_record("templates", current, version))

    def delete_template(self, template_id: str) -> dict[str, Any]:
        self.storage.delete_record("templates", template_id)
        return {"deleted": template_id}

    # -- import ----------------------------------------------------------------

    def scan_spreadsheet(self, path: str) -> dict[str, Any]:
        if not _text(path):
            raise ValidationError("Please choose a spreadsheet file.")
        return dict(scanner.scan_file(path))

    # -- compose, preview, send -------------------------------------------------

    def _plan(
        self, group: Mapping[str, Any], subject: str, body: str, email_vars: Mapping[str, str]
    ) -> dict[str, Any]:
        """Work out variables, missing values and who would be skipped."""
        subject = subject or ""
        body = body or ""
        signature = self._shared_settings()["signature"]
        bad = variables.invalid_placeholders(subject, body, signature)
        if bad:
            raise ValidationError(variables.invalid_placeholder_message(bad))
        members: list[dict[str, Any]] = list(group.get("members") or [])
        names = variables.parse_variables(subject, body, signature)
        person_vars, email_var_names = variables.split_variables(names, members)
        unresolved = [n for n in email_var_names if not email_vars.get(n, "").strip()]
        missing = []
        skipped: set[str] = set()
        for name in person_vars:
            emails = [m["email"] for m in members if not variables.resolve(name, m, email_vars)]
            if emails:
                missing.append({"variable": name, "count": len(emails), "emails": emails})
                skipped.update(emails)
        return {
            "members": members,
            "signature": signature,
            "variables": names,
            "emailVariables": email_var_names,
            "unresolved": unresolved,
            "missing": missing,
            "skipped": skipped,
        }

    @staticmethod
    def _values(names: list[str], member: Mapping[str, Any], email_vars: Mapping[str, str]) -> dict[str, str]:
        return {n: variables.resolve(n, member, email_vars) for n in names}

    def preview(
        self, group_id: str, subject: str, body: str, email_vars: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        group = self.get_group(group_id)
        ev = _clean_email_vars(email_vars)
        plan = self._plan(group, subject, body, ev)
        members = plan["members"]
        sample = None
        if members:
            chosen = next((m for m in members if m["email"] not in plan["skipped"]), members[0])
            rendered = variables.compose(
                subject, body, plan["signature"], self._values(plan["variables"], chosen, ev), keep_missing=True
            )
            sample = {
                "name": _display_name(chosen),
                "email": chosen["email"],
                "subject": rendered.subject,
                "body": rendered.text,
                "html": rendered.html,
            }
        return {
            "recipientCount": len(members),
            "sample": sample,
            "missing": plan["missing"],
            "unresolvedEmailVars": plan["unresolved"],
            "variables": plan["variables"],
            "emailVariables": plan["emailVariables"],
            "skippedIfMissing": len(plan["skipped"]),
        }

    def send(
        self,
        group_id: str,
        subject: str,
        body: str,
        email_vars: dict[str, Any] | None = None,
        template_name: str | None = None,
        skip_missing: bool = False,
    ) -> dict[str, Any]:
        group = self.get_group(group_id)
        ev = _clean_email_vars(email_vars)
        if not _text(subject):
            raise ValidationError("Please add a subject before sending.")
        plan = self._plan(group, subject, body, ev)
        members = plan["members"]
        if not members:
            raise ValidationError("This group has no people in it yet, so there's no one to send to.")
        if plan["unresolved"]:
            raise ValidationError(
                f"Please fill in {_list_some(plan['unresolved'])} before sending. "
                "These are the same for everyone, so they need a value."
            )
        skipped: set[str] = plan["skipped"]
        if skipped and not skip_missing:
            raise ValidationError(
                f"{len(skipped)} {'person is' if len(skipped) == 1 else 'people are'} missing "
                f"{_list_some([m['variable'] for m in plan['missing']])}. "
                "Fill in the missing details, or choose to send while skipping them."
            )
        targets = [m for m in members if m["email"] not in skipped]
        if not targets:
            raise ValidationError(
                "Everyone in this group is missing a value the email needs, so nothing can be sent."
            )

        settings = self._shared_settings()
        mode = self.sender_mode
        sent_at = utc_now()
        send_id = self.storage.new_send_id(sent_at)
        sender = self._sender_factory(mode, self.data_folder / OUTBOX_DIR, settings["fromName"])
        try:
            sender.start(send_id)
        except NotImplementedError as exc:
            raise SendError(
                "Sending through Microsoft 365 online isn't available yet. "
                "Please switch to Practice mode or Outlook on this PC in Settings."
            ) from exc

        failed: list[dict[str, str]] = []
        sent_count = 0
        try:
            for index, member in enumerate(targets, start=1):
                rendered = variables.compose(
                    subject, body, plan["signature"], self._values(plan["variables"], member, ev)
                )
                email = OutgoingEmail(
                    to=member["email"],
                    to_name=_display_name(member) if _display_name(member) != member["email"] else "",
                    subject=rendered.subject,
                    text=rendered.text,
                    html=rendered.html,
                )
                try:
                    sender.send(email, index)
                    sent_count += 1
                except GroupMailerError as exc:
                    failed.append({"email": member["email"], "error": exc.message})
                except Exception:  # noqa: BLE001 - one bad recipient mustn't stop the rest
                    failed.append({"email": member["email"], "error": "This email couldn't be sent."})
        finally:
            sender.finish()

        record: dict[str, Any] = {
            "id": send_id,
            "groupId": group["id"],
            "groupName": group.get("name", ""),
            "templateName": _text(template_name) or None,
            "subject": subject,
            "body": body,
            "emailVars": ev,
            "mode": mode,
            "sentAt": sent_at,
            "sentBy": f"{self.computer_name} via agent" if self.via_agent else self.computer_name,
            "recipientCount": len(targets),
            "sentCount": sent_count,
            "failedCount": len(failed),
            "failed": failed,
            "skippedCount": len(skipped) if skip_missing else 0,
            "skipped": sorted(skipped) if skip_missing else [],
        }
        result: dict[str, Any] = {
            "sendId": send_id,
            "mode": mode,
            "sentCount": sent_count,
            "failedCount": len(failed),
            "failed": failed,
            "sentAt": sent_at,
            "skippedCount": record["skippedCount"],
        }
        outbox = sender.outbox_folder
        if outbox is not None:
            result["outboxFolder"] = str(outbox)
        try:
            self.storage.add_send(record)
        except GroupMailerError:
            result["warning"] = (
                "The emails were handled, but this send couldn't be saved to History."
            )
        return result

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        try:
            limit = max(1, min(int(limit), 1000))
        except (TypeError, ValueError):
            limit = 50
        history = []
        for record in self.storage.list_sends()[:limit]:
            item = {k: v for k, v in record.items() if k != "body"}
            if item.get("mode") == "dryrun":
                folder = self.data_folder / OUTBOX_DIR / str(item.get("id"))
                if folder.is_dir():
                    item["outboxFolder"] = str(folder)
            history.append(item)
        return history

