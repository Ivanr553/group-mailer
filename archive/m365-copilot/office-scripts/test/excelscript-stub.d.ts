// Minimal ExcelScript declarations, only what ScanForEmails.ts uses, so the
// script can be type-checked locally under strict settings (no implicit any).
// Signatures follow the official ExcelScript API.
declare namespace ExcelScript {
  interface Workbook {
    getWorksheets(): Worksheet[];
  }
  interface Worksheet {
    getName(): string;
    getUsedRange(valuesOnly?: boolean): Range;
  }
  interface Range {
    getValues(): (string | number | boolean)[][];
    getTexts(): string[][];
    getRowIndex(): number;
  }
}
