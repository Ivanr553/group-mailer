"""AI-agent access to Group Mailer: a stdio MCP server and a command line.

Both go through :class:`groupmailer.agent.ops.AgentOps`, which wraps the core
``Service`` (with ``via_agent=True``) and enforces the preview-then-approve
rule in :mod:`groupmailer.agent.guard`.

Entry points:
- ``groupmailer mcp``  -> :func:`groupmailer.agent.mcp_server.run`
- ``groupmailer cli``  -> :func:`groupmailer.agent.cli.run`
"""
