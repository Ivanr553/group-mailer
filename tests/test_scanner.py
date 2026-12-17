"""Ported from archive/m365-copilot/office-scripts/test/scan.test.mjs.

The fixtures are built as real .xlsx/.csv files in tmp_path at test time.
Expectations follow the v1 overrides in docs/v1-design.md: foundCount counts
every email-like value (valid + invalid, with duplicates), headed sheets only
use their email column, and the result carries ``scope``.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from groupmailer.core.models import NotFoundError, ValidationError, is_valid_email, to_snake_case
from groupmailer.core.scanner import excel_cell_text, scan_cell, scan_file, split_full_name

Rows = list[list[Any]]

VOLUNTEERS: Rows = [
    ["Spring volunteers 2026", "", "", "", ""],  # title row above the header
    ["First Name", "Last Name", "Contact Email", "Shift", "Team"],
    ["Ana", "Diaz", "Ana@Example.org ", "9 AM", "Setup"],
    ["Ben", "Okafor", "ben@example.org", "", "Kitchen"],
    ["Maria", "Lopez", "maria.lopez@@example.org", "1 PM", "Setup"],
    ["Dan", "Chen", "d.chen(at)example.org", "1 PM", "Kitchen"],
    ["Couple", "Smith", "a@x.org; b@x.org", "9 AM", "Greeters"],
    ["", "", "", "", ""],
    ["Ana", "Diaz", "ana@example.org", "9 AM", "Setup"],  # duplicate in same sheet
]

STAFF: Rows = [
    ["Full name", "Email", "Shift"],
    ["Carla Ruiz", "carla@example.org", "Evening"],
    ["Okafor, Ben", "BEN@example.org", "Morning"],  # duplicate across sheets
    ["Prince", "prince@example.org", ""],
]

RAW_LIST: Rows = [
    ["zoe@example.org", "Zoe"],
    ["yusuf@example.org\nxavier@example.org", ""],
    ["not an email", "carla@example.org"],  # duplicate, other column
]


def write_xlsx(path: Path, sheets: list[tuple[str, Rows, int]]) -> Path:
    """sheets: (name, rows, first Excel row). Empty strings are left blank."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows, first_row in sheets:
        ws = wb.create_sheet(name)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if value == "" or value is None:
                    continue
                cell = ws.cell(row=first_row + r, column=c + 1, value=value)
                if isinstance(value, dt.time):
                    cell.number_format = "h:mm AM/PM"
    wb.save(path)
    return path


@pytest.fixture
def workbook(tmp_path: Path) -> Path:
    return write_xlsx(
        tmp_path / "Spring volunteers.xlsx",
        [("Volunteers", VOLUNTEERS, 1), ("Staff", STAFF, 1), ("Raw list", RAW_LIST, 5), ("Notes", [], 1)],
    )


def test_scan_cell_splits_lowercases_and_trims() -> None:
    assert scan_cell("a@x.org; b@x.org").valid == ["a@x.org", "b@x.org"]
    assert scan_cell(" A@X.org,b@x.org\nc@x.org d@x.org ").valid == ["a@x.org", "b@x.org", "c@x.org", "d@x.org"]
    assert scan_cell("Ana Diaz <Ana@Example.org>").valid == ["ana@example.org"]
    assert scan_cell("mailto:ana@example.org").valid == ["ana@example.org"]


def test_scan_cell_flags_attempted_but_invalid() -> None:
    cell = scan_cell("maria.lopez@@example.org")
    assert (cell.valid, cell.invalid) == ([], ["maria.lopez@@example.org"])
    cell = scan_cell("d.chen(at)example.org")
    assert (cell.valid, cell.invalid) == ([], ["d.chen(at)example.org"])
    assert scan_cell("d.chen (at) example.org").invalid == ["d.chen(at)example.org"]
    assert scan_cell("ana@example").invalid == ["ana@example"]
    cell = scan_cell("just some text")
    assert (cell.valid, cell.invalid) == ([], [])


def test_is_valid_email() -> None:
    assert is_valid_email("ana.diaz+club@example.co.uk")
    assert not is_valid_email("ana..diaz@example.org")
    assert not is_valid_email("ana@-example.org")


def test_helpers_snake_case_and_full_name_split() -> None:
    assert to_snake_case("T-shirt Size") == "t_shirt_size"
    assert to_snake_case("  Shift (AM/PM) ") == "shift_am_pm"
    assert split_full_name("Ana Maria Diaz") == ("Ana", "Maria Diaz")
    assert split_full_name("Okafor, Ben") == ("Ben", "Okafor")
    assert split_full_name("Prince") == ("Prince", "")


