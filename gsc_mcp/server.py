"""MCP server: exposes the Search Console tools to any MCP client (Claude Desktop, Claude Code, Cursor...).

Run: python -m gsc_mcp.server   (stdio transport)"""
from __future__ import annotations

import logging
import sys

from mcp.server.fastmcp import FastMCP

from .tools import TOOLS

mcp = FastMCP("gsc")
for fn in TOOLS:
    mcp.tool()(fn)


def main() -> None:
    # stdout carries the protocol: logs must go to stderr
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    mcp.run()


if __name__ == "__main__":
    main()
