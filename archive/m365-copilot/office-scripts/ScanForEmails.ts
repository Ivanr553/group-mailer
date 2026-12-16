/**
 * ScanForEmails - Office Script for Group Mailer.
 *
 * Scans every worksheet of the workbook for email addresses and returns the
 * "Spreadsheet scan result" JSON described in docs/contracts.md.
 *
 * Called by the GM_ScanSpreadsheet flow through the Excel Online (Business)
 * "Run script" action. Parameter: fileName (shown back in the result).
 *
 * Everything between the PURE-START and PURE-END markers works only on plain
 * arrays of cell values, so the local tests in office-scripts/test/ run that
 * exact code. Keep Excel API calls inside main().
 */

function main(workbook: ExcelScript.Workbook, fileName: string): string {
  const sheets: SheetInput[] = [];
  const worksheets: ExcelScript.Worksheet[] = workbook.getWorksheets();
  for (let i = 0; i < worksheets.length; i++) {
    const ws: ExcelScript.Worksheet = worksheets[i];
    // valuesOnly = true: ignore cells that only carry formatting.
    const used: ExcelScript.Range | undefined = ws.getUsedRange(true);
    if (!used) {
      sheets.push({ name: ws.getName(), values: [], texts: [], startRow: 0 });
      continue;
    }
    // One bulk read of values and displayed text per sheet; no per-cell calls.
    sheets.push({
      name: ws.getName(),
      values: used.getValues() as CellValue[][],
      texts: used.getTexts(),
      startRow: used.getRowIndex(),
    });
  }
  return JSON.stringify(scanSheets(sheets, fileName));
}

// ===== PURE-START (no Excel API below this line; tested locally) =====

type CellValue = string | number | boolean;

interface SheetInput {
  name: string;
  /** Result of Range.getValues() for the used range. */
  values: CellValue[][];
  /** Result of Range.getTexts() (displayed text); may be empty. */
  texts: string[][];
  /** 0-based worksheet row index of the first row of the used range. */
  startRow: number;
}

interface FieldMap {
  [key: string]: string;
}

interface ScanMember {
  email: string;
  firstName: string;
  lastName: string;
  fields: FieldMap;
  sheet: string;
  row: number;
}

interface ScanInvalid {
  value: string;
  sheet: string;
  row: number;
}

interface ScanEmailColumn {
  sheet: string;
  header: string | null;
}

interface ScanNameColumns {
  firstName: string | null;
  lastName: string | null;
}

interface ScanResult {
  fileName: string;
  sheetsScanned: number;
  emailColumn: ScanEmailColumn | null;
  nameColumns: ScanNameColumns;
  extraColumns: string[];
  foundCount: number;
  duplicateCount: number;
  members: ScanMember[];
  invalid: ScanInvalid[];
}

interface ExtraColumn {
  col: number;
  key: string;
}

interface SheetLayout {
  headerRow: number; // index into values, -1 when no header
  emailCol: number; // -1 when the sheet has no valid email
  emailCount: number;
  emailHeader: string | null;
  firstCol: number;
  lastCol: number;
  fullCol: number;
  firstHeader: string | null;
  lastHeader: string | null;
  fullHeader: string | null;
  extras: ExtraColumn[];
}

interface CellScan {
  valid: string[];
  invalid: string[];
}

