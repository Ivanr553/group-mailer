# Office Script: ScanForEmails

`ScanForEmails.ts` looks through every worksheet of an Excel workbook, finds the email addresses and returns the "Spreadsheet scan result" JSON (`scanJson`) defined in `docs/contracts.md`. The GM_ScanSpreadsheet flow runs it on the file a user uploads to the agent.

The workbook doesn't need an Excel table, and the addresses can be anywhere on any sheet.

## Add the script in Excel on the web

1. Open any workbook in Excel on the web (excel.office.com) with your work account.
2. Go to the **Automate** tab and select **New script**.
3. Delete the sample code in the Code Editor, then paste in the whole of `ScanForEmails.ts`.
4. Rename the script to **ScanForEmails**: select the name at the top of the editor.
5. Select **Save script**. Excel saves it as `ScanForEmails.osts` in your OneDrive under `Documents/Office Scripts/`.

To share the script with the flow's owner or co-owners, open it and choose **Share** in the script details. Otherwise only you can pick it in Power Automate.

The script needs one input, `fileName`, which is only copied back into the result. It doesn't change the workbook.

## How Power Automate runs it

The GM_ScanSpreadsheet flow (see `flows/`) does this:

1. It takes `fileName` and `fileContentBase64` from the agent.
2. It saves the file into OneDrive for Business or a SharePoint library, for example `/GroupMailer/Imports/`. Office Scripts can only run on files stored there, not on email attachments or local files.
3. It runs the **Run script** action from the **Excel Online (Business)** connector:
   - Location / Document Library: the OneDrive or SharePoint place where step 2 saved the file
   - File: the file saved in step 2
   - Script: `ScanForEmails`
   - `fileName`: the flow's `fileName` input
4. The action's `result` output is the JSON string. The flow returns it to the agent as `scanJson`, unchanged.
5. Optional: delete the temporary file afterwards.

Notes:

- The file must be `.xlsx`. Convert `.xls` and `.csv` files first: open them in Excel and save them as `.xlsx`.
- Run script has time and size limits (about 120 seconds per run). Big workbooks with tens of thousands of rows are fine. Huge ones may time out.
- The script reads each sheet's used range in one call, `getValues()` plus `getTexts()`, and never calls Excel cell by cell.

## Scanning rules (as implemented)

- Every worksheet is counted in `sheetsScanned`, including empty ones.
- A cell can hold several addresses, separated by `,` `;` spaces or line breaks. `Ana <ana@x.org>` and `mailto:` links work too. Addresses are trimmed and lowercased.
- **Header row**, per sheet: a row above the first row that holds an email, where most cells are text rather than emails or numbers. When several rows qualify, for example a title row above the real header, the script prefers the row with header words like email or name, then the row with the most text cells. A sheet can have no header.
- **Email column**, per sheet: the column with the most valid addresses. The top-level `emailColumn` is the sheet with the most addresses. `header` is `null` when that sheet has no header row.
- **Name columns** are matched by header:
  - first, first name, given name, forename
  - last, last name, surname, family name
  - name, full name, display name, contact name

  Separate first and last columns win over a full name column. A full name is split as `Ana Maria Diaz` → `Ana` / `Maria Diaz`, or `Diaz, Ana` → `Ana` / `Diaz`. When a full name column is used, `nameColumns` reports its header for both `firstName` and `lastName`. Missing name columns are `null`.
- **Extra columns**: every other non-empty header on the header row becomes a snake_case key: `T-shirt Size` → `t_shirt_size`. Repeated keys get `_2`, `_3`. Each member's `fields` holds only that row's non-empty values, as the text shown in Excel, so dates and times read like `9:00 AM`. `extraColumns` collects the keys from every sheet that has emails.
- Names and fields are attached only to an address that is alone in its row's email column. Addresses found in other cells, or the second address in a multi-address cell, are still members, but with empty names and fields.
- **Duplicates** across or within sheets are kept once, at the first place they appear. Each repeat adds 1 to `duplicateCount`. A repeat can fill in names or fields the first one lacked, but never overwrites them. `foundCount` is the number of unique members.
- **Invalid**: any piece of a cell that contains `@` or `(at)` but isn't a valid address, for example `maria.lopez@@example.org` or `d.chen(at)example.org`. It is reported with the sheet and the 1-based Excel row. `d.chen (at) example.org` is joined into a single value.

## Local tests

You need Node 22.13 or later (23.x is fine). Nothing to install. From the repo root, run:

```sh
node --disable-warning=ExperimentalWarning office-scripts/test/scan.test.mjs
```

`test/load-pure.mjs` reads `ScanForEmails.ts` and takes the code between the `PURE-START` and `PURE-END` markers. It strips the types with Node's built-in `stripTypeScriptTypes` and runs that code, so the tests use the real script rather than a copy. One test also runs `main()` against a fake workbook. Keep every Excel API call in `main()`, above the PURE section. The loader fails if the PURE section uses `ExcelScript.`.

Optional strict type check (no implicit `any`), using a small stub of the ExcelScript types:

```sh
npx -p typescript tsc -p office-scripts/test/tsconfig.json
```

The tests cover:

- several sheets
- duplicates within and across sheets
- `a@x.org; b@x.org` in one cell
- malformed addresses
- a title row above the header
- a sheet with no header and a used range that doesn't start at row 1
- a Full name column
- extra columns such as Shift and Team
- an empty sheet
- a workbook with no emails
- times shown as text