def test_full_workbook_scan(workbook: Path) -> None:
    result = scan_file(workbook)

    assert list(result) == [
        "fileName", "sheetsScanned", "emailColumn", "nameColumns", "extraColumns", "scope",
        "foundCount", "duplicateCount", "members", "invalid",
    ]
    assert result["fileName"] == "Spring volunteers.xlsx"
    assert result["sheetsScanned"] == 4
    assert result["emailColumn"] == {"sheet": "Volunteers", "header": "Contact Email"}
    assert result["nameColumns"] == {"firstName": "First Name", "lastName": "Last Name"}
    assert result["extraColumns"] == ["shift", "team"]
    assert result["scope"] == "mixed"  # two headed sheets + one sheet without a header

    emails = [m["email"] for m in result["members"]]
    assert emails == [
        "ana@example.org", "ben@example.org", "a@x.org", "b@x.org",
        "carla@example.org", "prince@example.org",
        "zoe@example.org", "yusuf@example.org", "xavier@example.org",
    ]
    # 12 valid values (3 of them repeats) + 2 invalid = 14 found; 14 - 3 - 2 = 9 members.
    assert result["foundCount"] == 14
    assert result["duplicateCount"] == 3
    assert result["foundCount"] - result["duplicateCount"] - len(result["invalid"]) == len(result["members"])

    for m in result["members"]:
        assert list(m) == ["email", "firstName", "lastName", "fields", "sheet", "row"]

    assert result["members"][0] == {
        "email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz",
        "fields": {"shift": "9 AM", "team": "Setup"}, "sheet": "Volunteers", "row": 3,
    }
    # Empty cells are left out; a later duplicate fills gaps but never overwrites.
    assert result["members"][1]["fields"] == {"team": "Kitchen", "shift": "Morning"}
    assert (result["members"][1]["sheet"], result["members"][1]["row"]) == ("Volunteers", 4)
    # A cell with two addresses: both found, neither gets the row's name.
    assert result["members"][2] == {
        "email": "a@x.org", "firstName": "", "lastName": "", "fields": {}, "sheet": "Volunteers", "row": 7,
    }
    assert result["members"][4] == {
        "email": "carla@example.org", "firstName": "Carla", "lastName": "Ruiz",
        "fields": {"shift": "Evening"}, "sheet": "Staff", "row": 2,
    }
    assert result["members"][5] == {
        "email": "prince@example.org", "firstName": "Prince", "lastName": "", "fields": {}, "sheet": "Staff", "row": 4,
    }
    # Sheet with no header starting at Excel row 5: real row numbers, no names.
    assert result["members"][6] == {
        "email": "zoe@example.org", "firstName": "", "lastName": "", "fields": {}, "sheet": "Raw list", "row": 5,
    }
    assert result["members"][8]["row"] == 6

    assert result["invalid"] == [
        {"value": "maria.lopez@@example.org", "sheet": "Volunteers", "row": 5},
        {"value": "d.chen(at)example.org", "sheet": "Volunteers", "row": 6},
    ]
    assert json.loads(json.dumps(result)) == result


def test_full_name_sheet_alone(tmp_path: Path) -> None:
    result = scan_file(write_xlsx(tmp_path / "staff.xlsx", [("Staff", STAFF, 1)]))
    assert result["emailColumn"] == {"sheet": "Staff", "header": "Email"}
    assert result["nameColumns"] == {"firstName": "Full name", "lastName": "Full name"}
    assert result["extraColumns"] == ["shift"]
    assert result["scope"] == "email-column"


def test_no_header_anywhere(tmp_path: Path) -> None:
    result = scan_file(write_xlsx(tmp_path / "raw.xlsx", [("Raw list", RAW_LIST, 5)]))
    assert result["emailColumn"] == {"sheet": "Raw list", "header": None}
    assert result["nameColumns"] == {"firstName": None, "lastName": None}
    assert result["extraColumns"] == []
    assert result["scope"] == "all-cells"
    assert result["foundCount"] == 4
    assert result["duplicateCount"] == 0
    assert len(result["members"]) == 4


def test_workbook_with_no_emails(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "none.xlsx", [("Notes", [], 1), ("Other", [["Item", "Qty"], ["Chairs", 40]], 1)])
    result = scan_file(path)
    assert result["emailColumn"] is None
    assert result["foundCount"] == 0
    assert result["members"] == []
    assert result["sheetsScanned"] == 2
    assert result["scope"] is None


