"""Real MCP stdio smoke test: spawn server, initialize, list tools, call
get_city and rank_cities, shut down."""

import asyncio
import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def _run() -> dict:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "gray_sky_mcp"]
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            pittsburgh = await session.call_tool(
                "get_city", {"city": "Pittsburgh"}
            )
            ranked = await session.call_tool(
                "rank_cities",
                {"tier": "large", "order": "least", "limit": 5},
            )
            resources = await session.list_resources()
            return {
                "tools": sorted(t.name for t in tools.tools),
                "pittsburgh": json.loads(pittsburgh.content[0].text),
                "ranked": json.loads(ranked.content[0].text),
                "resources": [str(r.uri) for r in resources.resources],
            }


def test_mcp_stdio_smoke():
    out = asyncio.run(asyncio.wait_for(_run(), timeout=60))
    assert out["tools"] == [
        "compare_cities",
        "dataset_info",
        "find_cities",
        "get_city",
        "rank_cities",
    ]
    assert out["pittsburgh"]["city"] == "Pittsburgh"
    assert out["ranked"]["count"] == 5
    assert "graysky://methodology" in out["resources"]