const EMAIL_PATTERN: RegExp =
  /^[a-z0-9!#$%&'*+\/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+\/=?^_`{|}~-]+)*@([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/;

const FIRST_NAME_HEADERS: string[] = ["first name", "firstname", "first", "given name", "givenname", "given", "forename"];
const LAST_NAME_HEADERS: string[] = ["last name", "lastname", "last", "surname", "family name", "familyname"];
const FULL_NAME_HEADERS: string[] = ["full name", "fullname", "name", "display name", "contact name"];

/** Text of a cell: displayed text when usable, otherwise the raw value. */
function cellText(sheet: SheetInput, r: number, c: number): string {
  const row: CellValue[] = sheet.values[r];
  const raw: CellValue = row && c < row.length ? row[c] : "";
  if (typeof raw === "string") {
    return raw.trim();
  }
  const textRow: string[] | undefined = sheet.texts && sheet.texts[r];
  const shown: string = textRow && c < textRow.length ? String(textRow[c]).trim() : "";
  // "#####" is what Excel shows when a column is too narrow.
  if (shown !== "" && !/^#+$/.test(shown)) {
    return shown;
  }
  return raw === null || raw === undefined ? "" : String(raw).trim();
}

function isValidEmail(candidate: string): boolean {
  return EMAIL_PATTERN.test(candidate) && candidate.length <= 254;
}

/** Looks like someone tried to write an email address. */
function isAttemptedEmail(token: string): boolean {
  return token.indexOf("@") >= 0 || token.toLowerCase().indexOf("(at)") >= 0;
}

/** Strip wrappers such as <...>, quotes, "mailto:" and trailing punctuation. */
function cleanToken(token: string): string {
  let t: string = token.trim();
  if (t.toLowerCase().indexOf("mailto:") === 0) {
    t = t.substring(7);
  }
  t = t.replace(/^[<\[("']+/, "").replace(/[>\]"'.:]+$/, "");
  // Drop a closing ")" only when it has no matching "(" (keeps "(at)").
  while (t.length > 0 && t.charAt(t.length - 1) === ")" && t.indexOf("(") < 0) {
    t = t.substring(0, t.length - 1);
  }
  return t.trim();
}

/** Split a cell on , ; whitespace and newlines; classify each token. */
function scanCell(text: string): CellScan {
  const result: CellScan = { valid: [], invalid: [] };
  if (text === "") {
    return result;
  }
  // Join "name (at) domain" so it is reported as one invalid value.
  const joined: string = text.replace(/\s*\(\s*at\s*\)\s*/gi, "(at)").replace(/\s*@\s*/g, "@");
  const parts: string[] = joined.split(/[,;\s]+/);
  for (let i = 0; i < parts.length; i++) {
    const token: string = cleanToken(parts[i]);
    if (token === "") {
      continue;
    }
    const lower: string = token.toLowerCase();
    if (isValidEmail(lower)) {
      result.valid.push(lower);
    } else if (isAttemptedEmail(token)) {
      result.invalid.push(token);
    }
  }
  return result;
}

function normalizeHeader(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function toSnakeCase(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function columnLetter(col: number): string {
  let n: number = col + 1;
  let s: string = "";
  while (n > 0) {
    const m: number = (n - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
}

function isNumericText(text: string): boolean {
  return /^[-+$€£]?[0-9][0-9.,:\/%\s-]*$/.test(text);
}

function rowWidth(sheet: SheetInput): number {
  let width: number = 0;
  for (let r = 0; r < sheet.values.length; r++) {
    if (sheet.values[r].length > width) {
      width = sheet.values[r].length;
    }
  }
  return width;
}

function headerKeywordScore(text: string): number {
  const h: string = normalizeHeader(text);
  if (h === "") {
    return 0;
  }
  if (/\be ?mail\b|\bemail address\b/.test(h)) {
    return 2;
  }
  if (FIRST_NAME_HEADERS.indexOf(h) >= 0 || LAST_NAME_HEADERS.indexOf(h) >= 0 || FULL_NAME_HEADERS.indexOf(h) >= 0) {
    return 1;
  }
  return 0;
}

/**
 * Header row: a row above the first row holding any email (valid or
 * attempted) whose non-empty cells are mostly non-email text. When several
 * rows qualify (e.g. a title row above the real header), prefer the one with
 * header keywords (email, name...), then the most text cells, then the
 * earliest. Returns -1 when there is none.
 */
function detectHeaderRow(sheet: SheetInput, width: number): number {
  let best: number = -1;
  let bestScore: number = -1;
  for (let r = 0; r < sheet.values.length; r++) {
    let nonEmpty: number = 0;
    let textCells: number = 0;
    let emailish: number = 0;
    let keywords: number = 0;
    for (let c = 0; c < width; c++) {
      const t: string = cellText(sheet, r, c);
      if (t === "") {
        continue;
      }
      nonEmpty++;
      const cell: CellScan = scanCell(t);
      if (cell.valid.length > 0 || cell.invalid.length > 0) {
        emailish++;
      } else if (!isNumericText(t)) {
        textCells++;
        keywords += headerKeywordScore(t);
      }
    }
    if (emailish > 0) {
      break; // data starts here; headers only live above it
    }
    if (nonEmpty === 0 || textCells * 2 <= nonEmpty) {
      continue;
    }
    const score: number = keywords * 1000 + textCells;
    if (score > bestScore) {
      best = r;
      bestScore = score;
    }
  }
  return best;
}

function analyzeSheet(sheet: SheetInput): SheetLayout {
  const width: number = rowWidth(sheet);
  const layout: SheetLayout = {
    headerRow: detectHeaderRow(sheet, width),
    emailCol: -1,
    emailCount: 0,
    emailHeader: null,
    firstCol: -1,
    lastCol: -1,
    fullCol: -1,
    firstHeader: null,
    lastHeader: null,
    fullHeader: null,
    extras: [],
  };

  // Email column: the column with the most cells holding a valid address.
  const counts: number[] = [];
  for (let c = 0; c < width; c++) {
    counts.push(0);
  }
  for (let r = layout.headerRow + 1; r < sheet.values.length; r++) {
    for (let c = 0; c < width; c++) {
      if (scanCell(cellText(sheet, r, c)).valid.length > 0) {
        counts[c]++;
      }
    }
  }
  for (let c = 0; c < width; c++) {
    if (counts[c] > layout.emailCount) {
      layout.emailCount = counts[c];
      layout.emailCol = c;
    }
  }

  if (layout.headerRow < 0) {
    return layout;
  }

  if (layout.emailCol >= 0) {
    const h: string = cellText(sheet, layout.headerRow, layout.emailCol);
    layout.emailHeader = h === "" ? null : h;
  }

  // Name columns by header text.
  for (let c = 0; c < width; c++) {
    if (c === layout.emailCol) {
      continue;
    }
    const raw: string = cellText(sheet, layout.headerRow, c);
    const h: string = normalizeHeader(raw);
    if (layout.firstCol < 0 && FIRST_NAME_HEADERS.indexOf(h) >= 0) {
      layout.firstCol = c;
      layout.firstHeader = raw;
    } else if (layout.lastCol < 0 && LAST_NAME_HEADERS.indexOf(h) >= 0) {
      layout.lastCol = c;
      layout.lastHeader = raw;
    } else if (layout.fullCol < 0 && FULL_NAME_HEADERS.indexOf(h) >= 0) {
      layout.fullCol = c;
      layout.fullHeader = raw;
    }
  }

  // Extra columns: every other non-empty header on the header row.
  const usedKeys: string[] = [];
  for (let c = 0; c < width; c++) {
    if (c === layout.emailCol || c === layout.firstCol || c === layout.lastCol || c === layout.fullCol) {
      continue;
    }
    const raw: string = cellText(sheet, layout.headerRow, c);
    if (raw === "") {
      continue;
    }
    let key: string = toSnakeCase(raw);
    if (key === "") {
      key = "column_" + columnLetter(c).toLowerCase();
    }
    if (/^[0-9]/.test(key)) {
      key = "col_" + key;
    }
    let unique: string = key;
    let n: number = 2;
    while (usedKeys.indexOf(unique) >= 0) {
      unique = key + "_" + n;
      n++;
    }
    usedKeys.push(unique);
    layout.extras.push({ col: c, key: unique });
  }
  return layout;
}

/** "Diaz, Ana" -> Ana / Diaz; "Ana Maria Diaz" -> Ana / Maria Diaz. */
function splitFullName(full: string): string[] {
  const text: string = full.replace(/\s+/g, " ").trim();
  if (text === "") {
    return ["", ""];
  }
  const comma: number = text.indexOf(",");
  if (comma > 0) {
    return [text.substring(comma + 1).trim(), text.substring(0, comma).trim()];
  }
  const space: number = text.indexOf(" ");
  if (space < 0) {
    return [text, ""];
  }
  return [text.substring(0, space), text.substring(space + 1)];
}

function scanSheets(sheets: SheetInput[], fileName: string): ScanResult {
  const members: ScanMember[] = [];
  const invalid: ScanInvalid[] = [];
  const indexByEmail: { [email: string]: number } = {};
  const extraColumns: string[] = [];
  let duplicateCount: number = 0;
  let primary: SheetLayout | null = null;
  let primarySheet: string = "";

  for (let s = 0; s < sheets.length; s++) {
    const sheet: SheetInput = sheets[s];
    if (!sheet.values || sheet.values.length === 0) {
      continue;
    }
    const layout: SheetLayout = analyzeSheet(sheet);
    if (layout.emailCount > 0 && (primary === null || layout.emailCount > primary.emailCount)) {
      primary = layout;
      primarySheet = sheet.name;
    }
    if (layout.emailCount > 0) {
      for (let e = 0; e < layout.extras.length; e++) {
        if (extraColumns.indexOf(layout.extras[e].key) < 0) {
          extraColumns.push(layout.extras[e].key);
        }
      }
    }

    const width: number = rowWidth(sheet);
    for (let r = 0; r < sheet.values.length; r++) {
      if (r === layout.headerRow) {
        continue;
      }
      const excelRow: number = sheet.startRow + r + 1;
      for (let c = 0; c < width; c++) {
        const cell: CellScan = scanCell(cellText(sheet, r, c));
        for (let i = 0; i < cell.invalid.length; i++) {
          invalid.push({ value: cell.invalid[i], sheet: sheet.name, row: excelRow });
        }
        // Names and fields belong to a row's email only when it is alone in
        // the email column; extra addresses in a cell get the bare address.
        const withDetails: boolean = c === layout.emailCol && cell.valid.length === 1 && layout.headerRow >= 0;
        for (let i = 0; i < cell.valid.length; i++) {
          const member: ScanMember = {
            email: cell.valid[i],
            firstName: "",
            lastName: "",
            fields: {},
            sheet: sheet.name,
            row: excelRow,
          };
          if (withDetails) {
            if (layout.firstCol >= 0 || layout.lastCol >= 0) {
              member.firstName = layout.firstCol >= 0 ? cellText(sheet, r, layout.firstCol) : "";
              member.lastName = layout.lastCol >= 0 ? cellText(sheet, r, layout.lastCol) : "";
            } else if (layout.fullCol >= 0) {
              const parts: string[] = splitFullName(cellText(sheet, r, layout.fullCol));
              member.firstName = parts[0];
              member.lastName = parts[1];
            }
            for (let e = 0; e < layout.extras.length; e++) {
              const v: string = cellText(sheet, r, layout.extras[e].col);
              if (v !== "") {
                member.fields[layout.extras[e].key] = v;
              }
            }
          }
          const existing: number | undefined = indexByEmail[member.email];
          if (existing === undefined) {
            indexByEmail[member.email] = members.length;
            members.push(member);
          } else {
            duplicateCount++;
            // Keep the first occurrence; fill gaps from later ones.
            const first: ScanMember = members[existing];
            if (first.firstName === "" && first.lastName === "") {
              first.firstName = member.firstName;
              first.lastName = member.lastName;
            }
            const keys: string[] = Object.keys(member.fields);
            for (let k = 0; k < keys.length; k++) {
              if (first.fields[keys[k]] === undefined) {
                first.fields[keys[k]] = member.fields[keys[k]];
              }
            }
          }
        }
      }
    }
  }

  const nameColumns: ScanNameColumns = { firstName: null, lastName: null };
  let emailColumn: ScanEmailColumn | null = null;
  if (primary !== null) {
    emailColumn = { sheet: primarySheet, header: primary.emailHeader };
    if (primary.firstCol >= 0 || primary.lastCol >= 0) {
      nameColumns.firstName = primary.firstHeader;
      nameColumns.lastName = primary.lastHeader;
    } else if (primary.fullCol >= 0) {
      nameColumns.firstName = primary.fullHeader;
      nameColumns.lastName = primary.fullHeader;
    }
  }

  return {
    fileName: fileName,
    sheetsScanned: sheets.length,
    emailColumn: emailColumn,
    nameColumns: nameColumns,
    extraColumns: extraColumns,
    foundCount: members.length,
    duplicateCount: duplicateCount,
    members: members,
    invalid: invalid,
  };
}

// ===== PURE-END =====
