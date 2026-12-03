# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""MCP server exposing the trading tool registry over stdio.

Plug into Cursor/Claude via:
    { "command": "remy", "args": ["mcp"] }

The HTTP transport is served by the gateway at POST /mcp; both share build_registry().
"""
from __future__ import annotations

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from remy.mcp.tools import ToolRegistry, build_registry


def build_mcp_server(registry: ToolRegistry | None = None) -> Server:
    reg = registry or build_registry()
    server: Server = Server("remy-trading")

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(name=s.name, description=s.description, inputSchema=s.input_schema)
            for s in reg.list()
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
        result = await reg.call(name, arguments or {})
        return [types.TextContent(type="text", text=result.text)]

    return server


async def run_stdio() -> None:
    from remy.runtime import get_runtime

    get_runtime()  # ensure market + broker are initialized
    server = build_mcp_server()
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
