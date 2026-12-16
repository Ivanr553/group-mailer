# Cards

Adaptive Card templates for Group Mailer. Schema version 1.5 (what Teams and Microsoft 365 Copilot support). Each card is layout only: the agent supplies the data. Button wording is fixed (see `docs/contracts.md`, "Adaptive Cards").

| File | Shown when | Sample data |
| --- | --- | --- |
| `group-picker.json` | User wants to send but the group isn't clear | `samples/group-picker.data.json` |
| `group-list.json` | "What groups do I have?" | `samples/group-list.data.json` |
| `import-summary.json` | After a spreadsheet scan | `samples/import-summary.data.json` |
| `preview.json` | Before every send | `samples/preview.data.json` |
| `missing-variables.json` | Preview found missing per-person values or unset per-email variables | `samples/missing-variables.data.json` |
| `sent.json` | After a send | `samples/sent.data.json` |
| `powerfx/preview.fx` | Power Fx version of `preview.json` for Copilot Studio (worked example) | |

## Data naming

Flow outputs that are JSON strings get parsed, and the parsed value goes into the card data under the same name without the `Json` suffix: `groupsJson` becomes `groups`, `missingJson` becomes `missing`, `unresolvedEmailVarsJson` becomes `unresolvedEmailVars`, `failedJson` becomes `failed`. The scan result (`scanJson`) goes in as the root object. Plain outputs (`recipientCount`, `sentAt`, ...) keep their names. A few values come from the conversation, not a flow. They are marked "agent" below.

## The cards

### group-picker.json
Asks which group to use when the request is ambiguous (agent rule 4).

- Data: `groups` (GM_ListGroups, filtered to the candidates), optional `message` (agent, e.g. "You have two volunteer groups. Which one should get this email?"). If there is exactly one group it is preselected.
- Input: `groupId` (Input.ChoiceSet, radio buttons, required). Submitted as a string, e.g. `"4"`. Convert it with `Value()` before calling a flow.
- Actions: **Use this group**, which submits `{"action":"pickGroup","groupId":"4"}`. **See who's in it**, which submits `{"action":"viewMembers","groupId":"4"}`.

### group-list.json
Lists the user's groups, one block per group (repeated with `$data`). If there are no groups it shows a friendly empty state.

- Data: `groups` (GM_ListGroups).
- Inputs: none. Each group has its own buttons, with the group id in the submit data as a number.
- Actions per group: **Send an email**, which submits `{"action":"sendToGroup","groupId":4}`. **See members**, which submits `{"action":"viewMembers","groupId":4}`.

### import-summary.json
Shows what the spreadsheet scan found and creates the group.

- Data: the parsed `scanJson`, plus `suggestedGroupName` (agent, e.g. from the file name) and `groups` (GM_ListGroups, for "Add to existing group").
- What it shows: found count and column, duplicates removed (only when there are some), first-name column (or a note that there isn't one), other columns kept, and the yellow warning box listing invalid addresses with row numbers (only when `invalid` isn't empty). The people count on the buttons is `count(members)`. That is exactly who will be added (52 found − 3 duplicates − 2 invalid = 47 in the sample).
- Inputs: `groupName` (Input.Text, prefilled, required). `groupId` (Input.ChoiceSet inside the "Add to existing group" panel).
- Actions:
  - **Create group with 47 people** (primary) submits `{"action":"createGroup","groupName":"Spring Volunteers"}`.
  - **Add to existing group** opens a panel (Action.ShowCard) with a group dropdown and **Add 47 people**, which submits `{"action":"addToGroup","groupId":"1","groupName":"..."}`. Ignore `groupName` here. The panel is hidden when `groups` is empty.
  - **Review list** submits `{"action":"reviewList"}`.
  - **Cancel** submits `{"action":"cancel"}`.

### preview.json
The required check before every send (agent rule 1). Only call GM_SendToGroup after this card returns `send`.

