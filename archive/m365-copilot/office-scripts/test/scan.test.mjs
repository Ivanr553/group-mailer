// Run: node office-scripts/test/scan.test.mjs   (or: node --test office-scripts/test/)
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadPure } from "./load-pure.mjs";

const { scanSheets, scanCell, isValidEmail, toSnakeCase, splitFullName } = loadPure();

// Helper: a sheet whose used range starts at Excel row startRow+1.
function sheet(name, values, startRow = 0, texts = []) {
  return { name, values, texts, startRow };
}

// Workbook fixture: four sheets, as getValues() would return them.
const volunteers = sheet("Volunteers", [
  ["Spring volunteers 2026", "", "", "", ""], // title row above the header
  ["First Name", "Last Name", "Contact Email", "Shift", "Team"],
  ["Ana", "Diaz", "Ana@Example.org ", "9 AM", "Setup"],
  ["Ben", "Okafor", "ben@example.org", "", "Kitchen"],
  ["Maria", "Lopez", "maria.lopez@@example.org", "1 PM", "Setup"],
  ["Dan", "Chen", "d.chen(at)example.org", "1 PM", "Kitchen"],
  ["Couple", "Smith", "a@x.org; b@x.org", "9 AM", "Greeters"],
  ["", "", "", "", ""],
  ["Ana", "Diaz", "ana@example.org", "9 AM", "Setup"], // duplicate in same sheet
]);

const staff = sheet("Staff", [
  ["Full name", "Email", "Shift"],
  ["Carla Ruiz", "carla@example.org", "Evening"],
  ["Okafor, Ben", "BEN@example.org", "Morning"], // duplicate across sheets
  ["Prince", "prince@example.org", ""],
]);

const noHeader = sheet(
  "Raw list",
  [
    ["zoe@example.org", "Zoe"],
    ["yusuf@example.org\nxavier@example.org", ""],
    ["not an email", "carla@example.org"], // duplicate, other column
  ],
  4, // used range starts at Excel row 5
);

const empty = sheet("Notes", []);

const workbook = [volunteers, staff, noHeader, empty];

test("scanCell splits on , ; whitespace and newlines, lowercases and trims", () => {
  assert.deepEqual(scanCell("a@x.org; b@x.org").valid, ["a@x.org", "b@x.org"]);
  assert.deepEqual(scanCell(" A@X.org,b@x.org\nc@x.org d@x.org ").valid, ["a@x.org", "b@x.org", "c@x.org", "d@x.org"]);
  assert.deepEqual(scanCell("Ana Diaz <Ana@Example.org>").valid, ["ana@example.org"]);
  assert.deepEqual(scanCell("mailto:ana@example.org").valid, ["ana@example.org"]);
});

test("scanCell flags attempted-but-invalid addresses", () => {
  assert.deepEqual(scanCell("maria.lopez@@example.org"), { valid: [], invalid: ["maria.lopez@@example.org"] });
  assert.deepEqual(scanCell("d.chen(at)example.org"), { valid: [], invalid: ["d.chen(at)example.org"] });
  assert.deepEqual(scanCell("d.chen (at) example.org").invalid, ["d.chen(at)example.org"]);
  assert.deepEqual(scanCell("ana@example"), { valid: [], invalid: ["ana@example"] });
  assert.deepEqual(scanCell("just some text"), { valid: [], invalid: [] });
});

test("isValidEmail", () => {
  assert.equal(isValidEmail("ana.diaz+club@example.co.uk"), true);
  assert.equal(isValidEmail("ana..diaz@example.org"), false);
  assert.equal(isValidEmail("ana@-example.org"), false);
});

test("helpers: snake_case and full-name split", () => {
  assert.equal(toSnakeCase("T-shirt Size"), "t_shirt_size");
  assert.equal(toSnakeCase("  Shift (AM/PM) "), "shift_am_pm");
  assert.deepEqual(splitFullName("Ana Maria Diaz"), ["Ana", "Maria Diaz"]);
  assert.deepEqual(splitFullName("Okafor, Ben"), ["Ben", "Okafor"]);
  assert.deepEqual(splitFullName("Prince"), ["Prince", ""]);
});

