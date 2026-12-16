# Contracts

The single source of truth for names, fields and interfaces. Every piece of the build (SharePoint, flows, Office Script, cards, agent) must match this file. Change it here first.

Assumption for the first build: the tenant allows Copilot Studio, Power Automate (standard connectors), SharePoint, and Office Scripts. If something turns out to be blocked, we work backwards from this design.

Target environment: Microsoft 365 work tenant, users on Windows, agent published to Microsoft 365 Copilot and Teams.

## SharePoint lists (one site, e.g. `/sites/GroupMailer`)

### GM_Groups
| Column | Internal name | Type | Notes |
| --- | --- | --- | --- |
| Group name | Title | Single line | Unique per owner |
| Description | GMDescription | Multi-line plain | Optional |
| Owner | GMOwner | Person | Who created it |
| Visibility | GMVisibility | Choice: Shared, Personal | Default Shared |

### GM_Members
| Column | Internal name | Type | Notes |
| --- | --- | --- | --- |
| Email | Title | Single line | Lowercased, trimmed |
| Group | GMGroup | Lookup to GM_Groups (Title) | |
| First name | GMFirstName | Single line | |
| Last name | GMLastName | Single line | |
| Extra fields | GMFields | Multi-line plain | JSON object of extra spreadsheet columns, keys in snake_case, e.g. `{"shift":"9 AM"}` |
| Status | GMStatus | Choice: Active, Removed | Default Active; removal is soft |

### GM_Templates
| Column | Internal name | Type | Notes |
| --- | --- | --- | --- |
| Template name | Title | Single line | |
| Subject | GMSubject | Single line | May contain variables |
| Body | GMBody | Multi-line plain | May contain variables; blank line = paragraph |
| Variables | GMVariables | Single line | Comma-separated list of variables used, informational |
| Owner | GMOwner | Person | |

### GM_SendLog
| Column | Internal name | Type | Notes |
| --- | --- | --- | --- |
| Subject | Title | Single line | Subject as sent (unrendered) |
| Group | GMGroup | Lookup to GM_Groups | |
| Template name | GMTemplateName | Single line | Blank if free-written |
| Sent by | GMSentBy | Person | |
| Sent at | GMSentAt | Date and time | |
| Recipients | GMRecipientCount | Number | |
| Succeeded | GMSuccessCount | Number | |
| Failed | GMFailedCount | Number | |
| Failed recipients | GMFailedRecipients | Multi-line plain | One email per line |

## Variables

- Syntax: `{{name}}`, lowercase snake_case, no spaces inside the braces (tolerate spaces when parsing: `{{ first_name }}`).
- Per-person built-ins: `first_name`, `last_name`, `email`.
- Per-person extras: any key in a member's `GMFields` JSON.
- Per-email: any other variable (e.g. `date`, `location`). Values are supplied once at send time as a JSON object `emailVars`.
- Resolution order: per-person built-in → per-person extra → per-email. Anything unresolved is reported, never sent as raw `{{...}}`.

## Agent flows (Power Automate, trigger "When an agent calls the flow", respond to agent)

All complex inputs and outputs are JSON strings. Names are exact.

| Flow | Inputs | Outputs |
| --- | --- | --- |
| GM_ListGroups | — | `groupsJson`: `[{"id":1,"name":"Spring Volunteers","memberCount":47,"visibility":"Shared"}]` |
| GM_GetGroupMembers | `groupId` (number) | `membersJson`: `[{"email","firstName","lastName","fields":{}}]`, `memberCount` |
| GM_CreateGroup | `groupName`, `visibility`, `membersJson` | `groupId`, `addedCount`, `skippedJson` |
| GM_AddMembers | `groupId`, `membersJson` | `addedCount`, `alreadyPresentCount` |
| GM_RemoveMembers | `groupId`, `emailsJson` (`["a@x.org"]`) | `removedCount`, `notFoundJson` |
| GM_ListTemplates | — | `templatesJson`: `[{"id","name","subject","variables"}]` |
| GM_GetTemplate | `templateId` | `name`, `subject`, `body`, `variables` |
| GM_PreviewEmail | `groupId`, `subject`, `body`, `emailVarsJson` | `recipientCount`, `sampleName`, `sampleSubject`, `sampleBody` (rendered for the first active member), `missingJson`: `[{"variable":"shift","count":3,"emails":["..."]}]`, `unresolvedEmailVarsJson`: `["date"]` |
| GM_SendToGroup | `groupId`, `subject`, `body`, `emailVarsJson`, `templateName`, `skipMissing` (bool) | `sentCount`, `failedCount`, `failedJson`, `sentAt` |
| GM_ScanSpreadsheet | `fileName`, `fileContentBase64` | `scanJson` (shape below) |

`membersJson` element: `{"email":"a@x.org","firstName":"Ana","lastName":"Diaz","fields":{"shift":"9 AM"}}`.

Sending: one email per active member via Office 365 Outlook "Send an email (V2)", as the signed-in user, plain-text-safe HTML (paragraphs from blank lines). Every send writes one GM_SendLog row.

## Spreadsheet scan result (`scanJson`, produced by the Office Script `ScanForEmails`)

```json
{
  "fileName": "Spring volunteers.xlsx",
  "sheetsScanned": 2,
  "emailColumn": { "sheet": "Sheet1", "header": "Contact Email" },
  "nameColumns": { "firstName": "First Name", "lastName": "Last Name" },
  "extraColumns": ["shift", "team"],
  "foundCount": 52,
  "duplicateCount": 3,
  "members": [ { "email": "ana@example.org", "firstName": "Ana", "lastName": "Diaz", "fields": { "shift": "9 AM" }, "sheet": "Sheet1", "row": 2 } ],
  "invalid": [ { "value": "maria.lopez@@example.org", "sheet": "Sheet1", "row": 14 } ]
}
```

- Scans every sheet and every used cell; does not require an Excel table.
- A cell may hold several addresses (split on `,` `;` whitespace and newlines).
- Header detection: the first row whose cells are mostly non-email text. Name columns matched by header (first/given/last/surname/full name/name). Extra columns = other headers on the same row as the email column, snake_cased.
- Invalid = looks like an attempted email (contains `@` or `(at)`) but fails validation.

## Adaptive Cards (schema 1.5, templating with `${...}`)

| File | Shown when | Submit actions (`data.action`) |
| --- | --- | --- |
| `cards/group-picker.json` | User wants to send but no group is clear | `pickGroup` (`groupId`), `viewMembers` |
| `cards/group-list.json` | "What groups do I have?" | `viewMembers`, `sendToGroup` |
| `cards/import-summary.json` | After a spreadsheet scan | `createGroup` (`groupName`), `addToGroup` (`groupId`), `reviewList`, `cancel` |
| `cards/preview.json` | Before every send | `send`, `edit`, `cancel` |
| `cards/missing-variables.json` | Preview found missing per-person values or unset per-email vars | `sendSkipping`, `fillValues` (inputs per var), `cancel` |
| `cards/sent.json` | After a send | `startOver` |

Cards hold layout only. The agent supplies data. Wording on buttons is fixed.

## Agent rules (non-negotiable)

1. Never send without showing `preview.json` and receiving `send` from that card.
2. Never invent recipients; only groups from GM_Groups.
3. The AI may write and edit email text; it may not change card layout or skip steps.
4. If a group name is ambiguous, show `group-picker.json`.
