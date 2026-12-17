# Group Mailer v1: Windows desktop app

Single source of truth for v1. Every piece must match this file; change it here first.

## Context

- Users are non-technical and on Windows PCs. They share one Microsoft 365 Family account (consumer, outlook.com-style), so they share one OneDrive and one mailbox.
- No Copilot Studio, SharePoint, Power Automate or Office Scripts (consumer plan). The old design lives in `archive/m365-copilot/` for reference: its scanner logic and tests, and its card layouts and wording.
- No always-on server. The app runs only while its window is open.
- Developed on a Mac. Windows builds come from GitHub Actions and are published as GitHub Releases (download `GroupMailer.exe`). Don't rely on any personal Windows machine.

## Scope of v1

In: groups (create, rename, delete, add and remove members), Excel/CSV import with scan summary, templates with variables, compose, preview, send, send history, settings.

Storage v1: a folder, default the synced OneDrive folder (`%OneDrive%\GroupMailer`, falling back to `~/GroupMailer`). The storage layer is an interface so a Microsoft Graph backend (reading OneDrive files online with eTag concurrency) drops in for v2.

Sending v1, behind an interface:
- `dryrun` (default): writes each email as a `.eml` file to `GroupMailer/outbox/<send id>/` and records the send as a dry run. Lets anyone try the full flow safely.
- `outlook`: Windows only, drives classic desktop Outlook via COM (`pywin32`, `Outlook.Application`, `CreateItem(0)`, `.Send()`). Sends from whatever account Outlook is signed in to. Doesn't work with "new Outlook"; detect failure and show a plain message.
- `graph`: v2, after the app registration. Leave a stub that raises NotImplementedError.

Out of v1: AI chat box, Graph backends, auto-update, code signing.

## Tech

- Python 3.12 (CI) / 3.13 OK locally. Deps: `pywebview` (Edge WebView2 on Windows), `openpyxl`, `pywin32` (Windows only, marker `sys_platform == "win32"`). Dev: `pytest`, `pyinstaller`.
- Local dev on the Mac: `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`. `.venv/` is gitignored. No `uv` on this Mac.
- UI: plain HTML/CSS/vanilla JS in `src/groupmailer/ui/`, no build step, no CDN (works offline, bundled by PyInstaller). JS calls Python through `window.pywebview.api.<method>(...)`, which returns Promises.

## Layout

```
pyproject.toml                    # owned by core
src/groupmailer/
  __init__.py  __main__.py        # python -m groupmailer  (owned by ui)
  app.py                          # pywebview window + Api class (owned by ui)
  core/                           # owned by core
    models.py storage.py variables.py scanner.py senders.py service.py
  ui/                             # owned by ui
    index.html styles.css app.js mock-api.js
tests/                            # owned by core (ui may add tests/test_app_api.py)
packaging/groupmailer.spec        # owned by packaging
.github/workflows/build.yml       # owned by packaging
docs/                             # this file; packaging adds docs/windows-install.md
```

## Data folder

```
GroupMailer/
  groups/<id>.json
  templates/<id>.json
  sends/<yyyymmdd-hhmmss>-<id>.json
  outbox/<send id>/<n>-<email>.eml     (dry run only)
  settings.json                        (shared settings: signature, from name)
```
Per-computer settings (chosen data folder and `senderMode`, since Outlook is installed per PC) live in the user config dir (`%APPDATA%\GroupMailer\local.json`, `~/Library/Application Support/GroupMailer/local.json` on Mac).

- Ids: slug of the name + `-` + 6 random lowercase alphanumerics, e.g. `spring-volunteers-k3x9qa`.
- Group file: `{"id","name","createdAt","updatedAt","updatedBy","version":int,"members":[{"email","firstName","lastName","fields":{}}]}`. Emails lowercased, trimmed, unique per group. `updatedBy` = computer name.
- Template file: `{"id","name","subject","body","createdAt","updatedAt","updatedBy","version"}`.
- Send file: `{"id","groupId","groupName","templateName","subject","body","emailVars","mode":"dryrun|outlook|graph","sentAt","sentBy","recipientCount","sentCount","failedCount","failed":[{"email","error"}]}`.
- Timestamps ISO 8601 UTC with `Z`.
- Writes are atomic (write temp file in same dir, `os.replace`).
- Concurrency: every save passes the `version` it loaded. Storage re-reads the file; if the on-disk version differs, raise `ConflictError` (the UI reloads and tells the user). Saving increments `version`.
- OneDrive conflict copies (e.g. `spring-volunteers-k3x9qa-DESKTOP-ABC.json`, or any extra file whose `id` field duplicates another) are reported by `get_status()` as `conflicts`, never silently loaded twice.

## Variables