- Data: `groupName` (agent), `recipientCount`, `sampleName`, `sampleSubject`, `sampleBody` (GM_PreviewEmail), `templateName` (agent; leave it blank for a free-written email and the Template row is hidden), optional `personalized` (agent; set it to `false` when the email doesn't use `{{first_name}}` to drop "Each person sees their own first name.").
- Inputs: none.
- Actions: **Send to 47 people** (positive) submits `{"action":"send"}`. **Edit** submits `{"action":"edit"}`. **Cancel** submits `{"action":"cancel"}`.
- The body is shown as a TextBlock. Separate paragraphs with blank lines (as the contract says). Some hosts join single line breaks.

### missing-variables.json
Shown instead of sending when GM_PreviewEmail reports gaps.

- Data: `missing` (from `missingJson`), `unresolvedEmailVars` (from `unresolvedEmailVarsJson`), plus `groupName` and `recipientCount` for context.
- Inputs, one per variable, created by repeating a container:
  - Each unset per-email variable gets a required text box `var_<name>`, e.g. `var_location`.
  - Each per-person variable that is blank for some members gets an optional text box `var_<name>`, e.g. `var_shift`: "Use this for them instead". The contract resolves per-person values before per-email ones, so the agent can put any value typed here into `emailVarsJson` as a fallback. Only the people who are missing it get it.
- Actions:
  - **Use these values** (primary) submits `{"action":"fillValues","var_location":"...","var_shift":"..."}`. Strip the `var_` prefix, merge the values into `emailVarsJson`, and preview again. A blank per-person box means "skip these people", so send with `skipMissing = true`.
  - **Send, skipping people with missing info** submits `{"action":"sendSkipping"}`. It shows only when nothing per-email is unset, because skipping can't fill in a per-email value and the contract forbids sending raw `{{...}}`.
  - **Cancel** submits `{"action":"cancel"}`.

### sent.json
Confirms the send.

- Data: `sentCount`, `failedCount`, `failed` (from `failedJson`, a list of email addresses), `sentAt` (GM_SendToGroup), `groupName` (agent), `fromAddress` (agent, e.g. `System.User.Email`; the From row is hidden when it's blank).
- What it shows: "Sent" in green, then rows Delivered, From and Time, a red box listing failures (only when `failedCount > 0`), and a note about Sent Items. Time uses the Adaptive Card `{{DATE()}}`/`{{TIME()}}` functions, so it shows in the viewer's own time zone. That needs `sentAt` in ISO 8601 UTC, e.g. `2026-12-16T15:42:00Z`.
- Action: **Start over** submits `{"action":"startOver"}`.

## Templating notes

- `$when` hides optional parts: the invalid box, the duplicates line, the Template row, the failure box, and the "skip" button when it doesn't apply.
- `$data` repeats rows: groups, invalid addresses, missing variables, failed recipients, group choices.
- Every Action.Submit also has an `id` equal to its action name, so hosts that only report `actionSubmitId` still work.
- **Review list** and **Cancel** use `associatedInputs: "none"`, so required fields don't block them.
- No images and no external URLs.

## Preview in the Adaptive Cards Designer

1. Open https://adaptivecards.io/designer.
2. Set the host app to **Microsoft Teams** (light and dark) and the version to **1.5**.
3. Paste the card file (e.g. `preview.json`) into **Card Payload Editor**.
4. Paste the matching `samples/preview.data.json` into **Sample Data Editor**. The designer expands the `${...}` bindings live.
5. Click **Preview mode** to try the buttons. The submit data appears in a pop-up.

To test the optional parts, edit the sample data. For example, set `"invalid": []` in the import summary or `"failedCount": 2` with two addresses in `failed` for the sent card.

## Use in Copilot Studio

Copilot Studio doesn't run the `${...}` template engine on cards in topics. The JSON files here are the design source and work as they are in the designer, in Bot Framework code and in Power Automate "Post card" actions (with the data merged in first). In Copilot Studio, dynamic cards are usually authored as a **Power Fx record**.

1. In the topic, add **Ask with adaptive card** (Add node, then Ask a question, then Ask with adaptive card).
2. Open the card editor and switch from JSON to **Formula**.
3. Paste the Power Fx version. `powerfx/preview.fx` is a worked example for the preview card.
4. The node outputs one variable per input `id` (e.g. `groupName`, `groupId`) and the submit data. Check the node's **Outputs** and add `action` (Text) if it isn't listed. Branch on `Topic.action` with a Condition node. Add `groupId` too for `group-list`, where it is in the submit data rather than an input.
5. Flow outputs that are JSON strings: parse them with `ParseJSON()` into a typed table first (e.g. `Set Topic.groups = ForAll(Table(ParseJSON(Topic.groupsJson)), {id: Value(ThisRecord.Value.id), name: Text(ThisRecord.Value.name), memberCount: Value(ThisRecord.Value.memberCount), visibility: Text(ThisRecord.Value.visibility)})`).

### Converting the other cards to Power Fx

The same pattern as `preview.fx`:

| Template feature | Power Fx equivalent |
| --- | --- |
| `"${name}"` | `Topic.name` |
| `"Send to ${n} people"` | `"Send to " & Text(Topic.n) & " people"` |
| `${if(a, 'x', 'y')}` | `If(a, "x", "y")` |
| `$when` on an element | `isVisible: <condition>` on that element |
| `$when` on a fact, choice or action | `Filter(Table(...), <condition>)` around the list, or leave it out with `If` |
| `$data` repeat (rows, choices) | `ForAll(Topic.groups, { type: "TextBlock", text: ThisRecord.name, ... })` |
| `count(x)` | `CountRows(Topic.x)` |
| `join(x, ', ')` | `Concat(Topic.x, Value, ", ")` |
| `"$schema"` key | `'$schema'` (quoted name) |

Card notes:

- **group-picker**: `choices: ForAll(Topic.groups, {title: name & " (" & Text(memberCount) & " people)", value: Text(id)})`.
- **group-list**: keep the heading and the empty state as fixed elements, then one wrapper `{ type: "Container", items: ForAll(Topic.groups, { type: "Container", separator: true, items: [ { type: "TextBlock", text: name, weight: "Bolder" }, ..., { type: "ActionSet", actions: [ { type: "Action.Submit", title: "Send an email", data: { action: "sendToGroup", groupId: id } }, { type: "Action.Submit", title: "See members", data: { action: "viewMembers", groupId: id } } ] } ] }) }`.
- **import-summary**: the invalid box is a Container with `isVisible: CountRows(Topic.scan.invalid) > 0` and `items` from `ForAll`. The ShowCard sub-card is a nested record under `card`.
- **missing-variables**: input ids are dynamic (`"var_" & Value`). Copilot Studio can't infer outputs for dynamic ids, so add them on the node's Outputs by hand, or read the raw submit as a record and pick fields by name. If the variables are known in advance (e.g. a template always uses `date` and `location`), fixed ids are simpler.
- **sent**: keep `{{DATE(...)}}`/`{{TIME(...)}}` as plain text built with `&`: `"{{DATE(" & Topic.sentAt & ", SHORT)}} at {{TIME(" & Topic.sentAt & ")}}"`.
