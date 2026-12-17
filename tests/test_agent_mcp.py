from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client, StdioServerParameters

from groupmailer.agent.mcp_server import build_server
from groupmailer.agent.ops import AgentOps
from groupmailer.core import Service

EXPECTED_TOOLS = {
    "list_groups",
    "get_group",
    "create_group",
    "add_members",
    "remove_members",
    "list_templates",
    "get_template",
    "save_template",
    "scan_spreadsheet",
    "preview_email",
    "send_email",
    "list_history",
}


@pytest.fixture
def ops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AgentOps:
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(var, raising=False)
    return AgentOps(lambda: Service(tmp_path / "GM", tmp_path / "cfg", computer_name="TEST-PC", via_agent=True))


def data(result: Any) -> dict[str, Any]:
    assert not result.is_error, result.content
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


def error(result: Any) -> dict[str, Any]:
    assert result.is_error
    text = result.content[0].text
    return json.loads(text[text.index("{"):])["error"]


def test_tools_and_descriptions(ops: AgentOps) -> None:
    async def go() -> None:
        async with Client(build_server(ops)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert set(tools) == EXPECTED_TOOLS
            # No way to change settings or the sending mode.
            assert not any("setting" in name or "mode" in name for name in tools)
            send = tools["send_email"].description or ""
            assert "preview_email" in send and "explicitly approved" in send and "Practice mode" in send
            assert "practiceMode" in (tools["preview_email"].description or "")
            assert "confirm" in tools["send_email"].input_schema["properties"]
            assert tools["list_groups"].annotations.read_only_hint is True

    asyncio.run(go())


def test_preview_and_send_in_memory(ops: AgentOps, tmp_path: Path) -> None:
    async def go() -> None:
        async with Client(build_server(ops)) as client:
            created = data(
                await client.call_tool(
                    "create_group",
                    {"name": "Club", "members": [{"email": "ana@example.org", "firstName": "Ana"}, "ben@example.org"]},
                )
            )
            gid = created["group"]["id"]

            groups = data(await client.call_tool("list_groups", {}))
            assert groups["count"] == 1 and groups["groups"][0]["memberCount"] == 2

            args = {"group_id": gid, "subject": "Hello", "body": "See you on {{when}}.", "email_vars": {"when": "Friday"}}
            preview = data(await client.call_tool("preview_email", args))
            assert preview["readyToSend"] is True
            assert preview["practiceMode"] is True and preview["mode"] == "dryrun"
            assert preview["sample"]["body"].startswith("See you on Friday.")

            # Without a preview id, or without confirm: refused with a plain-language error.
            refused = error(await client.call_tool("send_email", {**args, "preview_id": "", "confirm": True}))
            assert refused["type"] == "PreviewRequiredError" and "preview_email" in refused["message"]
            refused = error(await client.call_tool("send_email", {**args, "preview_id": preview["previewId"]}))
            assert "confirm" in refused["message"]
            refused = error(
                await client.call_tool(
                    "send_email", {**args, "body": "Changed", "preview_id": preview["previewId"], "confirm": True}
                )
            )
            assert "not exactly the same" in refused["message"]

            sent = data(
                await client.call_tool("send_email", {**args, "preview_id": preview["previewId"], "confirm": True})
            )
            assert sent["sentCount"] == 2 and sent["practiceMode"] is True
            assert "Nothing was sent" in sent["summary"]

            history = data(await client.call_tool("list_history", {}))
            assert history["sends"][0]["sentBy"] == "TEST-PC via agent"

            missing = error(await client.call_tool("get_group", {"group_id": "nope"}))
            assert missing["type"] == "NotFoundError" and "couldn't be found" in missing["message"]

    asyncio.run(go())


def test_stdio_subprocess(tmp_path: Path) -> None:
    """Launch `python -m groupmailer.agent.mcp_server` like an AI app would."""
    env = {
        **os.environ,
        "GROUPMAILER_DATA_FOLDER": str(tmp_path / "GM"),
        "GROUPMAILER_CONFIG_DIR": str(tmp_path / "cfg"),
    }
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        env.pop(var, None)
    Service(tmp_path / "GM", tmp_path / "cfg").create_group("Club", ["ana@example.org"])
    params = StdioServerParameters(command=sys.executable, args=["-m", "groupmailer.agent.mcp_server"], env=env)

    async def go() -> None:
        async with Client(params) as client:
            tools = {t.name for t in (await client.list_tools()).tools}
            assert tools == EXPECTED_TOOLS
            groups = data(await client.call_tool("list_groups", {}))
            gid = groups["groups"][0]["id"]
            args = {"group_id": gid, "subject": "Hi", "body": "Hello"}
            preview = data(await client.call_tool("preview_email", args))
            sent = data(
                await client.call_tool("send_email", {**args, "preview_id": preview["previewId"], "confirm": True})
            )
            assert sent["sentCount"] == 1 and sent["mode"] == "dryrun"

    asyncio.run(asyncio.wait_for(go(), timeout=60))