- Syntax `{{name}}`, lowercase snake_case; tolerate spaces inside braces.
- Per-person built-ins: `first_name`, `last_name`, `email`. Per-person extras: keys of the member's `fields`. Anything else is per-email, supplied once at send time in `emailVars`.
- Resolution order: per-person built-in, then per-person extra, then per-email. Empty string counts as missing.
- Unresolved variables are never sent as raw `{{...}}`: preview reports them, send refuses unless `skipMissing` (skip members missing per-person values). Unset per-email variables always block sending.

## Spreadsheet scan

Port `archive/m365-copilot/office-scripts/ScanForEmails.ts` to Python (`openpyxl` for .xlsx/.xlsm, `csv` for .csv; .xls not supported in v1: clear error). Port its fixtures and tests too. Decisions that override the old contract:
- In a sheet with a detected header row, only the email column counts (the column with the most valid addresses). In a sheet with no header, every cell counts. The result says which.
- `foundCount` = all email-like values found (valid + invalid, including duplicates). `duplicateCount`, `invalid` as before. `members` = unique valid addresses. So 52 found, 3 duplicates, 2 invalid gives 47 members.
- Empty field values are left out of `fields`.

Result shape:
```json
{"fileName":"Spring volunteers.xlsx","sheetsScanned":2,
 "emailColumn":{"sheet":"Sheet1","header":"Contact Email"},
 "nameColumns":{"firstName":"First Name","lastName":"Last Name"},
 "extraColumns":["shift","team"],
 "scope":"email-column",
 "foundCount":52,"duplicateCount":3,
 "members":[{"email":"ana@example.org","firstName":"Ana","lastName":"Diaz","fields":{"shift":"9 AM"},"sheet":"Sheet1","row":2}],
 "invalid":[{"value":"maria.lopez@@example.org","sheet":"Sheet1","row":14}]}
```

## Service API (core/service.py `Service`, exposed 1:1 to JS by app.py `Api`)

All methods take and return JSON-serializable values. Errors: raise `GroupMailerError` subclasses (`ConflictError`, `NotFoundError`, `ValidationError`, `SendError`); `Api` catches them and returns `{"error": {"type": "...", "message": "plain-language text"}}`. Successful calls return `{"ok": true, "data": ...}`.

| Method | Args | Returns `data` |
| --- | --- | --- |
| `get_status()` | | `{"dataFolder","dataFolderExists","isOneDrive","senderMode","outlookAvailable","conflicts":[paths],"computerName"}` |
| `get_settings()` | | `{"dataFolder","senderMode","signature","fromName"}` |
| `save_settings(settings)` | partial dict | settings |
| `list_groups()` | | `[{"id","name","memberCount","updatedAt","updatedBy"}]` sorted by name |
| `get_group(group_id)` | | full group |
| `create_group(name, members)` | members list | full group (dedupes, validates emails) |
| `rename_group(group_id, name, version)` | | full group |
| `add_members(group_id, members, version)` | | `{"group", "addedCount", "alreadyPresentCount", "invalid":[...]}` |
| `remove_members(group_id, emails, version)` | | `{"group","removedCount"}` |
| `delete_group(group_id)` | | `{"deleted": id}` |
| `list_templates()` | | `[{"id","name","subject","variables":[...],"updatedAt"}]` |
| `get_template(template_id)` | | full template + `variables` |
| `save_template(template)` | with `id`+`version` to update, without to create | full template |
| `delete_template(template_id)` | | `{"deleted": id}` |
| `scan_spreadsheet(path)` | file path | scan result |
| `preview(group_id, subject, body, email_vars)` | | `{"recipientCount","sample":{"name","email","subject","body"},"missing":[{"variable","count","emails"}],"unresolvedEmailVars":[...],"variables":[...],"skippedIfMissing":int}` |
| `send(group_id, subject, body, email_vars, template_name, skip_missing)` | | `{"sendId","mode","sentCount","failedCount","failed","sentAt","outboxFolder"?}` |
| `list_history(limit=50)` | | send records, newest first (without body) |

`app.py` also adds UI-only methods: `pick_spreadsheet()` (native open dialog via pywebview, filters xlsx/xlsm/csv, returns path or null), `pick_folder()`, `open_folder(path)` (Explorer/Finder).

Email bodies: plain text; sent as HTML with paragraphs from blank lines, single newlines as `<br>`, text HTML-escaped, plus the plain-text alternative. Signature from settings appended.

## UI

