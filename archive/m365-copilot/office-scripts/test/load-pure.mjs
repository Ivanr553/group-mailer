// Loads the PURE section of ../ScanForEmails.ts so the tests run the real
// script code, not a copy. Types are stripped with Node's built-in
// stripTypeScriptTypes (Node 22.13+/23.2+), then the code is evaluated.
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const scriptPath = join(here, "..", "ScanForEmails.ts");

export function loadPure() {
  const source = readFileSync(scriptPath, "utf8");
  const start = source.indexOf("// ===== PURE-START");
  const end = source.indexOf("// ===== PURE-END");
  if (start < 0 || end < 0 || end < start) {
    throw new Error("PURE-START / PURE-END markers not found in ScanForEmails.ts");
  }
  const region = source.slice(start, end);
  if (/ExcelScript\./.test(region)) {
    throw new Error("PURE section must not use the ExcelScript API");
  }
  const js = stripTypeScriptTypes(region);
  const exportsList = ["scanSheets", "scanCell", "isValidEmail", "toSnakeCase", "splitFullName", "analyzeSheet"];
  // eslint-disable-next-line no-new-func
  return new Function(`${js}\nreturn { ${exportsList.join(", ")} };`)();
}

// Loads the whole script (main + PURE section) for a smoke test of main()
// against a fake ExcelScript workbook.
export function loadMain() {
  const js = stripTypeScriptTypes(readFileSync(scriptPath, "utf8"));
  // eslint-disable-next-line no-new-func
  return new Function(`${js}\nreturn main;`)();
}
