from __future__ import annotations

import json
from pathlib import Path

import pytest

from groupmailer.agent.guard import PREVIEWS_FILE, PreviewGuard, PreviewRequiredError, fingerprint
from groupmailer.agent.ops import AgentOps
from groupmailer.core import Service, ValidationError


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def fp(**overrides):
    base = dict(
        group_id="g1",
        group_version=1,
        subject="Hi {{first_name}}",
        body="Hello",
        email_vars={"when": "Monday"},
        skip_missing=False,
        sender_mode="dryrun",
        signature="",
    )
    base.update(overrides)
    return fingerprint(**base)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def guard(tmp_path: Path, clock: Clock) -> PreviewGuard:
    return PreviewGuard(tmp_path / "cfg", clock=clock)


# -- PreviewGuard rules ----------------------------------------------------------


def test_matching_preview_redeems_once(guard: PreviewGuard) -> None:
    issued = guard.issue(fp())
    guard.redeem(issued.preview_id, fp(), confirm=True)
    with pytest.raises(PreviewRequiredError, match="already used"):
        guard.redeem(issued.preview_id, fp(), confirm=True)


def test_no_preview(guard: PreviewGuard) -> None:
    with pytest.raises(PreviewRequiredError, match="preview_id"):
        guard.redeem("", fp(), confirm=True)
    with pytest.raises(PreviewRequiredError, match="doesn't know|isn't one"):
        guard.redeem("pv_made_up", fp(), confirm=True)


def test_refusal_message_says_preview_again(guard: PreviewGuard) -> None:
    with pytest.raises(PreviewRequiredError) as info:
        guard.redeem(None, fp(), confirm=True)
    assert "preview_email" in info.value.message
    assert "approve" in info.value.message
    assert isinstance(info.value, ValidationError)  # a plain user error, not a crash


def test_confirm_missing_does_not_burn_preview(guard: PreviewGuard) -> None:
    issued = guard.issue(fp())
    for confirm in (False, None, "true", 1):
        with pytest.raises(PreviewRequiredError, match="confirm"):
            guard.redeem(issued.preview_id, fp(), confirm=confirm)
    guard.redeem(issued.preview_id, fp(), confirm=True)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"body": "Hello!"}, "subject, body"),
        ({"subject": "Hey {{first_name}}"}, "subject, body"),
        ({"email_vars": {"when": "Tuesday"}}, "subject, body"),
        ({"skip_missing": True}, "subject, body"),
        ({"group_version": 2}, "members changed"),
        ({"group_id": "g2"}, "different group"),
        ({"sender_mode": "outlook"}, "sending mode"),
        ({"signature": "Thanks"}, "signature"),
    ],
)
def test_any_change_is_refused(guard: PreviewGuard, change: dict, reason: str) -> None:
    issued = guard.issue(fp())
    with pytest.raises(PreviewRequiredError, match=reason):
        guard.redeem(issued.preview_id, fp(**change), confirm=True)
    # The approved preview itself still works for the exact original.
    guard.redeem(issued.preview_id, fp(), confirm=True)


def test_newline_style_is_not_a_change(guard: PreviewGuard) -> None:
    issued = guard.issue(fp(body="Line one\nLine two"))
    guard.redeem(issued.preview_id, fp(body="Line one\r\nLine two"), confirm=True)


def test_expired(guard: PreviewGuard, clock: Clock) -> None:
    issued = guard.issue(fp())
    clock.now += 15 * 60 - 1
    other = guard.issue(fp())
    guard.redeem(other.preview_id, fp(), confirm=True)  # still fine just under 15 minutes
    clock.now += 2
    with pytest.raises(PreviewRequiredError, match="expired"):
        guard.redeem(issued.preview_id, fp(), confirm=True)


def test_persisted_across_instances_and_pruned(tmp_path: Path, clock: Clock) -> None:
    # Each CLI call is a separate process: a fresh guard must see earlier previews.
    issued = PreviewGuard(tmp_path / "cfg", clock=clock).issue(fp())
    stale = PreviewGuard(tmp_path / "cfg", clock=clock).issue(fp(body="old"))
    file = tmp_path / "cfg" / PREVIEWS_FILE
    assert set(json.loads(file.read_text())["pending"]) == {issued.preview_id, stale.preview_id}

    clock.now += 10 * 60
    PreviewGuard(tmp_path / "cfg", clock=clock).redeem(issued.preview_id, fp(), confirm=True)
    data = json.loads(file.read_text())
    assert issued.preview_id not in data["pending"]
    assert issued.preview_id in data["used"]

    clock.now += 6 * 60  # stale has expired; the next touch prunes it
    PreviewGuard(tmp_path / "cfg", clock=clock).issue(fp())
    assert stale.preview_id not in json.loads(file.read_text())["pending"]


