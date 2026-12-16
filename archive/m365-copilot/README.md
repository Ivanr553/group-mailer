# Archived: Microsoft 365 Copilot agent design

This was the first design (Copilot Studio agent + Power Automate + SharePoint + Office Scripts). It was dropped on 2026-12-16 because the users are on Microsoft 365 Family, a consumer plan that doesn't include Copilot Studio, SharePoint, Power Automate business connectors, or Office Scripts.

Kept as reference:
- `office-scripts/ScanForEmails.ts` + `test/`: the spreadsheet scanning logic and fixtures (10 passing tests). The desktop app ports this to Python.
- `cards/`: Adaptive Card designs and sample data. The desktop app's screens follow the same layout and wording.
- `sharepoint/`: list schemas; the data model carries over to local files.
- `agent/`: partial Copilot Studio instructions (stopped mid-write, incomplete).
- `flows/`: empty; the flows agent was stopped before writing.
- `contracts.md`: the original contract.
