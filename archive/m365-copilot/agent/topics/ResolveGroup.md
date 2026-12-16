# Topic: GM Resolve group (child topic)

Turns whatever the person called the group ("the volunteers", "board", blank) into exactly one group from `GM_Groups`, or shows `group-picker` (rule 4). Used by Send to a group, Edit the draft email and Manage groups. Never started by orchestration.

## Trigger

- Trigger type: **It's redirected to** (no description, so orchestration never picks it).
  - If your Copilot Studio version doesn't offer "It's redirected to", use "The agent chooses" with the description `Internal helper. Never select this topic directly.` and add a Condition at the top that ends the topic if `IsBlank(Topic.Purpose)`.

## Inputs (Topic details > Inputs) and outputs (Topic details > Outputs)

| Variable | Direction | Type | Description |
| --- | --- | --- | --- |
| `Topic.GroupName` | input | String | Words the person used for the group. May be blank. |
| `Topic.PresetGroupId` | input | Number | A group ID already chosen on a card. Blank if none. |
| `Topic.Purpose` | input | String | `email` or `manage`. Changes the picker message only. |
| `Topic.ResolvedGroupId` | output | Number | The chosen group, blank if none |
| `Topic.ResolvedGroupName` | output | String | Its name |
| `Topic.Resolved` | output | Boolean | `true` if a group was chosen |

## Build recipe

1. **Set variable** `Topic.Resolved` = `false`.
2. **Call an action** (Add a tool > Flow) `GM_ListGroups`. No inputs. Output `groupsJson` → `Topic.groupsJson`.
3. **Parse value** `Topic.groupsJson` → new variable `Topic.allGroups`. Schema: Table of record `{ id: Number, name: String, memberCount: Number, visibility: String }`. You can use **From sample data** with the contract example.
4. **Condition** `CountRows(Topic.allGroups) = 0`:
   - **Message**: `You don't have any groups yet. Attach a spreadsheet and say "make a group from this" and I'll make one.`
   - **End current topic**. `Topic.Resolved` stays false.
5. **Condition** `!IsBlank(Topic.PresetGroupId) && !IsBlank(LookUp(Topic.allGroups, id = Topic.PresetGroupId))`:
   - **Set variable** `Topic.ResolvedGroupId` = `Topic.PresetGroupId`
   - **Set variable** `Topic.ResolvedGroupName` = `LookUp(Topic.allGroups, id = Topic.PresetGroupId).name`
   - **Set variable** `Topic.Resolved` = `true`
   - **End current topic**
6. **Set variable** `Topic.wanted` (String):
   ```
   Trim(Substitute(Substitute(Substitute(" " & Lower(Trim(Topic.GroupName)) & " ", " the ", " "), " group ", " "), " list ", " "))
   ```
7. **Set variable** `Topic.matches` (Table):
   ```
   If(
     IsBlank(Topic.wanted), Topic.allGroups,
     CountRows(Filter(Topic.allGroups, Lower(name) = Topic.wanted)) > 0,
       Filter(Topic.allGroups, Lower(name) = Topic.wanted),
     Filter(Topic.allGroups, Topic.wanted in Lower(name) || Lower(name) in Topic.wanted)
   )
   ```
8. **Condition** `!IsBlank(Topic.wanted) && CountRows(Topic.matches) = 1`. This is the only automatic pick, with exactly one match:
   - Set `Topic.ResolvedGroupId` = `First(Topic.matches).id`, `Topic.ResolvedGroupName` = `First(Topic.matches).name`, `Topic.Resolved` = `true`
   - **End current topic**
9. Otherwise, get ready for the picker (rule 4):
   - **Set variable** `Topic.groups` = `If(CountRows(Topic.matches) > 1, Topic.matches, Topic.allGroups)`. The card reads `Topic.groups`.
   - **Set variable** `Topic.message`:
     ```
     If(
       IsBlank(Topic.wanted), "",
       CountRows(Topic.matches) > 1,
         "You have " & Text(CountRows(Topic.matches)) & " groups that match """ & Topic.GroupName & """. Which one " & If(Topic.Purpose = "email", "should get this email?", "do you mean?"),
       "I couldn't find a group called """ & Topic.GroupName & """. Pick one of your groups."
     )
     ```
     (Blank message means the card shows its default "Pick the group you want to email.")
