"""The MCP layer itself (needs Python 3.10+ and the mcp package; skipped otherwise)."""
import asyncio

import pytest

pytest.importorskip("mcp")

from gsc_mcp.server import mcp  # noqa: E402


def test_server_lists_both_tools_with_schemas():
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(tools) == {"search_analytics", "compare_periods"}
    props = tools["search_analytics"].inputSchema["properties"]
    assert {"dimension", "days_ago", "start_date", "country", "page_contains"} <= set(props)


def test_server_tool_call_returns_csv():
    result = asyncio.run(mcp.call_tool("search_analytics", {"dimension": "device", "days_ago": 7}))
    blocks = result[0] if isinstance(result, tuple) else result
    text = blocks[0].text
    assert "device,clicks,impressions,ctr,position" in text and "MOBILE" in text
