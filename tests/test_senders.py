from __future__ import annotations

import sys
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

from groupmailer.core.models import SendError
from groupmailer.core.senders import DryRunSender, GraphSender, OutgoingEmail, OutlookSender, eml_filename
from groupmailer.core.variables import compose


def test_dry_run_writes_parseable_eml_with_html_and_text(tmp_path: Path) -> None:
    rendered = compose("Your shift, Ana", "Hi Ana & co,\n\nSee you at 9.", "Thanks,\nThe team", {})
    email = OutgoingEmail(
        to="ana@example.org", to_name="Ana Diaz", subject=rendered.subject, text=rendered.text, html=rendered.html
    )
    sender = DryRunSender(tmp_path / "outbox", from_name="Spring Club")
    sender.start("20261216-120000-abc123")
    sender.send(email, 1)
    sender.finish()

    folder = tmp_path / "outbox" / "20261216-120000-abc123"
    assert sender.outbox_folder == folder
    files = list(folder.iterdir())
    assert [f.name for f in files] == ["1-ana@example.org.eml"]

    msg = BytesParser(policy=policy.default).parsebytes(files[0].read_bytes())
    assert msg["To"].addresses[0].addr_spec == "ana@example.org"
    assert msg["To"].addresses[0].display_name == "Ana Diaz"
    assert msg["Subject"] == "Your shift, Ana"
    assert msg["From"].addresses[0].display_name == "Spring Club"
    assert msg.get_content_type() == "multipart/alternative"
    plain = msg.get_body(preferencelist=("plain",)).get_content()
    html = msg.get_body(preferencelist=("html",)).get_content()
    assert plain.replace("\r\n", "\n") == "Hi Ana & co,\n\nSee you at 9.\n\nThanks,\nThe team\n"
    assert "<p>Hi Ana &amp; co,</p>" in html
    assert "<p>Thanks,<br>\nThe team</p>" in html


def test_eml_filename_is_windows_safe() -> None:
    assert eml_filename(3, "a|b*c?@example.org") == "3-a_b_c_@example.org.eml"


@pytest.mark.skipif(sys.platform == "win32", reason="checks the non-Windows message")
def test_outlook_sender_gives_plain_error_off_windows() -> None:
    with pytest.raises(SendError, match="Windows PC with the classic Outlook"):
        OutlookSender().start("x")


def test_graph_sender_is_a_stub() -> None:
    with pytest.raises(NotImplementedError):
        GraphSender().start("x")