Look and wording follow the approved demo (see `archive/m365-copilot/cards/` and the cards' sample data): calm, roomy, Segoe UI, big buttons, plain language, light theme with dark-mode support via `prefers-color-scheme`. Window 1100x760, min 900x640.

Screens (left sidebar: Home, Send an email, Groups, Import spreadsheet, Templates, History, Settings):
1. Home: greeting, four big tiles (Send an email, Import a spreadsheet, Groups, Templates), last 3 sends.
2. Groups: list with member counts; group detail with members table (search, add one person, remove selected, rename, delete with confirm).
3. Import: pick file, then the "Spreadsheet scanned" summary (counts, which column was used, the "need fixing" box with rows), group name input, buttons "Create group with N people" / "Add to existing group" (dropdown) / "Review list" (expandable table) / Cancel.
4. Templates: list, editor (name, subject, body), variable chips that insert `{{first_name}}` etc.
5. Send an email: step 1 pick group; step 2 pick template or "Write a new email"; step 3 edit subject/body with variable chips, inputs auto-appear for per-email variables; "Preview".
6. Preview: "Ready to send" card: To, Template, Subject, rendered sample for the first person ("Showing Ana's copy"), missing-value warnings with "Send, skipping N people" option, main button "Send to N people", Edit, Cancel. In dryrun mode a clear banner: "Practice mode: emails are saved, not sent."
7. Sent: "Sent" (or "Saved (practice mode)"), Delivered / From / Time, failures list, "Open outbox folder" in dryrun, "Back to home".
8. History: table of sends; click for details.
9. Settings: data folder (with OneDrive detection), sending mode (Practice / Outlook on this PC), signature, from name. Shows conflicts if any.

Every destructive or sending action needs an explicit confirm button; nothing sends from a single click on a list.

`mock-api.js`: when `window.pywebview` is absent (opened in a plain browser), install an in-memory fake API with sample data so the UI can be developed and screenshotted without Python.

## Agent access: MCP, CLI, skill

The same `Service` is exposed to AI agents, locally, with no server:
- `groupmailer mcp` (also `GroupMailerAgent.exe mcp`): a stdio MCP server (official `mcp` Python SDK, FastMCP). The AI app launches it as a child process for the session; nothing runs at startup. Tools mirror the Service API: `list_groups`, `get_group`, `create_group`, `add_members`, `remove_members`, `list_templates`, `get_template`, `save_template`, `scan_spreadsheet`, `preview_email`, `send_email`, `list_history`.
- `groupmailer cli <command> --json`: the same operations as a command line for agents that only run shell commands.
- `docs/agents/SKILL.md`: a skill file teaching any agent the flows (pick group, draft, preview, get the human's approval, send) and the rules below. `docs/agents/README.md`: how to connect Claude Desktop, LM Studio, VS Code and other MCP clients on Windows and Mac.

Safety rules, enforced in code, not just in the docs:
- `send_email` requires a `preview_id` returned by `preview_email` for the exact same group, subject, body and variables, created in the last 15 minutes, and `confirm: true`. Any change requires a new preview.
- Agents can't change the sender mode. Whatever the app's settings say (practice mode by default) applies.
- Every send through MCP or CLI is logged with `sentBy` = `"<computer> via agent"`.

## Release

GitHub Actions on push to `main` and on tags `v*`: run tests (ubuntu or windows), then on `windows-latest`:
- Install PyInstaller (pinned) from its sdist with `PYINSTALLER_COMPILE_BOOTLOADER=1`, so the bootloader is compiled on the runner with MSVC instead of using the prebuilt one that antivirus heuristics flag. The step checks the result differs from the prebuilt `runw.exe`; if compiling fails it falls back to the prebuilt wheel with a warning.
- Build `packaging/groupmailer.spec`: one onedir folder, `dist/GroupMailer/`, with `GroupMailer.exe` (windowed, bundles `ui/`) and `GroupMailerAgent.exe` (console, no pywebview) side by side, sharing `_internal/` (one COLLECT; each exe keeps its own PYZ). No onefile (it unpacks to %TEMP%, which got the onefile exe flagged by Defender), no UPX. Both exes carry a Windows version resource (CompanyName/ProductName "Group Mailer") generated by `packaging/make_version_info.py`.
- Smoke-test: `GroupMailer.exe --smoke-test`, `GroupMailerAgent.exe` MCP initialize + tools/list over stdio, and `cli list-groups --json`. (A windowed exe has no console handles, so MCP's stdin/stdout can't reach `GroupMailer.exe`; hence the separate agent exe.)
- Compile `packaging/installer.iss` with Inno Setup into `GroupMailer-Setup.exe`: per-user install (no admin) into `%LOCALAPPDATA%\Programs\Group Mailer`, Start menu shortcut for the app only, optional desktop shortcut, uninstaller in Apps & features, stable AppId. An optional task (on by default) adds both exes to Windows Controlled folder access allowed apps, elevating once only if CFA is on, and the uninstaller removes them again.
- Smoke-test the installer: silent install to a temp folder, run the installed `GroupMailer.exe --smoke-test`, silent uninstall.
- Publish `GroupMailer-Setup.exe` as the only asset: tags `v*` get a GitHub Release; pushes to `main` recreate the rolling prerelease "Latest build" (tag `latest`).

The version has one source, `groupmailer.__version__` (pyproject reads it too); the exes' version resources and the installer's AppVersion come from it.
The exes and installer are unsigned in v1, so Windows SmartScreen shows "Windows protected your PC": More info, Run anyway. Defender false positives are documented in the install guide (allow in Protection history, report at Microsoft's file submission page).