def test_corrupt_file_is_treated_as_empty(tmp_path: Path, clock: Clock) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / PREVIEWS_FILE).write_text("{not json")
    guard = PreviewGuard(tmp_path / "cfg", clock=clock)
    issued = guard.issue(fp())
    guard.redeem(issued.preview_id, fp(), confirm=True)


# -- Through AgentOps with a real Service ------------------------------------------


@pytest.fixture
def ops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AgentOps:
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(var, raising=False)
    return AgentOps(
        lambda: Service(tmp_path / "GM", tmp_path / "cfg", computer_name="TEST-PC", via_agent=True)
    )


def _svc(tmp_path: Path) -> Service:
    return Service(tmp_path / "GM", tmp_path / "cfg", computer_name="TEST-PC")


def test_ops_send_requires_matching_preview(ops: AgentOps, tmp_path: Path) -> None:
    group = ops.create_group("Club", [{"email": "ana@example.org", "firstName": "Ana"}])["group"]
    gid = group["id"]
    with pytest.raises(PreviewRequiredError):
        ops.send_email("", gid, "Hi", "Hello", confirm=True)

    preview = ops.preview_email(gid, "Hi {{first_name}}", "See you {{when}}", {"when": "Monday"})
    assert preview["readyToSend"] is True
    assert preview["practiceMode"] is True and preview["mode"] == "dryrun"
    assert preview["recipients"] == ["ana@example.org"]
    assert preview["sample"]["subject"] == "Hi Ana"
    pid = preview["previewId"]

    with pytest.raises(PreviewRequiredError, match="subject, body"):
        ops.send_email(pid, gid, "Hi {{first_name}}", "See you {{when}}!", {"when": "Monday"}, confirm=True)
    with pytest.raises(PreviewRequiredError, match="confirm"):
        ops.send_email(pid, gid, "Hi {{first_name}}", "See you {{when}}", {"when": "Monday"})

    result = ops.send_email(pid, gid, "Hi {{first_name}}", "See you {{when}}", {"when": "Monday"}, confirm=True)
    assert result["sentCount"] == 1 and result["practiceMode"] is True
    assert "Practice mode" in result["summary"]
    assert ops.list_history()["sends"][0]["sentBy"] == "TEST-PC via agent"

    with pytest.raises(PreviewRequiredError, match="already used"):
        ops.send_email(pid, gid, "Hi {{first_name}}", "See you {{when}}", {"when": "Monday"}, confirm=True)


def test_ops_group_edit_invalidates_preview(ops: AgentOps) -> None:
    gid = ops.create_group("Club", ["ana@example.org"])["group"]["id"]
    pid = ops.preview_email(gid, "Hi", "Hello")["previewId"]
    ops.add_members(gid, ["ben@example.org"])
    with pytest.raises(PreviewRequiredError, match="members changed"):
        ops.send_email(pid, gid, "Hi", "Hello", confirm=True)


def test_ops_mode_switch_invalidates_preview(ops: AgentOps, tmp_path: Path) -> None:
    gid = ops.create_group("Club", ["ana@example.org"])["group"]["id"]
    pid = ops.preview_email(gid, "Hi", "Hello")["previewId"]
    _svc(tmp_path).save_settings({"senderMode": "outlook"})  # the person changes it in the app
    with pytest.raises(PreviewRequiredError, match="sending mode"):
        ops.send_email(pid, gid, "Hi", "Hello", confirm=True)


def test_ops_blocked_preview_has_no_id(ops: AgentOps) -> None:
    gid = ops.create_group("Club", ["ana@example.org", {"email": "ben@example.org", "firstName": "Ben"}])[
        "group"
    ]["id"]
    preview = ops.preview_email(gid, "Hi {{first_name}}", "On {{when}}")
    assert preview["readyToSend"] is False and preview["previewId"] is None
    assert len(preview["blockers"]) == 2  # per-email var unset, and a person missing first_name
    skipping = ops.preview_email(gid, "Hi {{first_name}}", "On {{when}}", {"when": "Monday"}, skip_missing=True)
    assert skipping["readyToSend"] is True
    assert skipping["recipients"] == ["ben@example.org"] and skipping["skipped"] == ["ana@example.org"]
    result = ops.send_email(
        skipping["previewId"], gid, "Hi {{first_name}}", "On {{when}}", {"when": "Monday"}, True, True
    )
    assert result["sentCount"] == 1 and result["skippedCount"] == 1
