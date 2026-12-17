"""Find email addresses in a spreadsheet (.xlsx, .xlsm or .csv).

A Python port of archive/m365-copilot/office-scripts/ScanForEmails.ts, with
the v1 overrides from docs/v1-design.md ("Spreadsheet scan"):
- In a sheet with a detected header row only the email column counts (the
  column with the most valid addresses). In a sheet without a header every
  cell counts. ``scope`` says which: "email-column", "all-cells" or "mixed"
  (null when nothing was found).
- ``foundCount`` = every email-like value found, valid and invalid, including
  duplicates. ``members`` = unique valid addresses.
- Empty field values are left out of ``fields``.

``scan_sheets`` works on plain text grids; ``scan_file`` reads the file.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import (
    NotFoundError,
    ScanEmailColumn,
    ScanInvalid,
    ScanMember,
    ScanNameColumns,
    ScanResult,
    ValidationError,
    is_valid_email,
    to_snake_case,
)

FIRST_NAME_HEADERS = ("first name", "firstname", "first", "given name", "givenname", "given", "forename")
LAST_NAME_HEADERS = ("last name", "lastname", "last", "surname", "family name", "familyname")
FULL_NAME_HEADERS = ("full name", "fullname", "name", "display name", "contact name")

SUPPORTED_SUFFIXES = (".xlsx", ".xlsm", ".csv")


@dataclass
class SheetInput:
    """One sheet as text. ``start_row`` = 0-based Excel row of ``rows[0]``."""

    name: str
    rows: list[list[str]]
    start_row: int = 0


@dataclass
class CellScan:
    valid: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)


@dataclass
class SheetLayout:
    header_row: int = -1  # index into rows, -1 when no header
    email_col: int = -1  # -1 when the sheet has no email column
    email_count: int = 0  # cells with a valid address in email_col
    email_header: str | None = None
    first_col: int = -1
    last_col: int = -1
    full_col: int = -1
    first_header: str | None = None
    last_header: str | None = None
    full_header: str | None = None
    extras: list[tuple[int, str]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Cell-level helpers (same rules as the Office Script)
# ---------------------------------------------------------------------------


def is_attempted_email(token: str) -> bool:
    """Looks like someone tried to write an email address."""
    return "@" in token or "(at)" in token.lower()


def clean_token(token: str) -> str:
    """Strip wrappers such as <...>, quotes, 'mailto:' and trailing punctuation."""
    t = token.strip()
    if t.lower().startswith("mailto:"):
        t = t[7:]
    t = re.sub(r"^[<\[(\"']+", "", t)
    t = re.sub(r"[>\]\"'.:]+$", "", t)
    # Drop a closing ")" only when it has no matching "(" (keeps "(at)").
    while t.endswith(")") and "(" not in t:
        t = t[:-1]
    return t.strip()


def scan_cell(text: str) -> CellScan:
    """Split a cell on , ; whitespace and newlines and classify each piece."""
    result = CellScan()
    if text == "":
        return result
    # Join "name (at) domain" so it is reported as one invalid value.
    joined = re.sub(r"\s*\(\s*at\s*\)\s*", "(at)", text, flags=re.IGNORECASE)
    joined = re.sub(r"\s*@\s*", "@", joined)
    for part in re.split(r"[,;\s]+", joined):
        token = clean_token(part)
        if token == "":
            continue
        lower = token.lower()
        if is_valid_email(lower):
            result.valid.append(lower)
        elif is_attempted_email(token):
            result.invalid.append(token)
    return result


def normalize_header(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def column_letter(col: int) -> str:
    n = col + 1
    s = ""
    while n > 0:
        m = (n - 1) % 26
        s = chr(65 + m) + s
        n = (n - 1) // 26
    return s


def is_numeric_text(text: str) -> bool:
    return re.fullmatch(r"[-+$€£]?[0-9][0-9.,:/%\s-]*", text) is not None


def header_keyword_score(text: str) -> int:
    h = normalize_header(text)
    if h == "":
        return 0
    if re.search(r"\be ?mail\b|\bemail address\b", h):
        return 2
    if h in FIRST_NAME_HEADERS or h in LAST_NAME_HEADERS or h in FULL_NAME_HEADERS:
        return 1
    return 0


def split_full_name(full: str) -> tuple[str, str]:
    """'Diaz, Ana' -> (Ana, Diaz); 'Ana Maria Diaz' -> (Ana, Maria Diaz)."""
    text = " ".join(full.split())
    if text == "":
        return "", ""
    comma = text.find(",")
    if comma > 0:
        return text[comma + 1 :].strip(), text[:comma].strip()
    first, _, rest = text.partition(" ")
    return first, rest


# ---------------------------------------------------------------------------
# Sheet analysis
# ---------------------------------------------------------------------------


def _cell(sheet: SheetInput, r: int, c: int) -> str:
    row = sheet.rows[r]
    return row[c].strip() if c < len(row) else ""


def _width(sheet: SheetInput) -> int:
    return max((len(row) for row in sheet.rows), default=0)


def detect_header_row(sheet: SheetInput, width: int) -> int:
    """Index of the header row, or -1.

    A header is a row above the first row holding any email (valid or
    attempted) whose non-empty cells are mostly non-email text. When several
    rows qualify (e.g. a title row above the real header), prefer header
    keywords (email, name...), then the most text cells, then the earliest.
    """
    best = -1
    best_score = -1
    for r in range(len(sheet.rows)):
        non_empty = text_cells = emailish = keywords = 0
        for c in range(width):
            t = _cell(sheet, r, c)
            if t == "":
                continue
            non_empty += 1
            cell = scan_cell(t)
            if cell.valid or cell.invalid:
                emailish += 1
            elif not is_numeric_text(t):
                text_cells += 1
                keywords += header_keyword_score(t)
        if emailish > 0:
            break  # data starts here; headers only live above it
        if non_empty == 0 or text_cells * 2 <= non_empty:
            continue
        score = keywords * 1000 + text_cells
        if score > best_score:
            best, best_score = r, score
    return best


def analyze_sheet(sheet: SheetInput) -> SheetLayout:
    width = _width(sheet)
    layout = SheetLayout(header_row=detect_header_row(sheet, width))

    # Email column: the column with the most cells holding a valid address.
    # In a headed sheet with no valid address at all, fall back to the column
    # with the most attempted addresses so its typos are still reported.
    valid_counts = [0] * width
    attempted_counts = [0] * width
    for r in range(layout.header_row + 1, len(sheet.rows)):
        for c in range(width):
            cell = scan_cell(_cell(sheet, r, c))
            if cell.valid:
                valid_counts[c] += 1
            if cell.valid or cell.invalid:
                attempted_counts[c] += 1
    for c in range(width):
        if valid_counts[c] > layout.email_count:
            layout.email_count = valid_counts[c]
            layout.email_col = c
    if layout.header_row < 0:
        return layout
    if layout.email_col < 0:
        top = max(attempted_counts, default=0)
        if top > 0:
            layout.email_col = attempted_counts.index(top)

    if layout.email_col >= 0:
        h = _cell(sheet, layout.header_row, layout.email_col)
        layout.email_header = h or None

    # Name columns by header text.
    for c in range(width):
        if c == layout.email_col:
            continue
        raw = _cell(sheet, layout.header_row, c)
        h = normalize_header(raw)
        if layout.first_col < 0 and h in FIRST_NAME_HEADERS:
            layout.first_col, layout.first_header = c, raw
        elif layout.last_col < 0 and h in LAST_NAME_HEADERS:
            layout.last_col, layout.last_header = c, raw
        elif layout.full_col < 0 and h in FULL_NAME_HEADERS:
            layout.full_col, layout.full_header = c, raw

    # Extra columns: every other non-empty header on the header row.
    used_keys: set[str] = set()
    taken = {layout.email_col, layout.first_col, layout.last_col, layout.full_col}
    for c in range(width):
        if c in taken:
            continue
        raw = _cell(sheet, layout.header_row, c)
        if raw == "":
            continue
        key = to_snake_case(raw) or f"column_{column_letter(c).lower()}"
        if key[0].isdigit():
            key = "col_" + key
        unique, n = key, 2
        while unique in used_keys:
            unique, n = f"{key}_{n}", n + 1
        used_keys.add(unique)
        layout.extras.append((c, unique))
    return layout


# ---------------------------------------------------------------------------
# Whole-workbook scan
# ---------------------------------------------------------------------------


def scan_sheets(sheets: list[SheetInput], file_name: str) -> ScanResult:
    members: list[ScanMember] = []
    invalid: list[ScanInvalid] = []
    index_by_email: dict[str, int] = {}
    extra_columns: list[str] = []
    found_count = 0
    duplicate_count = 0
    primary: SheetLayout | None = None
    primary_sheet = ""
    headed_sheets = 0  # sheets that contributed values through their email column
    unheaded_sheets = 0  # sheets that contributed values from any cell

    for sheet in sheets:
        if not sheet.rows:
            continue
        layout = analyze_sheet(sheet)
        headed = layout.header_row >= 0
        if layout.email_count > 0 and (primary is None or layout.email_count > primary.email_count):
            primary, primary_sheet = layout, sheet.name
        if layout.email_count > 0:
            for _, key in layout.extras:
                if key not in extra_columns:
                    extra_columns.append(key)

        if headed:
            columns = [layout.email_col] if layout.email_col >= 0 else []
        else:
            columns = list(range(_width(sheet)))

        sheet_found = 0
        for r in range(len(sheet.rows)):
            if r == layout.header_row:
                continue
            excel_row = sheet.start_row + r + 1
            for c in columns:
                cell = scan_cell(_cell(sheet, r, c))
                sheet_found += len(cell.valid) + len(cell.invalid)
                for value in cell.invalid:
                    invalid.append({"value": value, "sheet": sheet.name, "row": excel_row})
                # Names and fields belong to a row's address only when it is
                # alone in its cell of the email column.
                with_details = headed and c == layout.email_col and len(cell.valid) == 1
                for email in cell.valid:
                    member: ScanMember = {
                        "email": email,
                        "firstName": "",
                        "lastName": "",
                        "fields": {},
                        "sheet": sheet.name,
                        "row": excel_row,
                    }
                    if with_details:
                        _fill_details(member, sheet, r, layout)
                    existing = index_by_email.get(email)
                    if existing is None:
                        index_by_email[email] = len(members)
                        members.append(member)
                        continue
                    duplicate_count += 1
                    # Keep the first occurrence; fill gaps from later ones.
                    first = members[existing]
                    if first["firstName"] == "" and first["lastName"] == "":
                        first["firstName"] = member["firstName"]
                        first["lastName"] = member["lastName"]
                    for key, value in member["fields"].items():
                        first["fields"].setdefault(key, value)
        found_count += sheet_found
        if sheet_found:
            if headed:
                headed_sheets += 1
            else:
                unheaded_sheets += 1

    name_columns: ScanNameColumns = {"firstName": None, "lastName": None}
    email_column: ScanEmailColumn | None = None
    if primary is not None:
        email_column = {"sheet": primary_sheet, "header": primary.email_header}
        if primary.first_col >= 0 or primary.last_col >= 0:
            name_columns = {"firstName": primary.first_header, "lastName": primary.last_header}
        elif primary.full_col >= 0:
            name_columns = {"firstName": primary.full_header, "lastName": primary.full_header}

    scope: Any = None
    if headed_sheets and unheaded_sheets:
        scope = "mixed"
    elif headed_sheets:
        scope = "email-column"
    elif unheaded_sheets:
        scope = "all-cells"

    return {
        "fileName": file_name,
        "sheetsScanned": len(sheets),
        "emailColumn": email_column,
        "nameColumns": name_columns,
        "extraColumns": extra_columns,
        "scope": scope,
        "foundCount": found_count,
        "duplicateCount": duplicate_count,
        "members": members,
        "invalid": invalid,
    }


def _fill_details(member: ScanMember, sheet: SheetInput, r: int, layout: SheetLayout) -> None:
    if layout.first_col >= 0 or layout.last_col >= 0:
        member["firstName"] = _cell(sheet, r, layout.first_col) if layout.first_col >= 0 else ""
        member["lastName"] = _cell(sheet, r, layout.last_col) if layout.last_col >= 0 else ""
    elif layout.full_col >= 0:
        member["firstName"], member["lastName"] = split_full_name(_cell(sheet, r, layout.full_col))
    for col, key in layout.extras:
        value = _cell(sheet, r, col)
        if value != "":
            member["fields"][key] = value


# ---------------------------------------------------------------------------
# Reading files
# ---------------------------------------------------------------------------


def _format_time(value: dt.time, number_format: str) -> str:
    fmt = number_format.upper()
    with_seconds = "SS" in fmt
    if "AM/PM" in fmt or "A/P" in fmt:
        hour = value.hour % 12 or 12
        suffix = "AM" if value.hour < 12 else "PM"
        seconds = f":{value.second:02d}" if with_seconds else ""
        return f"{hour}:{value.minute:02d}{seconds} {suffix}"
    seconds = f":{value.second:02d}" if with_seconds else ""
    return f"{value.hour}:{value.minute:02d}{seconds}"


def _format_date(value: dt.date) -> str:
    return f"{value.month}/{value.day}/{value.year}"


def excel_cell_text(value: Any, number_format: str = "General") -> str:
    """Approximate the text Excel would show for a cell value.

    openpyxl has no "displayed text", so dates, times and numbers are
    formatted here: 9:00 AM, 12/24/2026, 3, 12.5, 50%.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, dt.datetime):
        if value.time() == dt.time(0, 0):  # a plain date (midnight)
            return _format_date(value.date())
        return f"{_format_date(value.date())} {_format_time(value.time(), number_format or 'h:mm AM/PM')}"
    if isinstance(value, dt.date):
        return _format_date(value)
    if isinstance(value, dt.time):
        return _format_time(value, number_format)
    if isinstance(value, dt.timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600}:{(total % 3600) // 60:02d}"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if "%" in number_format:
            return f"{value * 100:.15g}%"
        if value.is_integer():
            return str(int(value))
        return f"{value:.15g}"
    return str(value).strip()


def read_xlsx(path: Path) -> list[SheetInput]:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    from zipfile import BadZipFile

    try:
        workbook = load_workbook(path, data_only=True, read_only=False)
    except (InvalidFileException, BadZipFile, KeyError, OSError, ValueError) as exc:
        raise ValidationError(
            f"“{path.name}” couldn't be opened as an Excel file. It may be damaged, "
            "password-protected, or not really an Excel file. Open it in Excel, "
            "save it as .xlsx and try again."
        ) from exc
    try:
        sheets: list[SheetInput] = []
        for ws in workbook.worksheets:
            rows: list[list[str]] = []
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
                rows.append([excel_cell_text(c.value, c.number_format or "General") for c in row])
            _trim_trailing(rows)
            sheets.append(SheetInput(name=ws.title, rows=rows, start_row=0))
        return sheets
    finally:
        workbook.close()


def _trim_trailing(rows: list[list[str]]) -> None:
    """Drop empty rows at the end and empty cells at the end of each row."""
    for row in rows:
        while row and row[-1] == "":
            row.pop()
    while rows and not rows[-1]:
        rows.pop()


def read_csv(path: Path) -> list[SheetInput]:
    raw = path.read_bytes()
    text: str | None = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    assert text is not None  # latin-1 always decodes
    sample = text[:8192]
    try:
        dialect: Any = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [[cell.strip() for cell in row] for row in csv.reader(text.splitlines(), dialect)]
    _trim_trailing(rows)
    return [SheetInput(name=path.stem, rows=rows, start_row=0)]


def scan_file(path: str | Path) -> ScanResult:
    """Scan a spreadsheet file and return the scan result."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".xls":
        raise ValidationError(
            "Older Excel files (.xls) aren't supported. Open the file in Excel, choose "
            "File > Save As, pick “Excel Workbook (*.xlsx)”, and import that copy."
        )
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValidationError(
            "Group Mailer can read Excel files (.xlsx, .xlsm) and CSV files (.csv). "
            "Please pick one of those."
        )
    if not p.is_file():
        raise NotFoundError(f"The file “{p.name}” couldn't be found. It may have been moved or renamed.")
    try:
        sheets = read_csv(p) if suffix == ".csv" else read_xlsx(p)
    except PermissionError as exc:
        raise ValidationError(
            f"“{p.name}” can't be read right now. If it's open in Excel, close it and try again."
        ) from exc
    return scan_sheets(sheets, p.name)
