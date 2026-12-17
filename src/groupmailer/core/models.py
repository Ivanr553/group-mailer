"""Shared types, errors and small helpers for Group Mailer's core.

The JSON shapes here follow docs/v1-design.md ("Data folder" and
"Spreadsheet scan"). Records travel as plain dicts so they can go straight to
JSON and to the UI; the TypedDicts document their shape.
"""

from __future__ import annotations

import re
import secrets
import string
import unicodedata
from datetime import datetime, timezone
from typing import Literal, NotRequired, TypedDict

# ---------------------------------------------------------------------------
# Errors (the UI shows ``str(error)`` to the user, so keep messages plain)
# ---------------------------------------------------------------------------


class GroupMailerError(Exception):
    """Base class for every error meant to be shown to the user."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConflictError(GroupMailerError):
    """Someone else saved the same item since it was loaded."""


class NotFoundError(GroupMailerError):
    """The requested group, template or file doesn't exist."""


class ValidationError(GroupMailerError):
    """The user's input can't be used as given."""


class SendError(GroupMailerError):
    """Sending couldn't start or a message couldn't be sent."""


# ---------------------------------------------------------------------------
# Record shapes
# ---------------------------------------------------------------------------

SenderMode = Literal["dryrun", "outlook", "graph"]
SENDER_MODES: tuple[str, ...] = ("dryrun", "outlook", "graph")


class Member(TypedDict):
    email: str
    firstName: str
    lastName: str
    fields: dict[str, str]


class Group(TypedDict):
    id: str
    name: str
    createdAt: str
    updatedAt: str
    updatedBy: str
    version: int
    members: list[Member]


class Template(TypedDict):
    id: str
    name: str
    subject: str
    body: str
    createdAt: str
    updatedAt: str
    updatedBy: str
    version: int


class FailedRecipient(TypedDict):
    email: str
    error: str


class SendRecord(TypedDict):
    id: str
    groupId: str
    groupName: str
    templateName: str | None
    subject: str
    body: str
    emailVars: dict[str, str]
    mode: str
    sentAt: str
    sentBy: str
    recipientCount: int
    sentCount: int
    failedCount: int
    failed: list[FailedRecipient]
    skippedCount: NotRequired[int]
    skipped: NotRequired[list[str]]
    outboxFolder: NotRequired[str]


class ScanMember(TypedDict):
    email: str
    firstName: str
    lastName: str
    fields: dict[str, str]
    sheet: str
    row: int


class ScanInvalid(TypedDict):
    value: str
    sheet: str
    row: int


class ScanEmailColumn(TypedDict):
    sheet: str
    header: str | None


class ScanNameColumns(TypedDict):
    firstName: str | None
    lastName: str | None


ScanScope = Literal["email-column", "all-cells", "mixed"]


class ScanResult(TypedDict):
    fileName: str
    sheetsScanned: int
    emailColumn: ScanEmailColumn | None
    nameColumns: ScanNameColumns
    extraColumns: list[str]
    scope: ScanScope | None
    foundCount: int
    duplicateCount: int
    members: list[ScanMember]
    invalid: list[ScanInvalid]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

EMAIL_PATTERN = re.compile(
    r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}"
)


def normalize_email(value: str) -> str:
    """Trim and lowercase an address (no validation)."""
    return value.strip().lower()


def is_valid_email(candidate: str) -> bool:
    """True for a lowercase, trimmed, valid-looking address."""
    return len(candidate) <= 254 and EMAIL_PATTERN.fullmatch(candidate) is not None


def to_snake_case(text: str) -> str:
    """'T-shirt Size' -> 't_shirt_size'."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def utc_now() -> str:
    """Current time as ISO 8601 UTC with a trailing Z (second precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


_ID_ALPHABET = string.ascii_lowercase + string.digits


def random_suffix(length: int = 6) -> str:
    return "".join(secrets.choice(_ID_ALPHABET) for _ in range(length))


def slugify(name: str, fallback: str = "item", max_length: int = 40) -> str:
    """'Spring Volunteers!' -> 'spring-volunteers' (ASCII, dashes)."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    slug = slug[:max_length].strip("-")
    return slug or fallback


def make_id(name: str, fallback: str = "item") -> str:
    """Slug of the name + '-' + 6 random lowercase alphanumerics."""
    return f"{slugify(name, fallback)}-{random_suffix()}"
