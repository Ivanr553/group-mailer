from __future__ import annotations

import json
import re
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest
from openpyxl import Workbook

from groupmailer.core.models import ConflictError, NotFoundError, SendError, ValidationError
from groupmailer.core.senders import OutgoingEmail
from groupmailer.core.service import Service


def make_spreadsheet(path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    rows = [
        ["First Name", "Last Name", "Contact Email", "Shift"],
        ["Ana", "Diaz", "ana@example.org", "9 AM"],
        ["Ben", "Okafor", "ben@example.org", ""],
        ["", "", "carla@example.org", "1 PM"],
        ["Dan", "Chen", "dan@@example.org", "1 PM"],
    ]
    for row in rows:
        ws.append([v if v != "" else None for v in row])
    wb.save(path)
    return path


def test_status_and_settings(service: Service, tmp_path: Path) -> None:
    status = service.get_status()
    assert status["dataFolder"] == str(tmp_path / "GroupMailer")
    assert status["dataFolderExists"] is False
    assert status["senderMode"] == "dryrun"
    assert status["conflicts"] == []
    assert status["computerName"] == "TEST-PC"

    saved = service.save_settings({"signature": "Thanks,\nAna", "fromName": "Spring Club"})
    assert saved == {
        "dataFolder": str(tmp_path / "GroupMailer"),
        "senderMode": "dryrun",
        "signature": "Thanks,\nAna",
        "fromName": "Spring Club",
    }
    shared = json.loads((tmp_path / "GroupMailer" / "settings.json").read_text(encoding="utf-8"))
    assert shared["signature"] == "Thanks,\nAna"
    with pytest.raises(ValidationError):
        service.save_settings({"senderMode": "graph"})
    with pytest.raises(ValidationError):
        service.save_settings({"senderMode": "pigeon", "signature": "not saved"})
    assert service.get_settings()["signature"] == "Thanks,\nAna"  # nothing written on error


def test_sender_mode_is_per_computer(tmp_path: Path) -> None:
    data = tmp_path / "GroupMailer"
    data.mkdir()
    # An old shared settings.json with senderMode is ignored.
    (data / "settings.json").write_text(
        json.dumps({"senderMode": "outlook", "signature": "Hi"}), encoding="utf-8"
    )
    pc1 = Service(data_folder=data, config_dir=tmp_path / "pc1", computer_name="PC1")
    pc2 = Service(data_folder=data, config_dir=tmp_path / "pc2", computer_name="PC2")
    assert pc1.get_settings()["senderMode"] == "dryrun"
    assert pc1.get_settings()["signature"] == "Hi"

    saved = pc1.save_settings({"senderMode": "outlook"})
    assert saved["senderMode"] == "outlook"
    assert pc1.get_status()["senderMode"] == "outlook"
    assert json.loads((tmp_path / "pc1" / "local.json").read_text(encoding="utf-8")) == {"senderMode": "outlook"}
    assert pc2.get_settings()["senderMode"] == "dryrun"  # other PC unaffected
    assert pc2.get_status()["senderMode"] == "dryrun"

    pc2.save_settings({"signature": "Bye"})
    assert pc1.get_settings()["signature"] == "Bye"  # signature is still shared
    shared = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert shared["signature"] == "Bye"

    # Sending uses the computer's own mode: PC2 writes practice .eml files.
    group = pc2.create_group("G", ["ana@example.org"])
    result = pc2.send(group["id"], "Hi", "Hello", {}, None, False)
    assert result["mode"] == "dryrun" and "outboxFolder" in result


def test_data_folder_is_saved_per_computer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OneDrive", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    config = tmp_path / "config"
    svc = Service(config_dir=config, computer_name="PC")
    assert svc.get_settings()["dataFolder"] == str(tmp_path / "home" / "GroupMailer")

    monkeypatch.setenv("OneDrive", str(tmp_path / "home" / "OneDrive"))
    assert Service(config_dir=config).data_folder == tmp_path / "home" / "OneDrive" / "GroupMailer"
    assert Service(config_dir=config).get_status()["isOneDrive"] is True

    chosen = tmp_path / "Shared" / "GM"
    svc.save_settings({"dataFolder": str(chosen)})
    assert chosen.is_dir()
    local = json.loads((config / "local.json").read_text(encoding="utf-8"))
    assert local == {"dataFolder": str(chosen)}
    assert Service(config_dir=config).data_folder == chosen


def test_group_lifecycle_and_conflicts(service: Service) -> None:
    group = service.create_group(
        "Spring volunteers",
        [
            {"email": " Ana@Example.org ", "firstName": "Ana", "lastName": "Diaz", "fields": {"Shift": "9 AM", "x": ""}},
            {"email": "ana@example.org", "fields": {"team": "Setup"}},
            "ben@example.org",
        ],
    )
    assert re.fullmatch(r"spring-volunteers-[a-z0-9]{6}", group["id"])
    assert group["members"] == [
        {"email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz", "fields": {"shift": "9 AM", "team": "Setup"}},
        {"email": "ben@example.org", "firstName": "", "lastName": "", "fields": {}},
    ]
    with pytest.raises(ValidationError, match="already a group"):
        service.create_group("spring VOLUNTEERS", [])
    with pytest.raises(ValidationError, match="don't look right"):
        service.create_group("Other", ["nope@@x.org"])

    added = service.add_members(group["id"], ["carla@example.org", "BEN@example.org", "bad@"], group["version"])
    assert (added["addedCount"], added["alreadyPresentCount"]) == (1, 1)
    assert added["invalid"] == [{"value": "bad@"}]
    assert added["group"]["version"] == 2

    with pytest.raises(ConflictError):
        service.rename_group(group["id"], "Old copy", group["version"])  # stale version 1
    renamed = service.rename_group(group["id"], "Spring crew", 2)
    removed = service.remove_members(group["id"], ["BEN@example.org"], renamed["version"])
    assert removed["removedCount"] == 1
    assert [m["email"] for m in removed["group"]["members"]] == ["ana@example.org", "carla@example.org"]

    assert service.list_groups() == [
        {"id": group["id"], "name": "Spring crew", "memberCount": 2,
         "updatedAt": removed["group"]["updatedAt"], "updatedBy": "TEST-PC"}
    ]
    assert service.delete_group(group["id"]) == {"deleted": group["id"]}
    with pytest.raises(NotFoundError):
        service.get_group(group["id"])


def test_conflict_copy_shows_in_status(service: Service, tmp_path: Path) -> None:
    group = service.create_group("Team", ["a@example.org"])
    folder = tmp_path / "GroupMailer" / "groups"
    copy = folder / f"{group['id']}-DESKTOP-ABC.json"
    copy.write_text((folder / f"{group['id']}.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert service.get_status()["conflicts"] == [str(copy)]
    assert len(service.list_groups()) == 1


def test_templates(service: Service) -> None:
    created = service.save_template({"name": "Shift reminder", "subject": "Your {{ shift }} shift", "body": "Hi {{first_name}},\nSee you {{event_date}}."})
    assert created["variables"] == ["shift", "first_name", "event_date"]
    assert created["version"] == 1
    updated = service.save_template({**created, "subject": "Reminder"})
    assert updated["version"] == 2
    with pytest.raises(ConflictError):
        service.save_template({**created, "subject": "stale"})
    with pytest.raises(ValidationError, match="can't be filled in"):
        service.save_template({"name": "Bad", "subject": "Hi {{First Name}}", "body": ""})
    listed = service.list_templates()
    assert listed == [{"id": created["id"], "name": "Shift reminder", "subject": "Reminder",
                       "variables": ["first_name", "event_date"], "updatedAt": updated["updatedAt"]}]
    assert service.get_template(created["id"])["variables"] == ["first_name", "event_date"]
    service.delete_template(created["id"])
    assert service.list_templates() == []


SUBJECT = "{{event}}: your shift"
BODY = "Hi {{first_name}},\n\nYour shift is {{ shift }} on {{event_date}}.\n<See you!>"


def test_end_to_end_scan_preview_send_history(service: Service, tmp_path: Path) -> None:
    service.save_settings({"signature": "Thanks,\nThe Spring team"})
    scan = service.scan_spreadsheet(str(make_spreadsheet(tmp_path / "Volunteers.xlsx")))
    assert scan["foundCount"] == 4 and len(scan["members"]) == 3 and len(scan["invalid"]) == 1
    group = service.create_group("Spring volunteers", scan["members"])
    assert group["members"][0] == {"email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz", "fields": {"shift": "9 AM"}}

    # Preview with missing values: Ben has no shift, Carla no first name; event/event_date not set.
    preview = service.preview(group["id"], SUBJECT, BODY, {"event": "Spring Fair"})
    assert preview["recipientCount"] == 3
    assert preview["variables"] == ["event", "first_name", "shift", "event_date"]
    assert preview["emailVariables"] == ["event", "event_date"]
    assert preview["unresolvedEmailVars"] == ["event_date"]
    assert preview["missing"] == [
        {"variable": "first_name", "count": 1, "emails": ["carla@example.org"]},
        {"variable": "shift", "count": 1, "emails": ["ben@example.org"]},
    ]
    assert preview["skippedIfMissing"] == 2
    sample = preview["sample"]
    assert (sample["name"], sample["email"]) == ("Ana Diaz", "ana@example.org")
    assert sample["subject"] == "Spring Fair: your shift"
    assert sample["body"] == "Hi Ana,\n\nYour shift is 9 AM on {{event_date}}.\n<See you!>\n\nThanks,\nThe Spring team\n"

    # Unset per-email variable always blocks; missing per-person blocks unless skipping.
    with pytest.raises(ValidationError, match="event_date"):
        service.send(group["id"], SUBJECT, BODY, {"event": "Spring Fair"}, "Reminder", True)
    email_vars = {"event": "Spring Fair", "event_date": "May 3"}
    with pytest.raises(ValidationError, match="2 people are missing"):
        service.send(group["id"], SUBJECT, BODY, email_vars, "Reminder", False)

    result = service.send(group["id"], SUBJECT, BODY, email_vars, "Reminder", True)
    assert result["mode"] == "dryrun"
    assert (result["sentCount"], result["failedCount"], result["failed"]) == (1, 0, [])
    assert result["skippedCount"] == 2
    assert re.fullmatch(r"\d{8}-\d{6}-[a-z0-9]{6}", result["sendId"])
    outbox = Path(result["outboxFolder"])
    assert outbox == tmp_path / "GroupMailer" / "outbox" / result["sendId"]
    emls = sorted(outbox.iterdir())
    assert [p.name for p in emls] == ["1-ana@example.org.eml"]
    msg = BytesParser(policy=policy.default).parsebytes(emls[0].read_bytes())
    assert msg["Subject"] == "Spring Fair: your shift"
    assert msg["To"].addresses[0].addr_spec == "ana@example.org"
    html = msg.get_body(preferencelist=("html",)).get_content()
    assert "Your shift is 9 AM on May 3.<br>\n&lt;See you!&gt;" in html
    assert "{{" not in msg.get_body(preferencelist=("plain",)).get_content()

    record_path = tmp_path / "GroupMailer" / "sends" / f"{result['sendId']}.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["groupId"] == group["id"]
    assert record["templateName"] == "Reminder"
    assert record["body"] == BODY
    assert record["emailVars"] == email_vars
    assert record["mode"] == "dryrun"
    assert record["sentBy"] == "TEST-PC"
    assert (record["recipientCount"], record["sentCount"], record["failedCount"]) == (1, 1, 0)
    assert record["sentAt"] == result["sentAt"] and record["sentAt"].endswith("Z")

    # Fill in the gaps and send to everyone.
    full = service.send(group["id"], "Hello", "Hi {{email}}", {}, None, False)
    assert full["sentCount"] == 3
    assert len(list(Path(full["outboxFolder"]).iterdir())) == 3

    history = service.list_history()
    assert [h["id"] for h in history][:2] == sorted([full["sendId"], result["sendId"]], reverse=True)
    assert all("body" not in h for h in history)
    assert history[0]["outboxFolder"]
    assert len(service.list_history(limit=1)) == 1


class FlakySender:
    """Fails for one address, like an Outlook error on a single message."""

    mode = "outlook"

    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    @property
    def outbox_folder(self) -> None:
        return None

    def start(self, send_id: str) -> None:
        pass

    def send(self, email: OutgoingEmail, index: int) -> None:
        if email.to.startswith("ben"):
            raise SendError("Outlook couldn't send this email.")
        self.sent.append(email)

    def finish(self) -> None:
        pass


def test_failures_are_recorded_and_agent_sends_marked(tmp_path: Path) -> None:
    flaky = FlakySender()
    svc = Service(
        data_folder=tmp_path / "GM", config_dir=tmp_path / "cfg", computer_name="PC1",
        sender_factory=lambda mode, outbox, from_name: flaky, via_agent=True,
    )
    svc.save_settings({"senderMode": "outlook"})
    group = svc.create_group("G", ["ana@example.org", "ben@example.org"])
    result = svc.send(group["id"], "Hi", "Hello", {}, None, False)
    assert result["mode"] == "outlook"
    assert (result["sentCount"], result["failedCount"]) == (1, 1)
    assert result["failed"] == [{"email": "ben@example.org", "error": "Outlook couldn't send this email."}]
    assert "outboxFolder" not in result
    record = svc.list_history()[0]
    assert record["sentBy"] == "PC1 via agent"
    assert record["failed"] == result["failed"]


def test_send_guards(service: Service) -> None:
    empty = service.create_group("Empty", [])
    with pytest.raises(ValidationError, match="no people"):
        service.send(empty["id"], "Hi", "Hello", {}, None, False)
    group = service.create_group("G", ["ana@example.org"])
    with pytest.raises(ValidationError, match="subject"):
        service.send(group["id"], "  ", "Hello", {}, None, False)
    with pytest.raises(ValidationError, match="Everyone"):
        service.send(group["id"], "Hi", "Hi {{first_name}}", {}, None, True)
    with pytest.raises(ValidationError, match="can't be filled in"):
        service.preview(group["id"], "Hi", "Hi {{First Name}}", {})
    with pytest.raises(NotFoundError):
        service.preview("missing-abc123", "Hi", "Hello", {})
    assert service.preview(empty["id"], "Hi", "Hello", {})["sample"] is None


def test_default_folder_created_on_first_run(tmp_path, monkeypatch):
    from groupmailer.core import service as service_mod

    onedrive = tmp_path / "OneDrive"
    onedrive.mkdir()
    monkeypatch.setattr(service_mod, "default_data_folder", lambda: onedrive / "GroupMailer")
    svc = service_mod.Service(config_dir=tmp_path / "cfg", computer_name="PC1")
    status = svc.get_status()
    assert status["dataFolderExists"] is True
    assert (onedrive / "GroupMailer").is_dir()


def test_default_folder_not_created_without_parent(tmp_path, monkeypatch):
    from groupmailer.core import service as service_mod

    missing_parent = tmp_path / "NoOneDrive" / "GroupMailer"
    monkeypatch.setattr(service_mod, "default_data_folder", lambda: missing_parent)
    service_mod.Service(config_dir=tmp_path / "cfg", computer_name="PC1")
    assert not missing_parent.exists()
