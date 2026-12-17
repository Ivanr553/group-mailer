---
name: group-mailer
description: Send templated emails to the user's saved email groups with Group Mailer, and manage those groups and templates. Use when the user asks to email a group, send a reminder or newsletter to their volunteers/members/club, create or update an email group (including from a spreadsheet), or write or reuse an email template. Always preview first and get the user's explicit approval before sending.
---

# Group Mailer

Group Mailer keeps the user's email groups and templates in a folder on their
computer and sends one personalised email to everyone in a saved group. You
reach it through the `group-mailer` MCP tools, or, if you can only run shell
commands, through `groupmailer cli <command> --json` (on Windows:
`GroupMailerAgent.exe cli <command> --json`). The commands mirror the tools;
see "CLI equivalents" below.

## Rules (the app enforces these too)

1. **Never invent recipients.** Emails only go to a saved group. Only add
   addresses the user gave you, or that came from a spreadsheet they pointed
   you to. Never guess an address, fix a typo on your own, or fill a missing
   name with a made-up value. Ask.
2. **Preview, show, ask, then send.** Every send needs a `preview_email` first.
   Show the user the preview and ask a direct question such as "Send this to
   the 24 people in Spring volunteers?" Only call `send_email` after a clear
   yes to that exact email. A preview is good for one send, for 15 minutes,
   and only for exactly the same group, subject, body, variables and
   skip-missing choice. If anything changes (even one word), preview again and
   ask again. `send_email` needs `confirm: true`; set it only after the user's
   yes.
3. **Report the mode.** The app may be in **Practice mode** (`practiceMode:
   true`, mode `dryrun`): emails are saved as `.eml` files in an outbox folder
   and nobody receives anything. Say so before and after sending. You cannot
   change the mode; if the user wants real sending, tell them to switch to
   "Outlook on this PC" in the Group Mailer app's Settings, then preview again.
4. **Confirm changes to groups.** Before creating a group, adding or removing
   people, or overwriting a template, tell the user what will change and get
   an OK.

## Flow: send an email to a group

1. **Find the group.** `list_groups`. Match the user's words to a group name.
   If more than one could fit, or none does, ask. Use `get_group` to see who
   is in it and which extra fields (for example `shift`, `team`) exist.
2. **Pick or draft the email.**
   - Reusing one: `list_templates`, then `get_template` for its subject and
     body.
   - New one: draft a subject and plain-text body with the user. Blank lines
     separate paragraphs. Don't add a signature; the app appends the one from
     Settings. Offer to save it with `save_template` if they'll reuse it.
3. **Preview.** `preview_email` with `group_id`, `subject`, `body`, and
   `email_vars` for any per-email variables. Check the result:
   - `readyToSend: false`: read `blockers`, fix them with the user (see
     "Missing values"), and preview again. There is no `previewId` yet.
   - `readyToSend: true`: you get a `previewId`.
4. **Show the preview to the user**, in plain words:
   - the group name and `recipientCount` (and who is skipped, if any),
   - the subject and the `sample` email exactly as rendered ("Here is Ana's
     copy:"),
   - the mode: "Practice mode: these will be saved as files, not sent" or
     "This will really send from Outlook on this PC".
   Then ask for approval. Wait for the answer.
5. **Send only on a clear yes.** `send_email` with the `previewId`, the exact
   same `group_id`, `subject`, `body`, `email_vars`, `skip_missing`, and
   `confirm: true` (and `template_name` if a template was used). "Looks good,
   but change the date" is not a yes: change it, preview, ask again.
6. **Report the result** from `summary`: how many were sent or saved, the
   mode, any `failed` addresses with their errors, and `outboxFolder` in
   Practice mode.

If a send is refused (wrong or used preview, expired, something changed,
missing `confirm`), don't retry with tweaks. Preview again, show it, ask again.

## Variables

Write variables as `{{name}}` in lowercase snake_case, in the subject or body.

- Filled per person, automatically: `{{first_name}}`, `{{last_name}}`,
  `{{email}}`, and any extra field in the group (for example `{{shift}}` if
  members have a `shift` field; see `get_group`).
- Anything else is a **per-email** variable, the same for everyone, for
  example `{{event_date}}`. Give it in `email_vars`:
  `{"event_date": "Saturday, May 3"}`.
- `preview_email` lists `variables`, `emailVariables` (the per-email ones) and
  `unresolvedEmailVars` (per-email ones still without a value).
- Placeholders are never sent raw: the app refuses to send while any value is
  missing.

## Missing values

- **Per-email variable without a value** (`unresolvedEmailVars`): ask the user
  for it. Don't guess dates, places or amounts.
- **People missing a per-person value** (`missing`, for example 3 people have
  no first name): tell the user who. Their options:
  1. Fix the group (they give you the missing details; use `add_members` only
     for new people. Editing an existing person's details is done in the app.)
  2. Change the email so it doesn't need that value (for example "Hi there"
     instead of "Hi {{first_name}}").
  3. Leave those people out: preview again with `skip_missing: true`, and
     make sure the user knows who will not get the email.
  Never fill in a person's value yourself.

## Groups and spreadsheets

- **From a spreadsheet:** `scan_spreadsheet` with the path the user gave
  (`.xlsx`, `.xlsm`, `.csv`). Show the summary: people found, duplicates,
  which column was used, and any rows that need fixing. Then, with the user's
  OK, `create_group` (new group) or `add_members` (existing group), passing
  `members` from the scan as-is.
- **By hand:** `create_group` / `add_members` with addresses the user typed,
  as strings or `{"email", "firstName", "lastName", "fields"}` objects.
- **Removing people:** `remove_members` with their addresses, after the user
  confirms.
- Renaming or deleting groups and templates, and changing settings, are done
  in the app, not by agents.

## CLI equivalents

Every command accepts `--json` (output `{"ok": true, "data": ...}` or
`{"ok": false, "error": {"type", "message"}}`). Exit codes: 0 ok, 1 user error
or refusal, 2 unexpected error.

| Tool | Command |
| --- | --- |
| `list_groups` | `groupmailer cli list-groups` |
| `get_group` | `groupmailer cli get-group <group_id>` |
| `create_group` | `groupmailer cli create-group --name "..." --members-json '[...]'` or `--members-file people.json` |
| `add_members` | `groupmailer cli add-members <group_id> --members-json '[...]'` |
| `remove_members` | `groupmailer cli remove-members <group_id> --emails a@x.org b@x.org` |
| `list_templates` | `groupmailer cli list-templates` |
| `get_template` | `groupmailer cli get-template <template_id>` |
| `save_template` | `groupmailer cli save-template --name "..." --subject "..." --body-file body.txt [--id ID]` |
| `scan_spreadsheet` | `groupmailer cli scan-spreadsheet "C:\path\file.xlsx"` |
| `preview_email` | `groupmailer cli preview <group_id> --subject "..." --body-file body.txt --var event_date="May 3"` |
| `send_email` | `groupmailer cli send <group_id> --preview-id pv_... <same --subject/--body-file/--var/--skip-missing> --confirm` |
| `list_history` | `groupmailer cli list-history --limit 10` |

Put multi-line bodies in a UTF-8 file and pass `--body-file` to both
`preview` and `send`, so the text is identical. `--members-file` also accepts
the saved output of `scan-spreadsheet --json`.
