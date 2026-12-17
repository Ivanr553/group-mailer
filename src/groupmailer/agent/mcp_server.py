"""Group Mailer as a local stdio MCP server (``groupmailer mcp``).

The AI app launches this as a child process and talks MCP over stdin/stdout,
so nothing but protocol messages may be written to stdout: all logging goes to
stderr. Built on the official ``mcp`` Python SDK. In mcp 2.x FastMCP was
renamed ``MCPServer`` (same decorator API).

There is intentionally no tool to change settings or the sending mode.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Callable
from typing import Annotated, Any

from pydantic import Field

from groupmailer.core import GroupMailerError

from .ops import AgentOps

logger = logging.getLogger("groupmailer.agent.mcp")

SERVER_NAME = "group-mailer"

INSTRUCTIONS = """\
Group Mailer manages the user's email groups and templates and sends templated
emails to a saved group. Rules you must follow:

1. Recipients come only from saved groups. Never invent, guess or add email
   addresses; only add people the user gave you (or that came from a
   spreadsheet they pointed you to).
2. Sending is always two steps: call preview_email, show the user the preview
   (group, number of people, subject, the sample email, anyone skipped, and the
   sending mode), and ask them to approve. Call send_email only after the user
   explicitly says to send that exact email. Any change means a new preview and
   a new approval.
3. The app may be in Practice mode, where emails are saved as files and nobody
   receives anything. Always tell the user which mode was used. You cannot
   change the mode; the user does that in the Group Mailer app's Settings.
4. Variables use {{name}}: first_name, last_name, email and the group's extra
   columns are filled per person; any other variable needs a value in
   email_vars. Never fill a person's missing details with made-up values.
"""

_GROUP_ID = Annotated[str, Field(description="The group's id (from list_groups), e.g. 'spring-volunteers-k3x9qa'.")]
_VERSION = Annotated[
    int | None,
    Field(
        description=(
            "Optional: the group's 'version' from get_group, to refuse the change if someone else "
            "edited the group meanwhile. Leave out to use the current version."
        )
    ),
]
_MEMBERS = Annotated[
    list[dict[str, Any] | str],
    Field(
        description=(
            "People to include. Each item is either an email address string or an object "
            '{"email": "...", "firstName": "...", "lastName": "...", "fields": {"shift": "9 AM"}}. '
            "Only email is required. 'fields' keys become per-person variables like {{shift}}. "
            "Members from scan_spreadsheet can be passed as-is. Only use addresses the user gave you."
        )
    ),
]
_SUBJECT = Annotated[str, Field(description="Email subject. May contain {{variables}}.")]
_BODY = Annotated[
    str,
    Field(
        description=(
            "Plain-text email body. Blank lines separate paragraphs. May contain {{variables}} such as "
            "{{first_name}}. The user's signature from Settings is appended automatically; don't add it."
        )
    ),
]
_EMAIL_VARS = Annotated[
    dict[str, str] | None,
    Field(
        description=(
            "Values for per-email variables (the same for every recipient), e.g. "
            '{"event_date": "May 3"}. Built-ins (first_name, last_name, email) and the group\'s '
            "extra columns are filled per person and don't go here."
        )
    ),
]
_SKIP_MISSING = Annotated[
    bool,
    Field(
        description=(
            "If true, people missing a per-person value (e.g. no first name for {{first_name}}) are "
            "left out instead of blocking the send. Only use when the user agrees to skip them."
        )
    ),
]


def _error_text(exc: GroupMailerError) -> str:
    return json.dumps({"error": {"type": type(exc).__name__, "message": exc.message}}, ensure_ascii=False)


def _call(fn: Callable[..., dict[str, Any]], *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Run an operation; turn errors into plain-language tool errors."""
    from mcp.server.mcpserver.exceptions import ToolError

    try:
        return fn(*args, **kwargs)
    except GroupMailerError as exc:
        logger.info("%s refused: %s", fn.__name__, exc.message)
        raise ToolError(_error_text(exc)) from None
    except Exception:  # noqa: BLE001
        logger.exception("Unexpected error in %s", fn.__name__)
        raise ToolError(
            json.dumps(
                {
                    "error": {
                        "type": "UnexpectedError",
                        "message": "Something went wrong inside Group Mailer. Please try again, "
                        "or do this in the Group Mailer app.",
                    }
                }
            )
        ) from None


