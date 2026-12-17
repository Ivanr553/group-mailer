"""Group Mailer command line for agents that can only run shell commands.

    groupmailer cli <command> [options] [--json]

Commands mirror the MCP tools. Output is human-readable by default; with
``--json`` it is ``{"ok": true, "data": ...}`` or
``{"ok": false, "error": {"type": ..., "message": ...}}``.

Exit codes: 0 ok, 1 user error (bad input, refused send, not found...),
2 unexpected error.

Sending uses the same preview guard as MCP: run ``preview`` first, show the
result to the person, and only after they approve run ``send`` with the
printed preview id, the exact same inputs and ``--confirm``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from groupmailer.core import GroupMailerError

from .ops import AgentOps

EXIT_OK = 0
EXIT_USER_ERROR = 1
EXIT_UNEXPECTED = 2


class UsageError(Exception):
    """Bad command-line input (exit code 1)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise UsageError(f"{message} (run `{self.prog} --help` for usage)")


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------


def _read_text_arg(value: str | None, file: str | None, what: str, required: bool = True) -> str | None:
    if value is not None and file is not None:
        raise UsageError(f"Give the {what} either inline or as a file, not both.")
    if file is not None:
        if file == "-":
            return sys.stdin.read()
        try:
            return Path(file).read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise UsageError(f"Couldn't read the {what} file {file}: {exc.strerror or exc}.") from None
    if value is None and required:
        raise UsageError(f"Please give the {what} (--{what} or --{what}-file).")
    return value


def _parse_json(text: str, source: str) -> Any:
    try:
        return json.loads(text)
    except ValueError as exc:
        raise UsageError(f"{source} isn't valid JSON: {exc}.") from None


def _members(args: argparse.Namespace) -> list[Any]:
    if args.members_json is not None and args.members_file is not None:
        raise UsageError("Use either --members-json or --members-file, not both.")
    if args.members_json is not None:
        data = _parse_json(args.members_json, "--members-json")
    elif args.members_file is not None:
        text = _read_text_arg(None, args.members_file, "members")
        data = _parse_json(text or "", f"The members file {args.members_file}")
    else:
        raise UsageError("Please give the people with --members-json or --members-file.")
    # Accept the output of `scan-spreadsheet --json` (or its data) as-is.
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        data = data["data"]
    if isinstance(data, dict) and "members" in data:
        data = data["members"]
    if not isinstance(data, list):
        raise UsageError(
            'Members must be a JSON list of email strings or objects like {"email": "...", "firstName": "..."}.'
        )
    return data


def _email_vars(args: argparse.Namespace) -> dict[str, str]:
    result: dict[str, str] = {}
    if args.vars_json is not None:
        data = _parse_json(args.vars_json, "--vars-json")
        if not isinstance(data, dict):
            raise UsageError('--vars-json must be a JSON object like {"event_date": "May 3"}.')
        result.update({str(k): "" if v is None else str(v) for k, v in data.items()})
    for item in args.var or []:
        if "=" not in item:
            raise UsageError(f"--var needs name=value, got “{item}”.")
        name, value = item.split("=", 1)
        result[name.strip()] = value
    return result


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def _add_json(p: argparse.ArgumentParser, default: Any) -> None:
    p.add_argument("--json", action="store_true", default=default, help="print JSON instead of text")


def _add_message_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("group_id", help="the group's id (from list-groups)")
    p.add_argument("--subject", required=True, help="email subject; may contain {{variables}}")
    p.add_argument("--body", help="plain-text body; may contain {{variables}}")
    p.add_argument("--body-file", help="read the body from this UTF-8 file ('-' for stdin)")
    p.add_argument("--var", action="append", metavar="NAME=VALUE", help="a per-email variable (repeatable)")
    p.add_argument("--vars-json", help='per-email variables as a JSON object, e.g. \'{"event_date":"May 3"}\'')
    p.add_argument(
        "--skip-missing",
        action="store_true",
        help="leave out people missing a per-person value (only if the person agreed)",
    )


