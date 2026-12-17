"""Template variables: parsing, resolving and rendering.

Rules (docs/v1-design.md, "Variables"):
- Syntax ``{{name}}``, lowercase snake_case, spaces inside the braces are fine.
- Per-person built-ins: first_name, last_name, email. Per-person extras: the
  keys of a member's ``fields``. Anything else is per-email (``emailVars``).
- Resolution order: built-in, then extra, then per-email. Empty = missing.
- Nothing is ever rendered with a raw ``{{...}}`` left in it.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

BUILTINS: tuple[str, ...] = ("first_name", "last_name", "email")
_BUILTIN_KEYS: dict[str, str] = {"first_name": "firstName", "last_name": "lastName", "email": "email"}

VARIABLE_RE = re.compile(r"\{\{\s*([a-z][a-z0-9_]*)\s*\}\}")
_PLACEHOLDER_RE = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)


def parse_variables(*texts: str | None) -> list[str]:
    """Variable names used in the texts, unique, in order of first use."""
    seen: dict[str, None] = {}
    for text in texts:
        for match in VARIABLE_RE.finditer(text or ""):
            seen.setdefault(match.group(1), None)
    return list(seen)


def invalid_placeholders(*texts: str | None) -> list[str]:
    """Placeholders like ``{{First Name}}`` that aren't valid variable names."""
    found: dict[str, None] = {}
    for text in texts:
        for match in _PLACEHOLDER_RE.finditer(text or ""):
            if not VARIABLE_RE.fullmatch(match.group(0)):
                found.setdefault(match.group(0), None)
    return list(found)


def invalid_placeholder_message(bad: list[str]) -> str:
    listed = ", ".join(bad[:5])
    return (
        f"{listed} can't be filled in. Variable names use lowercase letters, numbers and "
        "underscores, like {{first_name}}. Please fix the spelling or remove the braces."
    )


def _clean(value: Any) -> str:
    return "" if value is None else str(value)


def person_value(member: Mapping[str, Any], name: str) -> str:
    """A member's own value: built-in first, then their extra fields."""
    if name in _BUILTIN_KEYS:
        value = _clean(member.get(_BUILTIN_KEYS[name]))
        if value.strip():
            return value
    fields = member.get("fields") or {}
    value = _clean(fields.get(name))
    return value if value.strip() else ""


def resolve(name: str, member: Mapping[str, Any], email_vars: Mapping[str, Any]) -> str:
    """Value for one variable for one member; '' when missing."""
    value = person_value(member, name)
    if value:
        return value
    value = _clean(email_vars.get(name))
    return value if value.strip() else ""


def person_variable_names(members: Iterable[Mapping[str, Any]]) -> set[str]:
    """Names that are per-person for this group: built-ins + all field keys."""
    names = set(BUILTINS)
    for member in members:
        names.update((member.get("fields") or {}).keys())
    return names


def split_variables(
    variables: Iterable[str], members: Iterable[Mapping[str, Any]]
) -> tuple[list[str], list[str]]:
    """(per-person, per-email) variables, each in the original order."""
    person_names = person_variable_names(members)
    person: list[str] = []
    per_email: list[str] = []
    for name in variables:
        (person if name in person_names else per_email).append(name)
    return person, per_email


class MissingValueError(ValueError):
    """Internal guard: rendering was asked to leave a placeholder unfilled."""


def render_text(template: str, values: Mapping[str, str], keep_missing: bool = False) -> str:
    """Fill ``{{name}}`` placeholders in one pass (values are never re-scanned).

    With ``keep_missing`` an unfilled placeholder is shown as ``{{name}}``
    (only for previews); otherwise a missing value raises MissingValueError.
    """

    def substitute(match: re.Match[str]) -> str:
        name = match.group(1)
        value = values.get(name, "")
        if value.strip():
            return value
        if keep_missing:
            return "{{" + name + "}}"
        raise MissingValueError(name)

    return VARIABLE_RE.sub(substitute, template or "")


def normalize_newlines(text: str) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def text_to_html(text: str) -> str:
    """Plain text to HTML: blank lines make paragraphs, single newlines <br>."""
    text = normalize_newlines(text).strip("\n")
    if not text.strip():
        return ""
    paragraphs = re.split(r"\n[ \t]*\n+", text)
    parts = []
    for para in paragraphs:
        if not para.strip():
            continue
        lines = [html.escape(line) for line in para.split("\n")]
        parts.append("<p>" + "<br>\n".join(lines) + "</p>")
    return "\n".join(parts)


HTML_WRAPPER = (
    "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"></head>\n"
    "<body style=\"font-family: 'Segoe UI', Calibri, Arial, sans-serif; font-size: 11pt;\">\n"
    "{content}\n</body></html>\n"
)


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    text: str
    html: str


def compose(
    subject: str,
    body: str,
    signature: str,
    values: Mapping[str, str],
    keep_missing: bool = False,
) -> RenderedEmail:
    """Render subject, plain-text body and HTML body, with the signature."""
    rendered_subject = " ".join(render_text(subject, values, keep_missing).split())
    text = normalize_newlines(render_text(body, values, keep_missing)).strip("\n")
    sig = normalize_newlines(render_text(signature, values, keep_missing)).strip("\n")
    if sig.strip():
        text = f"{text}\n\n{sig}" if text.strip() else sig
    return RenderedEmail(
        subject=rendered_subject,
        text=text + "\n" if text else "",
        html=HTML_WRAPPER.format(content=text_to_html(text)),
    )
