# Topics

One file per topic. Each file has:

1. **Trigger description**, pasted into the topic's trigger ("The agent chooses" > Description). Generative orchestration reads this to decide when to run the topic.
2. **Inputs and outputs**, the topic variables that orchestration fills in from what the person said, or that another topic passes in on redirect.
3. **Build recipe**, a numbered, node-by-node list to build in the visual canvas.
4. **YAML (starting point)** for the code editor (topic > `...` > **Open code editor**). This is a starting point, not a tested export. Paste it, then check every node on the canvas. Flow IDs, topic schema names and the AI prompt node can't be known ahead of time, so they're marked `<<REPLACE ...>>`, and nodes I'm not sure of are noted in comments.

| File | Topic name in Copilot Studio | Started by | Purpose |
| --- | --- | --- | --- |
| [ConversationStart.md](ConversationStart.md) | Conversation Start (system), Greeting | System / orchestration | Hello and what I can do |
| [SendToGroup.md](SendToGroup.md) | Send to a group | Orchestration, group-list card | Work out group and content, build the draft |
| [EditDraft.md](EditDraft.md) | Edit the draft email | Orchestration | Typed edits ("make it shorter") while a draft exists |
| [PreviewAndSend.md](PreviewAndSend.md) | GM Preview and send | Redirect only | Missing-details card, preview card, the only send, sent card |
| [ResolveGroup.md](ResolveGroup.md) | GM Resolve group | Redirect only | Turns "the volunteers" into one group ID, or shows the picker |
| [ImportSpreadsheet.md](ImportSpreadsheet.md) | Import a spreadsheet | Orchestration | Scan, import summary card, create or add |
| [ManageGroups.md](ManageGroups.md) | Manage groups | Orchestration, group cards | List, view, add, remove, rename |
| [ListTemplates.md](ListTemplates.md) | List templates | Orchestration | List or show saved templates |

Build them in this order: ResolveGroup, PreviewAndSend, SendToGroup, EditDraft, ManageGroups, ImportSpreadsheet, ListTemplates, ConversationStart. The first two are used by the others.

---

## Shared conventions

### Card submit handling

Every **Ask with adaptive card** node:

- Uses the card from `cards/`. Because Copilot Studio doesn't apply `${...}` templating, use the **Power Fx version** of the card from `cards/powerfx/<card>.fx` (Edit adaptive card > switch the editor to **Formula** > paste). Each `.fx` file's header comment lists the topic variables it reads. Name your topic variables exactly as listed there. The names used in these recipes are the same as the keys in `cards/samples/*.data.json` (for example `Topic.groupName`, `Topic.groups`, `Topic.recipientCount`).
- If a `.fx` file doesn't exist yet for a card, convert it yourself: paste the JSON, switch to Formula (Copilot Studio converts it to a record), then replace each `${field}` with `Topic.field`, each `$when` with `isVisible: <condition>`, and each `$data` repeat with `ForAll(Topic.list, { ...item using ThisRecord.field... })`.
- **Outputs** (node > Edit schema / Outputs): always declare `action` (String). Also declare the input IDs the card has, for example `groupId` (String) or `groupName` (String). Choice-set values always arrive as text, so convert with `Value(Topic.groupId)` before passing to a flow.
- Is followed directly by a **Condition** node that branches on `Topic.<x>Action = "<action>"` with one branch per submit action from the contract, plus an **All other conditions** branch that says "Sorry, I didn't catch that." and goes back to the card node.

Name the output variable after the card so values don't collide: `Topic.pickerAction`, `Topic.previewAction`, `Topic.missingAction`, `Topic.importAction`, `Topic.listAction`, `Topic.sentAction`.

### Typed messages while a card is waiting

On each **Ask with adaptive card** node, set **Properties > Allow switching to another topic** (interruptions) to **on**. That way "make it shorter" typed under the preview card goes to *Edit the draft email*, and "cancel" goes to the cancel handling. Because the draft lives in global variables, nothing is lost.

### Cancel

Every card's `cancel` branch, and anywhere the person types cancel, ends the same way:

1. **Set variable** `Global.GM_DraftActive` = `false` (send-related topics only).
2. **Message**: `Okay, nothing was sent.` (or `Okay, nothing was changed.` in group topics).
3. **End all topics**.

Also edit the **system topic "End of Conversation"** or add the phrase list to an existing cancel topic if your template has one. The built-in **Reset Conversation** / **Start Over** system topics also clear globals, which is fine.

### Parsing flow outputs

Flows return JSON as text. Turn it into a table with a **Parse value** node (Variable management > Parse value). Give it the sample from the contract, or use **Edit schema** with the types shown in each recipe. Parse value gives typed tables, which `Filter`, `CountRows` and the Power Fx cards need.

Objects with keys that vary (a member's `fields`) can't be typed. Keep them as JSON text and pass the text straight on to the next flow.

### Global variables

Create these once. In any topic, add a **Set variable** node, choose **Create new**, name it, then in the variable's properties set **Usage = Global (any topic can access)**.

| Variable | Type | Set in | Read in |
| --- | --- | --- | --- |
| `Global.GM_DraftActive` | Boolean | SendToGroup (true), PreviewAndSend (false after send or cancel) | EditDraft, PreviewAndSend |
| `Global.GM_GroupId` | Number | SendToGroup, EditDraft (group change) | PreviewAndSend |
| `Global.GM_GroupName` | String | same | PreviewAndSend, cards |
| `Global.GM_Subject` | String | SendToGroup, EditDraft, PreviewAndSend (edit) | PreviewAndSend |
| `Global.GM_Body` | String | same | PreviewAndSend |
| `Global.GM_TemplateName` | String | SendToGroup (blank if written in chat) | PreviewAndSend (`templateName` input of GM_SendToGroup, preview card) |
| `Global.GM_EmailVarsJson` | String | SendToGroup (starts `{}`), PreviewAndSend (fill values), EditDraft | PreviewAndSend |
| `Global.GM_SkipMissing` | Boolean | SendToGroup (false), PreviewAndSend (true on `sendSkipping`) | PreviewAndSend |

### Merging one-off values into `Global.GM_EmailVarsJson`

Power Fx can't loop over the keys of a JSON object, so values are merged as text. Later keys win. **This needs the flows to treat a repeated key as "last one wins" and an empty string as "not provided".** See the open questions in the final report.

```
// Merge JSON object text B into JSON object text A (both are "{...}")
If(
    Trim(A) = "{}" || IsBlank(A), B,
    Trim(B) = "{}" || IsBlank(B), A,
    Left(Trim(A), Len(Trim(A)) - 1) & "," & Mid(Trim(B), 2)
)
```

### Group matching (used by ResolveGroup)

```
// Normalise what the person typed: "the Spring volunteers group" -> "spring volunteers"
Topic.wanted =
  Trim(
    Substitute(Substitute(Substitute(
      " " & Lower(Trim(Topic.GroupName)) & " ",
      " the ", " "), " group ", " "), " list ", " ")
  )
```

Exact match first, then "contains either way". Only exactly one match counts as certain.
