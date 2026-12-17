from __future__ import annotations

import pytest

from groupmailer.core import variables as v

ANA = {"email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz", "fields": {"shift": "9 AM"}}
BEN = {"email": "ben@example.org", "firstName": "", "lastName": "Okafor", "fields": {"shift": ""}}


def test_parse_tolerates_spaces_and_dedupes_in_order() -> None:
    text = "Hi {{ first_name }}, your shift is {{shift}}. {{first_name}} {{  event_date  }}"
    assert v.parse_variables(text) == ["first_name", "shift", "event_date"]
    assert v.parse_variables("Subject {{a}}", "Body {{b}} {{a}}") == ["a", "b"]
    assert v.parse_variables(None, "") == []


def test_invalid_placeholders_are_detected() -> None:
    text = "Hi {{First Name}} and {{first_name}} and {{}} and {{2x}}"
    assert v.invalid_placeholders(text) == ["{{First Name}}", "{{}}", "{{2x}}"]
    assert v.invalid_placeholders("{{ ok_name }}") == []


def test_resolution_order_builtin_then_extra_then_email() -> None:
    member = {
        "email": "ana@example.org",
        "firstName": "Ana",
        "lastName": "",
        "fields": {"first_name": "Annie", "last_name": "Diaz", "shift": "9 AM"},
    }
    email_vars = {"first_name": "Friend", "shift": "noon", "event_date": "May 3", "last_name": "X"}
    assert v.resolve("first_name", member, email_vars) == "Ana"  # built-in wins
    assert v.resolve("last_name", member, email_vars) == "Diaz"  # empty built-in falls to extra
    assert v.resolve("shift", member, email_vars) == "9 AM"  # extra beats per-email
    assert v.resolve("event_date", member, email_vars) == "May 3"  # per-email
    assert v.resolve("email", member, {}) == "ana@example.org"


def test_empty_counts_as_missing() -> None:
    assert v.resolve("first_name", BEN, {}) == ""
    assert v.resolve("shift", BEN, {}) == ""
    assert v.resolve("shift", BEN, {"shift": "   "}) == ""
    assert v.resolve("shift", BEN, {"shift": "any time"}) == "any time"
    assert v.resolve("unknown", BEN, {}) == ""


def test_split_variables_person_vs_email() -> None:
    names = ["first_name", "shift", "event_date", "email"]
    person, per_email = v.split_variables(names, [ANA, BEN])
    assert person == ["first_name", "shift", "email"]
    assert per_email == ["event_date"]


def test_render_never_leaves_raw_placeholders() -> None:
    assert v.render_text("Hi {{ first_name }}!", {"first_name": "Ana"}) == "Hi Ana!"
    with pytest.raises(v.MissingValueError):
        v.render_text("Hi {{first_name}}!", {"first_name": ""})
    assert v.render_text("Hi {{ first_name }}!", {}, keep_missing=True) == "Hi {{first_name}}!"


def test_values_are_not_rescanned() -> None:
    assert v.render_text("{{a}}", {"a": "{{b}}", "b": "oops"}) == "{{b}}"


def test_html_paragraphs_breaks_and_escaping() -> None:
    html = v.text_to_html("Hi <Ana> & co,\nline two\n\n\nNew \"para\"")
    assert html == '<p>Hi &lt;Ana&gt; &amp; co,<br>\nline two</p>\n<p>New &quot;para&quot;</p>'
    assert v.text_to_html("") == ""


def test_compose_appends_signature_and_escapes_values() -> None:
    values = {"first_name": "<b>Ana</b>", "shift": "9 AM"}
    out = v.compose(
        "Shift for {{first_name}}\n", "Hi {{first_name}},\r\nYour shift: {{shift}}", "Thanks,\nThe team", values
    )
    assert out.subject == "Shift for <b>Ana</b>"
    assert out.text == "Hi <b>Ana</b>,\nYour shift: 9 AM\n\nThanks,\nThe team\n"
    assert "<p>Hi &lt;b&gt;Ana&lt;/b&gt;,<br>\nYour shift: 9 AM</p>" in out.html
    assert "<p>Thanks,<br>\nThe team</p>" in out.html
    assert "<b>Ana</b>" not in out.html
    assert "{{" not in out.text and "{{" not in out.html