def _add_members_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--members-json", help='JSON list: ["a@x.org", {"email": "b@x.org", "firstName": "Bo"}]')
    p.add_argument("--members-file", help="JSON file with that list (or `scan-spreadsheet --json` output); '-' = stdin")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="groupmailer cli",
        description="Group Mailer for AI agents. Sending always needs `preview` first and the person's approval.",
    )
    _add_json(parser, False)
    sub = parser.add_subparsers(dest="command", metavar="<command>", parser_class=_Parser)

    def cmd(name: str, help_text: str, aliases: list[str] | None = None) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text, description=help_text, aliases=aliases or [])
        _add_json(p, argparse.SUPPRESS)
        p.set_defaults(command=name)
        return p

    cmd("list-groups", "List saved groups.")

    p = cmd("get-group", "Show a group and its members.")
    p.add_argument("group_id")

    p = cmd("create-group", "Create a group from people the user gave you.")
    p.add_argument("--name", required=True)
    _add_members_args(p)

    p = cmd("add-members", "Add people to a group.")
    p.add_argument("group_id")
    _add_members_args(p)
    p.add_argument("--version", type=int, help="refuse if the group changed since this version")

    p = cmd("remove-members", "Remove people from a group by email.")
    p.add_argument("group_id")
    p.add_argument("--emails", nargs="+", required=True, metavar="EMAIL")
    p.add_argument("--version", type=int, help="refuse if the group changed since this version")

    cmd("list-templates", "List saved templates.")

    p = cmd("get-template", "Show a template.")
    p.add_argument("template_id")

    p = cmd("save-template", "Create a template, or update one with --id.")
    p.add_argument("--name", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--body")
    p.add_argument("--body-file", help="read the body from this UTF-8 file ('-' for stdin)")
    p.add_argument("--id", dest="template_id", help="update this template instead of creating one")
    p.add_argument("--version", type=int)

    p = cmd("scan-spreadsheet", "Read email addresses from an .xlsx/.xlsm/.csv file (saves nothing).")
    p.add_argument("path")

    p = cmd("preview", "Preview an email to a group (sends nothing) and get a preview id.", ["preview-email"])
    _add_message_args(p)

    p = cmd(
        "send",
        "Send exactly what was previewed, only after the person explicitly approved the preview.",
        ["send-email"],
    )
    _add_message_args(p)
    p.add_argument("--preview-id", required=True, help="the preview id printed by `preview`")
    p.add_argument("--confirm", action="store_true", help="the person saw the preview and said to send it")
    p.add_argument("--template-name", help="template name to record in History")

    p = cmd("list-history", "List recent sends, newest first.")
    p.add_argument("--limit", type=int, default=20)
    return parser


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def _dispatch(ops: AgentOps, args: argparse.Namespace) -> Any:
    c = args.command
    if c == "list-groups":
        return ops.list_groups()
    if c == "get-group":
        return ops.get_group(args.group_id)
    if c == "create-group":
        return ops.create_group(args.name, _members(args))
    if c == "add-members":
        return ops.add_members(args.group_id, _members(args), args.version)
    if c == "remove-members":
        return ops.remove_members(args.group_id, args.emails, args.version)
    if c == "list-templates":
        return ops.list_templates()
    if c == "get-template":
        return ops.get_template(args.template_id)
    if c == "save-template":
        body = _read_text_arg(args.body, args.body_file, "body")
        return ops.save_template(args.name, args.subject, body or "", args.template_id, args.version)
    if c == "scan-spreadsheet":
        return ops.scan_spreadsheet(args.path)
    if c == "preview":
        body = _read_text_arg(args.body, args.body_file, "body")
        return ops.preview_email(args.group_id, args.subject, body or "", _email_vars(args), args.skip_missing)
    if c == "send":
        body = _read_text_arg(args.body, args.body_file, "body")
        return ops.send_email(
            args.preview_id,
            args.group_id,
            args.subject,
            body or "",
            _email_vars(args),
            args.skip_missing,
            bool(args.confirm),
            args.template_name,
        )
    if c == "list-history":
        return ops.list_history(args.limit)
    raise UsageError(f"Unknown command {c}.")


# ---------------------------------------------------------------------------
# Human-readable output
# ---------------------------------------------------------------------------


def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + line if line else line for line in text.splitlines())


