from __future__ import annotations

import json
import os
import subprocess
import sys
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

from groupmailer.agent import cli


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(var, raising=False)
    data, config = tmp_path / "GroupMailer", tmp_path / "config"
    monkeypatch.setenv("GROUPMAILER_DATA_FOLDER", str(data))
    monkeypatch.setenv("GROUPMAILER_CONFIG_DIR", str(config))
    monkeypatch.setenv("COMPUTERNAME", "TEST-PC")
    return {"data": data, "config": config, "tmp": tmp_path}


def call(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = cli.run([*argv, "--json"])
    out = capsys.readouterr().out
    return code, json.loads(out)


def test_end_to_end_practice_mode(env: dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    members_file = env["tmp"] / "people.json"
    members_file.write_text(
        json.dumps(
            [
                {"email": "Ana@Example.org", "firstName": "Ana", "fields": {"shift": "9 AM"}},
                {"email": "ben@example.org", "firstName": "Ben", "fields": {"shift": "1 PM"}},
            ]
        )
    )
    code, out = call(capsys, "create-group", "--name", "Spring volunteers", "--members-file", str(members_file))
    assert code == 0 and out["ok"] is True
    gid = out["data"]["group"]["id"]
    assert out["data"]["memberCount"] == 2

    code, out = call(capsys, "add-members", gid, "--members-json", '["carla@example.org", "not-an-email"]')
    assert code == 0
    assert out["data"]["addedCount"] == 1
    assert out["data"]["invalid"] == [{"value": "not-an-email"}]

    code, out = call(capsys, "remove-members", gid, "--emails", "carla@example.org", "zed@example.org")
    assert code == 0 and out["data"]["removedCount"] == 1 and out["data"]["notFound"] == ["zed@example.org"]

    code, out = call(capsys, "list-groups")
    assert [g["name"] for g in out["data"]["groups"]] == ["Spring volunteers"]

    body_file = env["tmp"] / "body.txt"
    body_file.write_text("Hi {{first_name}},\n\nYour shift is {{shift}} on {{event_date}}.", encoding="utf-8")
    code, out = call(
        capsys, "save-template", "--name", "Shift reminder", "--subject", "Shift on {{event_date}}",
        "--body-file", str(body_file),
    )
    assert code == 0
    assert set(out["data"]["variables"]) == {"event_date", "first_name", "shift"}
    tid = out["data"]["id"]
    code, out = call(capsys, "list-templates")
    assert out["data"]["templates"][0]["id"] == tid

    message = ["--subject", "Shift on {{event_date}}", "--body-file", str(body_file)]

    # Per-email variable missing: not ready, no preview id.
    code, out = call(capsys, "preview", gid, *message)
    assert code == 0
    assert out["data"]["readyToSend"] is False and out["data"]["previewId"] is None

    code, out = call(capsys, "preview", gid, *message, "--var", "event_date=May 3")
    preview = out["data"]
    assert preview["readyToSend"] is True and preview["practiceMode"] is True
    assert preview["recipientCount"] == 2
    assert preview["sample"]["body"].startswith("Hi Ana,")
    pid = preview["previewId"]

    # Sending without --confirm, or with a changed value, is refused (exit 1) and doesn't burn the id.
    code, out = call(capsys, "send", gid, *message, "--var", "event_date=May 3", "--preview-id", pid)
    assert code == 1 and out["ok"] is False and "confirm" in out["error"]["message"]
    code, out = call(capsys, "send", gid, *message, "--var", "event_date=May 4", "--preview-id", pid, "--confirm")
    assert code == 1 and "preview" in out["error"]["message"]

    code, out = call(
        capsys, "send", gid, *message, "--var", "event_date=May 3", "--preview-id", pid, "--confirm",
        "--template-name", "Shift reminder",
    )
    assert code == 0, out
    sent = out["data"]
    assert sent["mode"] == "dryrun" and sent["practiceMode"] is True
    assert sent["sentCount"] == 2 and sent["failedCount"] == 0
    outbox = Path(sent["outboxFolder"])
    emls = sorted(outbox.glob("*.eml"))
    assert len(emls) == 2
    msg = BytesParser(policy=policy.default).parse(emls[0].open("rb"))
    assert msg["Subject"] == "Shift on May 3"
    assert "Your shift is 9 AM on May 3." in msg.get_body(("plain",)).get_content()

    # Reuse is refused.
    code, out = call(capsys, "send", gid, *message, "--var", "event_date=May 3", "--preview-id", pid, "--confirm")
    assert code == 1 and "already used" in out["error"]["message"]

    code, out = call(capsys, "list-history")
    record = out["data"]["sends"][0]
    assert record["sentBy"] == "TEST-PC via agent"
    assert record["templateName"] == "Shift reminder"
    assert record["mode"] == "dryrun"


def test_human_output_and_errors(env: dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(["list-groups"]) == 0
    assert "No groups yet." in capsys.readouterr().out

    assert cli.run(["create-group", "--name", "Club", "--members-json", '["ana@example.org"]']) == 0
    capsys.readouterr()
    gid = cli.AgentOps().list_groups()["groups"][0]["id"]

    assert cli.run(["preview", gid, "--subject", "Hi", "--body", "Hello"]) == 0
    text = capsys.readouterr().out
    assert "PRACTICE MODE" in text and "Preview id: pv_" in text and "--confirm" in text

    assert cli.run(["get-group", "missing-group"]) == 1
    assert "couldn't be found" in capsys.readouterr().err

    assert cli.run(["create-group", "--name", "Bad", "--members-json", "[not json"]) == 1
    assert "isn't valid JSON" in capsys.readouterr().err

    assert cli.run(["create-group", "--name", "Bad"]) == 1  # no members given
    assert "--members-json" in capsys.readouterr().err

    assert cli.run(["frobnicate"]) == 1
    assert "invalid choice" in capsys.readouterr().err

    code = cli.run(["frobnicate", "--json"])
    assert code == 1 and json.loads(capsys.readouterr().out)["ok"] is False


def test_unexpected_error_exit_code(env: dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    class Boom(cli.AgentOps):
        def list_groups(self):  # type: ignore[override]
            raise RuntimeError("disk on fire")

    assert cli.run(["list-groups", "--json"], ops=Boom()) == 2
    assert json.loads(capsys.readouterr().out)["error"]["type"] == "UnexpectedError"


def test_scan_output_feeds_create_group(env: dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    csv_file = env["tmp"] / "people.csv"
    csv_file.write_text("First Name,Email\nAna,ana@example.org\nBen,ben@example.org\n", encoding="utf-8")
    code, scan = call(capsys, "scan-spreadsheet", str(csv_file))
    assert code == 0 and len(scan["data"]["members"]) == 2
    scan_file = env["tmp"] / "scan.json"
    scan_file.write_text(json.dumps(scan))
    code, out = call(capsys, "create-group", "--name", "From CSV", "--members-file", str(scan_file))
    assert code == 0 and out["data"]["memberCount"] == 2


def test_separate_processes_share_previews(env: dict[str, Path]) -> None:
    """Real subprocesses: the preview id from one process is honored by the next."""
    run_env = {**os.environ}

    def run(*argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "groupmailer.agent.cli", *argv, "--json"],
            capture_output=True, text=True, env=run_env, timeout=60,
        )

    created = run("create-group", "--name", "Club", "--members-json", '["ana@example.org"]')
    assert created.returncode == 0, created.stderr
    gid = json.loads(created.stdout)["data"]["group"]["id"]
    preview = run("preview", gid, "--subject", "Hi", "--body", "Hello")
    pid = json.loads(preview.stdout)["data"]["previewId"]
    sent = run("send", gid, "--subject", "Hi", "--body", "Hello", "--preview-id", pid, "--confirm")
    assert sent.returncode == 0, sent.stdout + sent.stderr
    assert json.loads(sent.stdout)["data"]["sentCount"] == 1
    again = run("send", gid, "--subject", "Hi", "--body", "Hello", "--preview-id", pid, "--confirm")
    assert again.returncode == 1
