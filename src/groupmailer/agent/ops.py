"""Agent operations shared by the MCP server and the CLI.

Wraps the core ``Service`` (always with ``via_agent=True``) and the preview
guard, and shapes results for agents: everything JSON, lists wrapped in
objects, the sending mode reported on every preview and send. There is
deliberately no way here to change settings or the sending mode.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from groupmailer.core import Service, ValidationError
from groupmailer.core.models import normalize_email

from .guard import PreviewGuard, fingerprint

ENV_DATA_FOLDER = "GROUPMAILER_DATA_FOLDER"
ENV_CONFIG_DIR = "GROUPMAILER_CONFIG_DIR"

MODE_DESCRIPTIONS = {
    "dryrun": (
        "Practice mode: emails are saved as .eml files in the outbox folder, not sent. "
        "Nobody receives anything."
    ),
    "outlook": (
        "Outlook on this PC: emails are really sent, from the account signed in to "
        "classic Outlook on this computer."
    ),
    "graph": "Microsoft 365 online (not available yet).",
}


def mode_info(mode: str) -> dict[str, Any]:
    return {
        "mode": mode,
        "practiceMode": mode == "dryrun",
        "modeDescription": MODE_DESCRIPTIONS.get(mode, mode),
    }


def default_service_factory() -> Service:
    """A Service for this computer, honoring the test/override env vars."""
    data_folder = os.environ.get(ENV_DATA_FOLDER) or None
    config_dir = os.environ.get(ENV_CONFIG_DIR) or None
    return Service(
        data_folder=Path(data_folder) if data_folder else None,
        config_dir=Path(config_dir) if config_dir else None,
        via_agent=True,
    )


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


class AgentOps:
    def __init__(
        self,
        service_factory: Callable[[], Service] = default_service_factory,
        guard_factory: Callable[[Service], PreviewGuard] | None = None,
    ) -> None:
        # A fresh Service per call, so changes made in the app (data folder,
        # sending mode) are picked up by a long-running MCP session.
        self._service_factory = service_factory
        self._guard_factory = guard_factory or (lambda svc: PreviewGuard(svc.config_dir))

    def _service(self) -> Service:
        svc = self._service_factory()
        if not getattr(svc, "via_agent", False):
            svc.via_agent = True
        return svc

    @staticmethod
    def _mode_and_signature(svc: Service) -> tuple[str, str]:
        settings = svc.get_settings()
        return str(settings.get("senderMode") or "dryrun"), str(settings.get("signature") or "")

    # -- groups ----------------------------------------------------------------

    def list_groups(self) -> dict[str, Any]:
        groups = self._service().list_groups()
        return {"groups": groups, "count": len(groups)}

    def get_group(self, group_id: str) -> dict[str, Any]:
        return self._service().get_group(group_id)

    def create_group(self, name: str, members: list[Any]) -> dict[str, Any]:
        if not isinstance(members, list):
            raise ValidationError("members must be a list of people (or email addresses).")
        group = self._service().create_group(name, members)
        return {"group": group, "memberCount": len(group.get("members") or [])}

    def add_members(self, group_id: str, members: list[Any], version: int | None = None) -> dict[str, Any]:
        if not isinstance(members, list):
            raise ValidationError("members must be a list of people (or email addresses).")
        svc = self._service()
        if version is None:
            version = svc.get_group(group_id).get("version")
        return svc.add_members(group_id, members, version)

    def remove_members(self, group_id: str, emails: list[str], version: int | None = None) -> dict[str, Any]:
        if not isinstance(emails, list) or not emails:
            raise ValidationError("Please list the email addresses to remove.")
        svc = self._service()
        before = svc.get_group(group_id)
        if version is None:
            version = before.get("version")
        present = {m.get("email") for m in before.get("members") or []}
        result = svc.remove_members(group_id, emails, version)
        wanted = dict.fromkeys(normalize_email(str(e)) for e in emails)
        result["notFound"] = [e for e in wanted if e and e not in present]
        return result

    # -- templates ---------------------------------------------------------------

    def list_templates(self) -> dict[str, Any]:
        templates = self._service().list_templates()
        return {"templates": templates, "count": len(templates)}

    def get_template(self, template_id: str) -> dict[str, Any]:
        return self._service().get_template(template_id)

    def save_template(
        self,
        name: str,
        subject: str,
        body: str,
        template_id: str | None = None,
        version: int | None = None,
    ) -> dict[str, Any]:
        svc = self._service()
        template: dict[str, Any] = {"name": name, "subject": subject, "body": body}
        if template_id:
            template["id"] = template_id
            template["version"] = version if version is not None else svc.get_template(template_id).get("version")
        return svc.save_template(template)

    # -- import --------------------------------------------------------------------

    def scan_spreadsheet(self, path: str) -> dict[str, Any]:
        return self._service().scan_spreadsheet(path)

    # -- preview and send -------------------------------------------------------------

    def preview_email(
        self,
        group_id: str,
        subject: str,
        body: str,
        email_vars: Mapping[str, Any] | None = None,
        skip_missing: bool = False,
    ) -> dict[str, Any]:
        svc = self._service()
        group = svc.get_group(group_id)
        preview = svc.preview(group_id, subject, body, dict(email_vars or {}))
        mode, signature = self._mode_and_signature(svc)

        members = list(group.get("members") or [])
        skipped = sorted({e for item in preview.get("missing") or [] for e in item.get("emails") or []})
        skipping = skip_missing and bool(skipped)
        recipients = [m["email"] for m in members if not (skipping and m["email"] in skipped)]

        blockers: list[str] = []
        if not (subject or "").strip():
            blockers.append("Add a subject.")
        if not members:
            blockers.append("This group has no people in it, so there's no one to send to.")
        if preview.get("unresolvedEmailVars"):
            blockers.append(
                "Fill in these per-email values in email_vars (the same for everyone): "
                + ", ".join(preview["unresolvedEmailVars"])
                + "."
            )
        if skipped and not skip_missing:
            names = ", ".join(item["variable"] for item in preview["missing"])
            blockers.append(
                f"{_plural(len(skipped), 'person is', 'people are')} missing {names}. Fix their details "
                "in the group, remove the variable, or (only if the person agrees) preview again with "
                "skip_missing=true to leave them out."
            )
        if members and skip_missing and not recipients:
            blockers.append("Everyone is missing a value the email needs, so nothing can be sent.")

        sample = preview.get("sample")
        if sample:
            sample = {k: sample.get(k) for k in ("name", "email", "subject", "body")}

        result: dict[str, Any] = {
            "readyToSend": not blockers,
            "previewId": None,
            "expiresAt": None,
            "blockers": blockers,
            **mode_info(mode),
            "group": {"id": group.get("id"), "name": group.get("name"), "version": group.get("version")},
            "recipientCount": len(recipients),
            "groupMemberCount": len(members),
            "recipients": recipients,
            "skippedCount": len(skipped) if skip_missing else 0,
            "skipped": skipped if skip_missing else [],
            "sample": sample,
            "missing": preview.get("missing") or [],
            "unresolvedEmailVars": preview.get("unresolvedEmailVars") or [],
            "variables": preview.get("variables") or [],
            "emailVariables": preview.get("emailVariables") or [],
            "subject": subject,
            "body": body,
            "emailVars": dict(email_vars or {}),
            "skipMissing": bool(skip_missing),
        }
        if blockers:
            result["nextStep"] = "Fix the blockers above, then call preview_email again."
            return result

        fp = fingerprint(
            group_id=str(group.get("id")),
            group_version=group.get("version"),
            subject=subject,
            body=body,
            email_vars=email_vars,
            skip_missing=skip_missing,
            sender_mode=mode,
            signature=signature,
        )
        issued = self._guard_factory(svc).issue(fp)
        result["previewId"] = issued.preview_id
        result["expiresAt"] = issued.expires_at_iso
        who = _plural(len(recipients), "person", "people")
        action = "save practice copies for" if mode == "dryrun" else "send real emails to"
        result["nextStep"] = (
            f"Show the person this preview (group, {who}, subject, the sample email, any skipped people, "
            f"and the mode: {MODE_DESCRIPTIONS.get(mode, mode)}) and ask whether to {action} {who}. "
            "Only if they explicitly approve, call send_email with this previewId, the exact same "
            "group_id, subject, body, email_vars and skip_missing, and confirm=true. "
            "The previewId works once and expires in 15 minutes."
        )
        return result

    def send_email(
        self,
        preview_id: str,
        group_id: str,
        subject: str,
        body: str,
        email_vars: Mapping[str, Any] | None = None,
        skip_missing: bool = False,
        confirm: bool = False,
        template_name: str | None = None,
    ) -> dict[str, Any]:
        svc = self._service()
        group = svc.get_group(group_id)
        mode, signature = self._mode_and_signature(svc)
        fp = fingerprint(
            group_id=str(group.get("id")),
            group_version=group.get("version"),
            subject=subject,
            body=body,
            email_vars=email_vars,
            skip_missing=skip_missing,
            sender_mode=mode,
            signature=signature,
        )
        self._guard_factory(svc).redeem(preview_id, fp, confirm)
        result = svc.send(group_id, subject, body, dict(email_vars or {}), template_name, bool(skip_missing))
        result.update(mode_info(result.get("mode", mode)))
        result["groupName"] = group.get("name")
        sent = result.get("sentCount", 0)
        if result["practiceMode"]:
            summary = (
                f"Practice mode: saved {_plural(sent, 'email')} to the outbox folder. Nothing was sent."
            )
        else:
            summary = f"Sent {_plural(sent, 'email')} to “{group.get('name')}”."
        if result.get("failedCount"):
            summary += f" {_plural(result['failedCount'], 'email')} failed; see 'failed'."
        if result.get("skippedCount"):
            summary += f" Skipped {_plural(result['skippedCount'], 'person', 'people')} with missing details."
        result["summary"] = summary
        return result

    # -- history -------------------------------------------------------------------------

    def list_history(self, limit: int = 20) -> dict[str, Any]:
        sends = self._service().list_history(limit)
        return {"sends": sends, "count": len(sends)}
