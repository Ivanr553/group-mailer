// Group Mailer: preview card as a Copilot Studio Power Fx formula.
// Paste into an "Ask with adaptive card" node -> Edit adaptive card -> switch the editor to "Formula".
// Same layout and wording as cards/preview.json; the ${...} template bindings are replaced by topic variables.
//
// Topic variables this expects (set them from the GM_PreviewEmail flow outputs and the conversation):
//   Topic.groupName       Text     e.g. "Spring Volunteers"
//   Topic.recipientCount  Number   GM_PreviewEmail.recipientCount
//   Topic.templateName    Text     blank when the email was written in the chat (hides the Template row)
//   Topic.sampleName      Text     GM_PreviewEmail.sampleName
//   Topic.sampleSubject   Text     GM_PreviewEmail.sampleSubject
//   Topic.sampleBody      Text     GM_PreviewEmail.sampleBody
//   Topic.personalized    Boolean  false when the email has no {{first_name}}; blank counts as true
//
// Node output: "action" (send | edit | cancel). Rule 1: only call GM_SendToGroup when action = "send".
{
    type: "AdaptiveCard",
    '$schema': "http://adaptivecards.io/schemas/adaptive-card.json",
    version: "1.5",
    body: [
        {
            type: "TextBlock",
            text: "Ready to send",
            size: "Large",
            weight: "Bolder",
            wrap: true
        },
        {
            type: "FactSet",
            spacing: "Medium",
            // Filter drops the Template row when templateName is blank (same as $when in preview.json).
            facts: Filter(
                Table(
                    {
                        title: "To",
                        value: Topic.groupName & " (" & Text(Topic.recipientCount) & If(Topic.recipientCount = 1, " person)", " people)")
                    },
                    {
                        title: "Template",
                        value: Topic.templateName
                    },
                    {
                        title: "Subject",
                        value: Topic.sampleSubject
                    }
                ),
                !IsBlank(value)
            )
        },
        {
            type: "TextBlock",
            text: "What " & Topic.sampleName & " will see:",
            isVisible: !IsBlank(Topic.sampleName),
            isSubtle: true,
            size: "Small",
            wrap: true,
            spacing: "Medium"
        },
        {
            type: "Container",
            style: "emphasis",
            spacing: "Small",
            items: [
                {
                    type: "TextBlock",
                    text: Topic.sampleBody,
                    wrap: true
                }
            ]
        },
        {
            type: "TextBlock",
            text: If(Topic.personalized = false, "", "Each person sees their own first name. ") &
                  "Emails go out one at a time from your Outlook mailbox.",
            isSubtle: true,
            size: "Small",
            wrap: true,
            spacing: "Medium"
        }
    ],
    actions: [
        {
            type: "Action.Submit",
            id: "send",
            title: "Send to " & Text(Topic.recipientCount) & If(Topic.recipientCount = 1, " person", " people"),
            style: "positive",
            data: { action: "send" }
        },
        {
            type: "Action.Submit",
            id: "edit",
            title: "Edit",
            data: { action: "edit" }
        },
        {
            type: "Action.Submit",
            id: "cancel",
            title: "Cancel",
            data: { action: "cancel" }
        }
    ]
}