def build_server(ops: AgentOps | None = None):  # -> MCPServer
    """Create the MCP server with all Group Mailer tools registered."""
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    ops = ops or AgentOps()
    server = MCPServer(SERVER_NAME, instructions=INSTRUCTIONS, log_level="WARNING")

    read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
    writes = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

    @server.tool(annotations=read_only)
    def list_groups() -> dict[str, Any]:
        """List the saved email groups: id, name, memberCount, updatedAt, updatedBy.

        Start here to find the group the user means. Emails can only be sent to a saved group."""
        return _call(ops.list_groups)

    @server.tool(annotations=read_only)
    def get_group(group_id: _GROUP_ID) -> dict[str, Any]:
        """Get one group with all its members (email, firstName, lastName, extra fields) and its version.

        Use it to check who is in a group and which per-person fields exist for {{variables}}."""
        return _call(ops.get_group, group_id)

    @server.tool(annotations=writes)
    def create_group(
        name: Annotated[str, Field(description="Name for the new group, e.g. 'Spring volunteers'. Must be unique.")],
        members: _MEMBERS,
    ) -> dict[str, Any]:
        """Create a new saved group from people the user provided (directly, or via scan_spreadsheet).

        Duplicate addresses are merged. If any address is invalid nothing is saved and the error lists
        them; ask the user how to fix them. Never invent or guess addresses. Confirm the name and the
        number of people with the user before creating."""
        return _call(ops.create_group, name, members)

    @server.tool(annotations=writes)
    def add_members(group_id: _GROUP_ID, members: _MEMBERS, version: _VERSION = None) -> dict[str, Any]:
        """Add people to an existing group. People already in it are left as they are.

        Returns the updated group, addedCount, alreadyPresentCount, and invalid addresses that were not
        added. Only add addresses the user gave you."""
        return _call(ops.add_members, group_id, members, version)

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False))
    def remove_members(
        group_id: _GROUP_ID,
        emails: Annotated[list[str], Field(description="Email addresses to remove from the group.")],
        version: _VERSION = None,
    ) -> dict[str, Any]:
        """Remove people from a group by email address. Confirm with the user first.

        Returns the updated group, removedCount and notFound (addresses that weren't in the group)."""
        return _call(ops.remove_members, group_id, emails, version)

    @server.tool(annotations=read_only)
    def list_templates() -> dict[str, Any]:
        """List saved email templates: id, name, subject, the {{variables}} they use, updatedAt."""
        return _call(ops.list_templates)

    @server.tool(annotations=read_only)
    def get_template(
        template_id: Annotated[str, Field(description="The template's id (from list_templates).")],
    ) -> dict[str, Any]:
        """Get a template's full subject and body, its variables and version.

        To send it, pass its subject and body to preview_email (filling per-email variables in
        email_vars) and use its name as template_name in send_email."""
        return _call(ops.get_template, template_id)

    @server.tool(annotations=writes)
    def save_template(
        name: Annotated[str, Field(description="Template name, unique among templates.")],
        subject: _SUBJECT,
        body: _BODY,
        template_id: Annotated[
            str | None, Field(description="Leave out to create a new template; give an id to update that one.")
        ] = None,
        version: Annotated[
            int | None,
            Field(description="Optional, when updating: the version from get_template, to avoid overwriting edits."),
        ] = None,
    ) -> dict[str, Any]:
        """Create a new template, or update an existing one (pass template_id). Saving never sends anything.

        Ask the user before overwriting an existing template."""
        return _call(ops.save_template, name, subject, body, template_id, version)

    @server.tool(annotations=read_only)
    def scan_spreadsheet(
        path: Annotated[
            str, Field(description="Full path to an .xlsx, .xlsm or .csv file on this computer that the user named.")
        ],
    ) -> dict[str, Any]:
        """Read email addresses (and names and extra columns) from a spreadsheet the user points you to.

        Saves nothing. Returns members (unique valid addresses), foundCount, duplicateCount, invalid rows
        and which column was used. Show the user the summary and any invalid rows, then use create_group
        or add_members with the members if they agree."""
        return _call(ops.scan_spreadsheet, path)

    @server.tool(annotations=read_only)
    def preview_email(
        group_id: _GROUP_ID,
        subject: _SUBJECT,
        body: _BODY,
        email_vars: _EMAIL_VARS = None,
        skip_missing: _SKIP_MISSING = False,
    ) -> dict[str, Any]:
        """Preview an email to a saved group without sending anything. Always required before send_email.

        Returns readyToSend, blockers (what to fix first), the sending mode (practiceMode=true means
        emails are only saved as files, nobody receives them), recipientCount, recipients, a sample
        rendered for one person, people missing per-person values, and a one-time previewId valid for
        15 minutes. Show the user the preview, including the mode, and ask for explicit approval before
        calling send_email. If anything changes, preview again."""
        return _call(ops.preview_email, group_id, subject, body, email_vars, skip_missing)

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
    def send_email(
        preview_id: Annotated[str, Field(description="The previewId returned by preview_email for this exact email.")],
        group_id: _GROUP_ID,
        subject: _SUBJECT,
        body: _BODY,
        email_vars: _EMAIL_VARS = None,
        skip_missing: _SKIP_MISSING = False,
        confirm: Annotated[
            bool,
            Field(
                description=(
                    "Set to true only after the user has seen the preview and explicitly said to send it. "
                    "Never set it on your own initiative."
                )
            ),
        ] = False,
        template_name: Annotated[
            str | None, Field(description="Optional: the template's name, recorded in History.")
        ] = None,
    ) -> dict[str, Any]:
        """Send the email to everyone in the saved group, exactly as previewed.

        Call this ONLY after preview_email, and only once the user has explicitly approved that preview
        (for example "yes, send it"). Pass the previewId and the exact same group_id, subject, body,
        email_vars and skip_missing, plus confirm=true. If anything differs, the preview is older than
        15 minutes, or it was already used, the send is refused: preview again and ask again.
        The app's sending mode applies and you cannot change it: in Practice mode emails are saved as
        files and nobody receives them. Report the result to the user, including the mode (see
        'summary'), any failures and the outbox folder in Practice mode."""
        return _call(
            ops.send_email, preview_id, group_id, subject, body, email_vars, skip_missing, confirm, template_name
        )

    @server.tool(annotations=read_only)
    def list_history(
        limit: Annotated[int, Field(description="How many recent sends to return (newest first).", ge=1, le=200)] = 20,
    ) -> dict[str, Any]:
        """List recent sends, newest first: group, subject, mode (dryrun = practice), sentAt, sentBy, counts
        and failures. Sends made by an agent show sentBy as '<computer> via agent'."""
        return _call(ops.list_history, limit)

    return server


def _setup_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler: logging.Handler = logging.StreamHandler(sys.stderr) if sys.stderr is not None else logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    logging.getLogger("groupmailer").setLevel(logging.INFO)


def run(argv: list[str] | None = None) -> int:
    """Serve MCP over stdio until the client disconnects."""
    _setup_logging()
    if sys.stdin is None or sys.stdout is None:
        # Happens in a windowed (no-console) Windows build launched without pipes.
        if sys.stderr is not None:
            print(
                "Group Mailer MCP needs stdin/stdout pipes. Use GroupMailerAgent.exe or `groupmailer mcp`.",
                file=sys.stderr,
            )
        return 2
    try:
        build_server().run("stdio")
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