def test_non_string_values_are_shown_as_text(tmp_path: Path) -> None:
    path = write_xlsx(
        tmp_path / "t.xlsx",
        [("Times", [["Email", "Start", "Count", "Price", "Day"],
                    ["ana@example.org", dt.time(9, 0), 3, 12.5, dt.datetime(2026, 12, 24)]], 1)],
    )
    result = scan_file(path)
    assert result["members"][0]["fields"] == {
        "start": "9:00 AM", "count": "3", "price": "12.5", "day": "12/24/2026",
    }


def test_excel_cell_text_formats() -> None:
    assert excel_cell_text(None) == ""
    assert excel_cell_text(True) == "TRUE"
    assert excel_cell_text(5.0) == "5"
    assert excel_cell_text(0.25, "0%") == "25%"
    assert excel_cell_text(dt.time(13, 5), "h:mm AM/PM") == "1:05 PM"
    assert excel_cell_text(dt.time(13, 5), "h:mm") == "13:05"


def test_design_example_52_found_3_duplicates_2_invalid_47_members(tmp_path: Path) -> None:
    """Headed sheet: only the email column counts, other columns are ignored."""
    rows: Rows = [["First Name", "Last Name", "Contact Email", "Notes"]]
    for i in range(47):
        rows.append([f"P{i}", "Test", f"person{i}@example.org", "backup: other@example.org" if i == 0 else ""])
    for i in range(3):
        rows.append([f"P{i}", "Again", f"Person{i}@example.org", ""])
    rows.append(["Bad", "One", "bad@@example.org", ""])
    rows.append(["Bad", "Two", "bad(at)example.org", "cc: someone@example.org"])
    result = scan_file(write_xlsx(tmp_path / "52.xlsx", [("Sheet1", rows, 1)]))
    assert result["scope"] == "email-column"
    assert result["emailColumn"] == {"sheet": "Sheet1", "header": "Contact Email"}
    assert result["foundCount"] == 52
    assert result["duplicateCount"] == 3
    assert len(result["invalid"]) == 2
    assert len(result["members"]) == 47
    emails = {m["email"] for m in result["members"]}
    assert "other@example.org" not in emails and "someone@example.org" not in emails
    assert result["extraColumns"] == ["notes"]
    assert result["members"][0]["fields"] == {"notes": "backup: other@example.org"}


def test_csv_import(tmp_path: Path) -> None:
    path = tmp_path / "Book club.csv"
    path.write_text(
        "Name,E-mail,Favourite Book\n"
        "Ana Diaz,ana@example.org,Dune\n"
        "\"Okafor, Ben\",BEN@example.org;ben2@example.org,\n"
        "Carla,carla@@example.org,Emma\n",
        encoding="utf-8-sig",
    )
    result = scan_file(path)
    assert result["sheetsScanned"] == 1
    assert result["emailColumn"] == {"sheet": "Book club", "header": "E-mail"}
    assert result["nameColumns"] == {"firstName": "Name", "lastName": "Name"}
    assert result["extraColumns"] == ["favourite_book"]
    assert result["scope"] == "email-column"
    assert result["members"] == [
        {"email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz",
         "fields": {"favourite_book": "Dune"}, "sheet": "Book club", "row": 2},
        {"email": "ben@example.org", "firstName": "", "lastName": "", "fields": {}, "sheet": "Book club", "row": 3},
        {"email": "ben2@example.org", "firstName": "", "lastName": "", "fields": {}, "sheet": "Book club", "row": 3},
    ]
    assert result["invalid"] == [{"value": "carla@@example.org", "sheet": "Book club", "row": 4}]
    assert result["foundCount"] == 4


def test_semicolon_csv(tmp_path: Path) -> None:
    path = tmp_path / "list.csv"
    path.write_text("Email;First Name\nana@example.org;Ana\nben@example.org;Ben\n", encoding="utf-8")
    result = scan_file(path)
    assert [m["firstName"] for m in result["members"]] == ["Ana", "Ben"]


def test_unsupported_and_missing_files(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match=r"\.xls"):
        scan_file(tmp_path / "old.xls")
    with pytest.raises(ValidationError):
        scan_file(tmp_path / "notes.txt")
    with pytest.raises(NotFoundError):
        scan_file(tmp_path / "missing.xlsx")
    fake = tmp_path / "fake.xlsx"
    fake.write_text("not a zip", encoding="utf-8")
    with pytest.raises(ValidationError, match="couldn't be opened"):
        scan_file(fake)
