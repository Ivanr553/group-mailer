# Group Mailer

A Microsoft 365 Copilot agent that lets non-technical users build email groups (including from Excel files), write or pick an email, preview it, and send it to a group from their own Outlook mailbox.

Requirements and design live in the shared doc. This repo holds everything that gets pasted or imported into Microsoft 365.

## Layout

| Folder | What goes there |
| --- | --- |
| `sharepoint/` | Script that creates the Groups, Members, Templates and Send log lists |
| `flows/` | Power Automate flow recipes (the actions the agent calls) |
| `office-scripts/` | Office Script that scans a spreadsheet for email addresses |
| `cards/` | Adaptive Card templates (group picker, import summary, preview, sent) |
| `agent/` | Copilot Studio agent instructions and topic definitions |
| `docs/` | Build plan, test checklist, notes |

## Build order

0. Check access: Copilot Studio, Power Automate, SharePoint
1. SharePoint lists
2. Power Automate flows
3. Copilot Studio agent, topics and cards
4. Test and pilot with 2-3 users
5. Roll out (IT approval)
