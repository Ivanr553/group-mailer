"""PyInstaller entry script for GroupMailerAgent.exe (console build for AI apps).

Same entry point as GroupMailer.exe, but built with a console so stdin/stdout
work for MCP and the command line. With no arguments it starts the MCP server;
``GroupMailerAgent.exe cli <command>`` runs the command line.
"""

import sys

from groupmailer.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["mcp"]))