def _format_group(g: dict[str, Any]) -> str:
    members = g.get("members") or []
    lines = [f"{g.get('name')}  (id {g.get('id')}, version {g.get('version')}, {len(members)} people)"]
    for m in members:
        name = f"{m.get('firstName', '')} {m.get('lastName', '')}".strip()
        extra = ", ".join(f"{k}={v}" for k, v in (m.get("fields") or {}).items())
        lines.append(f"  {m.get('email')}" + (f"  {name}" if name else "") + (f"  [{extra}]" if extra else ""))
    return "\n".join(lines)


def _format_preview(d: dict[str, Any]) -> str:
    lines = []
    if d.get("practiceMode"):
        lines.append("PRACTICE MODE: emails will be saved as files, not sent.")
    else:
        lines.append(f"Mode: {d.get('modeDescription')}")
    group = d.get("group") or {}
    lines.append(f"To: {group.get('name')} ({d.get('recipientCount')} of {d.get('groupMemberCount')} people)")
    sample = d.get("sample")
    if sample:
        lines.append(f"Showing {sample.get('name')}'s copy ({sample.get('email')}):")
        lines.append(f"  Subject: {sample.get('subject')}")
        lines.append(_indent(sample.get("body") or ""))
    for item in d.get("missing") or []:
        lines.append(f"Missing {item['variable']} for {item['count']}: {', '.join(item['emails'][:10])}")
    if d.get("skipped"):
        lines.append(f"Will skip {len(d['skipped'])}: {', '.join(d['skipped'][:10])}")
    if d.get("blockers"):
        lines.append("Not ready to send:")
        lines.extend(f"  - {b}" for b in d["blockers"])
    else:
        lines.append(f"Preview id: {d.get('previewId')}  (one use, expires {d.get('expiresAt')})")
        lines.append(
            "Next: show this preview to the person, including the mode. Only if they explicitly approve, run "
            f"`groupmailer cli send {group.get('id')} --preview-id {d.get('previewId')}` with exactly the same "
            "--subject, --body/--body-file, --var/--vars-json and --skip-missing, plus --confirm."
        )
        return "\n".join(lines)
    lines.append(f"Next: {d.get('nextStep')}")
    return "\n".join(lines)


def _format_send(d: dict[str, Any]) -> str:
    lines = [d.get("summary", "")]
    for f in d.get("failed") or []:
        lines.append(f"  failed: {f.get('email')}: {f.get('error')}")
    if d.get("outboxFolder"):
        lines.append(f"Outbox folder: {d['outboxFolder']}")
    if d.get("warning"):
        lines.append(f"Warning: {d['warning']}")
    lines.append(f"Send id: {d.get('sendId')}")
    return "\n".join(lines)