test("full workbook scan matches the contract shape", () => {
  const result = scanSheets(workbook, "Spring volunteers.xlsx");

  assert.deepEqual(Object.keys(result), [
    "fileName", "sheetsScanned", "emailColumn", "nameColumns", "extraColumns",
    "foundCount", "duplicateCount", "members", "invalid",
  ]);
  assert.equal(result.fileName, "Spring volunteers.xlsx");
  assert.equal(result.sheetsScanned, 4);
  assert.deepEqual(result.emailColumn, { sheet: "Volunteers", header: "Contact Email" });
  assert.deepEqual(result.nameColumns, { firstName: "First Name", lastName: "Last Name" });
  assert.deepEqual(result.extraColumns, ["shift", "team"]);

  const emails = result.members.map((m) => m.email);
  assert.deepEqual(emails, [
    "ana@example.org", "ben@example.org", "a@x.org", "b@x.org",
    "carla@example.org", "prince@example.org",
    "zoe@example.org", "yusuf@example.org", "xavier@example.org",
  ]);
  assert.equal(result.foundCount, 9);
  assert.equal(result.duplicateCount, 3); // ana (same sheet), ben (Staff), carla (Raw list)

  for (const m of result.members) {
    assert.deepEqual(Object.keys(m), ["email", "firstName", "lastName", "fields", "sheet", "row"]);
  }

  assert.deepEqual(result.members[0], {
    email: "ana@example.org", firstName: "Ana", lastName: "Diaz",
    fields: { shift: "9 AM", team: "Setup" }, sheet: "Volunteers", row: 3,
  });
  // Empty cells are left out of fields; a later duplicate (Staff sheet) fills
  // the gap but never overwrites the first occurrence.
  assert.deepEqual(result.members[1].fields, { team: "Kitchen", shift: "Morning" });
  assert.equal(result.members[1].sheet, "Volunteers");
  assert.equal(result.members[1].row, 4);
  // A cell with two addresses: both found, neither gets the row's name.
  assert.deepEqual(result.members[2], {
    email: "a@x.org", firstName: "", lastName: "", fields: {}, sheet: "Volunteers", row: 7,
  });
  // Full name column split; extra "Shift" column from the Staff sheet.
  assert.deepEqual(result.members[4], {
    email: "carla@example.org", firstName: "Carla", lastName: "Ruiz",
    fields: { shift: "Evening" }, sheet: "Staff", row: 2,
  });
  assert.deepEqual(result.members[5], {
    email: "prince@example.org", firstName: "Prince", lastName: "", fields: {}, sheet: "Staff", row: 4,
  });
  // Sheet with no header: rows are offset by the used range start, no names.
  assert.deepEqual(result.members[6], {
    email: "zoe@example.org", firstName: "", lastName: "", fields: {}, sheet: "Raw list", row: 5,
  });
  assert.equal(result.members[8].row, 6);

  assert.deepEqual(result.invalid, [
    { value: "maria.lopez@@example.org", sheet: "Volunteers", row: 5 },
    { value: "d.chen(at)example.org", sheet: "Volunteers", row: 6 },
  ]);

  // Round-trips through JSON (what the Office Script returns).
  assert.deepEqual(JSON.parse(JSON.stringify(result)), result);
});

test("Full name sheet alone reports the full-name header for both name columns", () => {
  const result = scanSheets([staff], "staff.xlsx");
  assert.deepEqual(result.emailColumn, { sheet: "Staff", header: "Email" });
  assert.deepEqual(result.nameColumns, { firstName: "Full name", lastName: "Full name" });
  assert.deepEqual(result.extraColumns, ["shift"]);
});

test("no header anywhere: header is null, no name columns, no extras", () => {
  const result = scanSheets([noHeader], "raw.xlsx");
  assert.deepEqual(result.emailColumn, { sheet: "Raw list", header: null });
  assert.deepEqual(result.nameColumns, { firstName: null, lastName: null });
  assert.deepEqual(result.extraColumns, []);
  assert.equal(result.foundCount, 4);
  assert.equal(result.duplicateCount, 0);
});

test("workbook with no emails", () => {
  const result = scanSheets([empty, sheet("Other", [["Item", "Qty"], ["Chairs", 40]])], "none.xlsx");
  assert.equal(result.emailColumn, null);
  assert.equal(result.foundCount, 0);
  assert.deepEqual(result.members, []);
  assert.equal(result.sheetsScanned, 2);
});

test("non-string values use displayed text (dates, times)", () => {
  const s = sheet(
    "Times",
    [["Email", "Start", "Count"], ["ana@example.org", 0.375, 3]],
    0,
    [["Email", "Start", "Count"], ["ana@example.org", "9:00 AM", "3"]],
  );
  const result = scanSheets([s], "t.xlsx");
  assert.deepEqual(result.members[0].fields, { start: "9:00 AM", count: "3" });
});

test("main() reads each sheet once and handles sheets with no used range", async () => {
  const { loadMain } = await import("./load-pure.mjs");
  const main = loadMain();
  const calls = [];
  const fakeSheet = (name, values, rowIndex) => ({
    getName: () => name,
    getUsedRange: (valuesOnly) => {
      calls.push(`${name}.getUsedRange(${valuesOnly})`);
      if (!values) return undefined; // empty sheet
      return {
        getValues: () => { calls.push(`${name}.getValues`); return values; },
        getTexts: () => { calls.push(`${name}.getTexts`); return values.map((r) => r.map(String)); },
        getRowIndex: () => rowIndex,
      };
    },
  });
  const wb = {
    getWorksheets: () => [
      fakeSheet("Sheet1", [["Name", "Email"], ["Ana Diaz", "ana@example.org"]], 2),
      fakeSheet("Empty", undefined, 0),
    ],
  };
  const out = main(wb, "x.xlsx");
  assert.equal(typeof out, "string");
  const result = JSON.parse(out);
  assert.equal(result.sheetsScanned, 2);
  assert.deepEqual(result.members, [
    { email: "ana@example.org", firstName: "Ana", lastName: "Diaz", fields: {}, sheet: "Sheet1", row: 4 },
  ]);
  assert.deepEqual(calls, [
    "Sheet1.getUsedRange(true)", "Sheet1.getValues", "Sheet1.getTexts", "Empty.getUsedRange(true)",
  ]);
});