10. **Ask with adaptive card** using `cards/powerfx/group-picker.fx`, or `cards/group-picker.json` converted as described in [README](README.md#card-submit-handling). Outputs: `action` → `Topic.pickerAction`, `groupId` → `Topic.pickedGroupId` (String). Allow interruptions: on.
11. **Condition** on `Topic.pickerAction`:
    - **= "pickGroup"**:
      - Set `Topic.ResolvedGroupId` = `Value(Topic.pickedGroupId)`
      - Set `Topic.ResolvedGroupName` = `LookUp(Topic.allGroups, id = Value(Topic.pickedGroupId)).name`
      - Set `Topic.Resolved` = `true`
      - **End current topic**
    - **= "viewMembers"**:
      - **Call an action** `GM_GetGroupMembers`, input `groupId` = `Value(Topic.pickedGroupId)`. Outputs `membersJson` → `Topic.membersJson`, `memberCount` → `Topic.memberCount`.
      - **Parse value** `Topic.membersJson` → `Topic.members`, schema Table `{ email: String, firstName: String, lastName: String }`. Leave `fields` out of the schema. If Parse value refuses unknown properties in your version, add `fields` as type Any / untyped.
      - **Message** (formula, the same member list used everywhere):
        ```
        "**" & LookUp(Topic.allGroups, id = Value(Topic.pickedGroupId)).name & "** has " & Text(Topic.memberCount) & If(Topic.memberCount = 1, " person", " people") & ":" & Char(10) & Char(10) &
        Concat(FirstN(Topic.members, 25), "- " & If(IsBlank(Trim(firstName & " " & lastName)), email, Trim(firstName & " " & lastName) & " (" & email & ")"), Char(10)) &
        If(Topic.memberCount > 25, Char(10) & Char(10) & "...and " & Text(Topic.memberCount - 25) & " more.", "")
        ```
      - **Go to step** 10 (redirect to the card node).
    - **All other conditions**: Message `Please use the buttons on the card, or type "cancel".` then go to step 10.

## YAML (starting point, verify by pasting into the code editor)

Things I'm not sure of: the exact `ParseValue` schema syntax, the `OnRedirect` trigger kind name, and whether `card:` accepts a multi-line Power Fx formula as written. Flow IDs must be replaced. The fastest way to get the real flow ID is to add the flow once in the canvas, then open the code editor and copy the `flowId`.

```yaml
kind: AdaptiveDialog
beginDialog:
  kind: OnRedirect
  id: main
  actions:
    - kind: SetVariable
      id: setResolvedFalse
      variable: Topic.Resolved
      value: false

    - kind: InvokeFlowAction
      id: callListGroups
      output:
        binding:
          groupsJson: Topic.groupsJson
      flowId: <<REPLACE: GM_ListGroups flow id>>

    - kind: ParseValue
      id: parseGroups
      variable: Topic.allGroups
      valueType:
        kind: Table
        properties:
          id: Number
          name: String
          memberCount: Number
          visibility: String
      value: =Topic.groupsJson

    - kind: ConditionGroup
      id: noGroups
      conditions:
        - id: noGroupsYes
          condition: =CountRows(Topic.allGroups) = 0
          actions:
            - kind: SendActivity
              id: msgNoGroups
              activity: You don't have any groups yet. Attach a spreadsheet and say "make a group from this" and I'll make one.
            - kind: EndDialog
              id: endNoGroups

    - kind: ConditionGroup
      id: presetCheck
      conditions:
        - id: presetYes
          condition: =!IsBlank(Topic.PresetGroupId) && !IsBlank(LookUp(Topic.allGroups, id = Topic.PresetGroupId))
          actions:
            - kind: SetVariable
              id: setPresetId
              variable: Topic.ResolvedGroupId
              value: =Topic.PresetGroupId
            - kind: SetVariable
              id: setPresetName
              variable: Topic.ResolvedGroupName
              value: =LookUp(Topic.allGroups, id = Topic.PresetGroupId).name
            - kind: SetVariable
              id: setPresetResolved
              variable: Topic.Resolved
              value: true
            - kind: EndDialog
              id: endPreset

    - kind: SetVariable
      id: setWanted
      variable: Topic.wanted
      value: =Trim(Substitute(Substitute(Substitute(" " & Lower(Trim(Topic.GroupName)) & " ", " the ", " "), " group ", " "), " list ", " "))

    - kind: SetVariable
      id: setMatches
      variable: Topic.matches
      value: |-
        =If(
          IsBlank(Topic.wanted), Topic.allGroups,
          CountRows(Filter(Topic.allGroups, Lower(name) = Topic.wanted)) > 0,
            Filter(Topic.allGroups, Lower(name) = Topic.wanted),
          Filter(Topic.allGroups, Topic.wanted in Lower(name) || Lower(name) in Topic.wanted)
        )

    - kind: ConditionGroup
      id: singleMatch
      conditions:
        - id: singleMatchYes
          condition: =!IsBlank(Topic.wanted) && CountRows(Topic.matches) = 1
          actions:
            - kind: SetVariable
              id: setMatchId
              variable: Topic.ResolvedGroupId
              value: =First(Topic.matches).id
            - kind: SetVariable
              id: setMatchName
              variable: Topic.ResolvedGroupName
              value: =First(Topic.matches).name
            - kind: SetVariable
              id: setMatchResolved
              variable: Topic.Resolved
              value: true
            - kind: EndDialog
              id: endMatch

    - kind: SetVariable
      id: setPickerGroups
      variable: Topic.groups
      value: =If(CountRows(Topic.matches) > 1, Topic.matches, Topic.allGroups)

    - kind: SetVariable
      id: setPickerMessage
      variable: Topic.message
      value: |-
        =If(
          IsBlank(Topic.wanted), "",
          CountRows(Topic.matches) > 1,
            "You have " & Text(CountRows(Topic.matches)) & " groups that match """ & Topic.GroupName & """. Which one " & If(Topic.Purpose = "email", "should get this email?", "do you mean?"),
          "I couldn't find a group called """ & Topic.GroupName & """. Pick one of your groups."
        )

    - kind: AdaptiveCardPrompt
      id: askPicker
      # Paste the contents of cards/powerfx/group-picker.fx after "=" (or use the canvas: Edit adaptive card > Formula)
      card: =<<REPLACE: group-picker Power Fx record>>
      output:
        binding:
          action: Topic.pickerAction
          groupId: Topic.pickedGroupId
      outputType:
        properties:
          action: String
          groupId: String

    - kind: ConditionGroup
      id: pickerBranch
      conditions:
        - id: onPick
          condition: =Topic.pickerAction = "pickGroup"
          actions:
            - kind: SetVariable
              id: setPickedId
              variable: Topic.ResolvedGroupId
              value: =Value(Topic.pickedGroupId)
            - kind: SetVariable
              id: setPickedName
              variable: Topic.ResolvedGroupName
              value: =LookUp(Topic.allGroups, id = Value(Topic.pickedGroupId)).name
            - kind: SetVariable
              id: setPickedResolved
              variable: Topic.Resolved
              value: true
            - kind: EndDialog
              id: endPicked
        - id: onViewMembers
          condition: =Topic.pickerAction = "viewMembers"
          actions:
            - kind: InvokeFlowAction
              id: callGetMembers
              input:
                binding:
                  groupId: =Value(Topic.pickedGroupId)
              output:
                binding:
                  membersJson: Topic.membersJson
                  memberCount: Topic.memberCount
              flowId: <<REPLACE: GM_GetGroupMembers flow id>>
            - kind: ParseValue
              id: parseMembers
              variable: Topic.members
              valueType:
                kind: Table
                properties:
                  email: String
                  firstName: String
                  lastName: String
              value: =Topic.membersJson
            - kind: SendActivity
              id: msgMembers
              activity: "{\"**\" & LookUp(Topic.allGroups, id = Value(Topic.pickedGroupId)).name & \"** has \" & Text(Topic.memberCount) & If(Topic.memberCount = 1, \" person\", \" people\") & \":\" & Char(10) & Char(10) & Concat(FirstN(Topic.members, 25), \"- \" & If(IsBlank(Trim(firstName & \" \" & lastName)), email, Trim(firstName & \" \" & lastName) & \" (\" & email & \")\"), Char(10)) & If(Topic.memberCount > 25, Char(10) & Char(10) & \"...and \" & Text(Topic.memberCount - 25) & \" more.\", \"\")}"
            - kind: GotoAction
              id: backToPicker1
              actionId: askPicker
      elseActions:
        - kind: SendActivity
          id: msgUseButtons
          activity: Please use the buttons on the card, or type "cancel".
        - kind: GotoAction
          id: backToPicker2
          actionId: askPicker

inputType:
  properties:
    GroupName:
      displayName: GroupName
      type: String
    PresetGroupId:
      displayName: PresetGroupId
      type: Number
    Purpose:
      displayName: Purpose
      type: String

outputType:
  properties:
    ResolvedGroupId:
      displayName: ResolvedGroupId
      type: Number
    ResolvedGroupName:
      displayName: ResolvedGroupName
      type: String
    Resolved:
      displayName: Resolved
      type: Boolean
```

Note on the member-list message: in the canvas, it's easier to add a Message node, click **{x} > Formula** and paste the formula from step 11. The escaped one-liner above is how it tends to look in YAML. Check that it survived the paste.