def format_human(command: str, data: Any) -> str:
    if command == "list-groups":
        if not data["groups"]:
            return "No groups yet."
        return "\n".join(f"{g['id']}  {g['name']}  ({g['memberCount']} people)" for g in data["groups"])
    if command == "get-group":
        return _format_group(data)
    if command in ("create-group", "add-members", "remove-members"):
        text = _format_group(data["group"])
        if command == "add-members":
            text = f"Added {data['addedCount']}, already there {data['alreadyPresentCount']}.\n" + text
            if data.get("invalid"):
                text += "\nNot added (invalid): " + ", ".join(i["value"] for i in data["invalid"])
        if command == "remove-members":
            text = f"Removed {data['removedCount']}.\n" + text
            if data.get("notFound"):
                text += "\nNot in the group: " + ", ".join(data["notFound"])
        return text
    if command == "list-templates":
        if not data["templates"]:
            return "No templates yet."
        return "\n".join(
            f"{t['id']}  {t['name']}  — {t['subject']}" + (f"  vars: {', '.join(t['variables'])}" if t["variables"] else "")
            for t in data["templates"]
        )
    if command in ("get-template", "save-template"):
        return (
            f"{data.get('name')}  (id {data.get('id')}, version {data.get('version')})\n"
            f"Subject: {data.get('subject')}\nVariables: {', '.join(data.get('variables') or []) or 'none'}\n\n"
            f"{data.get('body')}"
        )
    if command == "scan-spreadsheet":
        col = data.get("emailColumn") or {}
        lines = [
            f"{data.get('fileName')}: {len(data.get('members') or [])} people "
            f"(found {data.get('foundCount')}, duplicates {data.get('duplicateCount')}, "
            f"invalid {len(data.get('invalid') or [])})",
        ]
        if col:
            lines.append(f"Email column: {col.get('header')} on {col.get('sheet')}")
        for inv in data.get("invalid") or []:
            lines.append(f"  needs fixing: {inv.get('value')} ({inv.get('sheet')} row {inv.get('row')})")
        lines.append("Use --json to get the members list for create-group / add-members.")
        return "\n".join(lines)
    if command == "preview":
        return _format_preview(data)
    if command == "send":
        return _format_send(data)
    if command == "list-history":
        if not data["sends"]:
            return "No sends yet."
        return "\n".join(
            f"{s.get('sentAt')}  {'[practice] ' if s.get('mode') == 'dryrun' else ''}{s.get('groupName')}: "
            f"{s.get('subject')}  ({s.get('sentCount')} sent, {s.get('failedCount')} failed, by {s.get('sentBy')})"
            for s in data["sends"]
        )
    return json.dumps(data, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------


def _emit(text: str, stream: Any) -> None:
    if stream is None:
        return
    try:
        stream.write(text + "\n")
        stream.flush()
    except UnicodeEncodeError:
        stream.write(text.encode("ascii", "backslashreplace").decode("ascii") + "\n")


def run(argv: list[str] | None = None, ops: AgentOps | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    want_json = "--json" in argv
    parser = build_parser()
    try:
        try:
            args = parser.parse_args(argv)
        except SystemExit as exc:  # --help
            return EXIT_OK if exc.code in (0, None) else EXIT_USER_ERROR
        if not args.command:
            parser.print_help(sys.stdout)
            return EXIT_USER_ERROR
        want_json = bool(getattr(args, "json", False))
        data = _dispatch(ops or AgentOps(), args)
    except (UsageError, GroupMailerError) as exc:
        message = exc.message if isinstance(exc, GroupMailerError) else str(exc)
        kind = type(exc).__name__
        if want_json:
            _emit(json.dumps({"ok": False, "error": {"type": kind, "message": message}}, ensure_ascii=False), sys.stdout)
        else:
            _emit(f"Error: {message}", sys.stderr)
        return EXIT_USER_ERROR
    except Exception as exc:  # noqa: BLE001
        message = f"Something went wrong inside Group Mailer ({type(exc).__name__}: {exc})."
        if want_json:
            _emit(json.dumps({"ok": False, "error": {"type": "UnexpectedError", "message": message}}), sys.stdout)
        else:
            _emit(f"Error: {message}", sys.stderr)
        return EXIT_UNEXPECTED

    if want_json:
        _emit(json.dumps({"ok": True, "data": data}, ensure_ascii=False, indent=2), sys.stdout)
    else:
        _emit(format_human(args.command, data), sys.stdout)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(run())
