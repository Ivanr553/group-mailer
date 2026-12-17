# Connecting AI agents to Group Mailer

AI apps can use Group Mailer's groups, templates and sending through a local
**MCP server** (for apps that support MCP) or a **command line** (for agents
that can only run shell commands). Both run on your computer, use the same
data folder as the app, and follow the same safety rules. Nothing runs in the
background: the AI app starts Group Mailer's MCP server when it needs it and
stops it afterwards. The Group Mailer window doesn't need to be open.

Also give your agent the skill file, [`SKILL.md`](SKILL.md): it teaches the
flow (find the group, draft, preview, get your approval, send). Apps with
skills support (Claude Desktop, Claude Code) can load it as a skill; for
others, paste it into the system prompt or project instructions.

## What to run

| Where | MCP server | Command line |
| --- | --- | --- |
| Windows, installed app | `GroupMailerAgent.exe mcp` | `GroupMailerAgent.exe cli <command>` |
| From source (Mac or Windows) | `groupmailer mcp` | `groupmailer cli <command>` |
| From source, without the entry point | `python -m groupmailer.agent.mcp_server` | `python -m groupmailer.agent.cli <command>` |

`GroupMailerAgent.exe` is the console build of Group Mailer meant for AI
apps. The Group Mailer installer (`GroupMailer-Setup.exe`) puts it next to the
app, at `%LOCALAPPDATA%\Programs\Group Mailer\GroupMailerAgent.exe`, that is
`C:\Users\<you>\AppData\Local\Programs\Group Mailer\GroupMailerAgent.exe`
(see [windows-install.md](../windows-install.md#for-ai-tools-optional)).
Run with no arguments, it starts the MCP server, same as `mcp`. (The normal `GroupMailer.exe` is a
windowed app without a console, so AI apps may not be able to talk to it.)
From source, `groupmailer` lives in the virtual environment, for example
`/Users/you/Projects/group-mailer/.venv/bin/groupmailer` on a Mac or
`C:\path\to\group-mailer\.venv\Scripts\groupmailer.exe` on Windows. Use full
paths in the configs below: AI apps don't see your shell's PATH.

The examples assume Group Mailer is installed in the usual place on Windows
(replace `<you>` with your Windows user name; AI apps don't expand
`%LOCALAPPDATA%`) and the repo is at `/Users/you/Projects/group-mailer` on a Mac. Change them to
match your computer.

## Claude Desktop

Settings > Developer > Edit Config opens `claude_desktop_config.json`:

- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Mac: `~/Library/Application Support/Claude/claude_desktop_config.json`

Windows:

```json
{
  "mcpServers": {
    "group-mailer": {
      "command": "C:\\Users\\<you>\\AppData\\Local\\Programs\\Group Mailer\\GroupMailerAgent.exe",
      "args": ["mcp"]
    }
  }
}
```

Mac (from source):

```json
{
  "mcpServers": {
    "group-mailer": {
      "command": "/Users/you/Projects/group-mailer/.venv/bin/groupmailer",
      "args": ["mcp"]
    }
  }
}
```

Quit Claude Desktop completely and reopen it. "group-mailer" then appears in
the tools menu. If a server is already in the file, add `"group-mailer"`
inside the existing `"mcpServers"` object.

## LM Studio

Program tab (right sidebar) > Install > Edit `mcp.json` (stored at
`~/.lmstudio/mcp.json`, on Windows `%USERPROFILE%\.lmstudio\mcp.json`). It
uses the same format as Claude Desktop:

```json
{
  "mcpServers": {
    "group-mailer": {
      "command": "C:\\Users\\<you>\\AppData\\Local\\Programs\\Group Mailer\\GroupMailerAgent.exe",
      "args": ["mcp"]
    }
  }
}
```

Use a model that is good at tool calling, and leave LM Studio's tool-call
confirmation on, so you see each call (especially `send_email`) before it
runs.

## VS Code (GitHub Copilot agent mode)

Create `.vscode/mcp.json` in your workspace (or run "MCP: Add Server" from the
Command Palette):

```json
{
  "servers": {
    "group-mailer": {
      "type": "stdio",
      "command": "C:\\Users\\<you>\\AppData\\Local\\Programs\\Group Mailer\\GroupMailerAgent.exe",
      "args": ["mcp"]
    }
  }
}
```

On a Mac, use `"command": "/Users/you/Projects/group-mailer/.venv/bin/groupmailer"`.
Start the server from the CodeLens above the entry, then use Copilot Chat in
Agent mode.

## Any other MCP client

Group Mailer is a standard **stdio** MCP server:

- command: the full path to `GroupMailerAgent.exe` (or `groupmailer`),
- arguments: `mcp`,
- no environment variables, ports or API keys needed.

It speaks MCP over stdin/stdout and writes logs only to stderr. Tools:
`list_groups`, `get_group`, `create_group`, `add_members`, `remove_members`,
`list_templates`, `get_template`, `save_template`, `scan_spreadsheet`,
`preview_email`, `send_email`, `list_history`.

## Agents without MCP: the command line

Any agent that can run shell commands can use the same operations:

```
groupmailer cli list-groups --json
groupmailer cli get-group spring-volunteers-k3x9qa --json
groupmailer cli preview spring-volunteers-k3x9qa --subject "Shift on {{event_date}}" --body-file body.txt --var event_date="May 3" --json
groupmailer cli send spring-volunteers-k3x9qa --preview-id pv_1a2b3c4d5e6f --subject "Shift on {{event_date}}" --body-file body.txt --var event_date="May 3" --confirm --json
groupmailer cli list-history --json
```

(On Windows with the downloaded app, replace `groupmailer` with the full path
to `GroupMailerAgent.exe`.) Run `groupmailer cli --help` or
`groupmailer cli <command> --help` for every option. People can be given with
`--members-json '[...]'` or `--members-file people.json`; the saved output of
`scan-spreadsheet --json` works as a members file.

- Without `--json`, output is plain text for people to read.
- With `--json`: `{"ok": true, "data": ...}` or
  `{"ok": false, "error": {"type": "...", "message": "..."}}`.
- Exit codes: `0` success, `1` a problem with the input or a refused send
  (the message says what to do), `2` an unexpected error.

## Safety rules (enforced by Group Mailer, not just the skill)

- **Preview first, then your approval.** `send_email` (CLI `send`) only works
  with a preview id from `preview_email` (CLI `preview`) for exactly the same
  group, subject, body, variables and skip-missing choice, created in the last
  15 minutes, used once, and with `confirm` set. If the group's members, the
  sending mode or the signature changed since the preview, the send is
  refused too. Your agent should show you each preview and send only after
  you say yes.
- **Only saved groups.** There's no way to send to an address that isn't in a
  saved group.
- **Agents can't change settings.** There's no tool or command to change the
  sending mode, the data folder or the signature. Do that in the app.
- **Everything is logged.** Sends made through MCP or the command line show
  in History as sent by "<computer name> via agent".

These rules keep a well-meaning AI from sending the wrong thing. They are not
a lock against software that can already do anything on your computer, so
only connect AI apps you trust, and keep their tool confirmations on.

## Practice mode

New installs start in **Practice mode**: emails are saved as `.eml` files in
`GroupMailer\outbox\<send id>\` and nobody receives anything. Every preview
and send result tells the agent which mode is active (`practiceMode`,
`modeDescription`), and the skill tells it to say so. Try the whole flow with
an agent in Practice mode first. To send for real, open Group Mailer >
Settings > Sending and choose "Outlook on this PC"; agents can't switch it.

## Troubleshooting

- **The AI app says the server failed to start:** check the path in the
  config (double backslashes in JSON on Windows), then run the same command in
  a terminal: `& "$env:LOCALAPPDATA\Programs\Group Mailer\GroupMailerAgent.exe" mcp`
  in PowerShell should wait silently for input
  (Ctrl+C to stop). Errors appear on screen.
- **Windows blocks it from the OneDrive folder** ("access denied", or
  "Unauthorized changes blocked" naming `GroupMailerAgent.exe`): allow it
  through ransomware protection, see
  [windows-install.md](../windows-install.md#if-windows-blocks-group-mailer-from-saving-to-onedrive).
- **"That group couldn't be found":** the AI app may be using another data
  folder. Group Mailer uses the folder chosen in the app's Settings on this
  computer (by default your OneDrive `GroupMailer` folder).
- For testing, `GROUPMAILER_DATA_FOLDER` and `GROUPMAILER_CONFIG_DIR`
  environment variables point the agent server at another data folder and
  settings folder.
