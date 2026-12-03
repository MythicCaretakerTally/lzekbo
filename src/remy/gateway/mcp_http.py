"""Stateless Streamable-HTTP MCP endpoint over the shared tool registry.

Implements the JSON-RPC subset external MCP clients need: initialize, tools/list,
tools/call, plus ping. Kept dependency-light so it works whether or not the MCP
SDK is installed.
"""
from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse

from remy.mcp.tools import ToolRegistry

PROTOCOL_VERSION = "2025-03-26"


async def handle_mcp(request: Request, registry: ToolRegistry) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})

    method = body.get("method")
    rid = body.get("id")
    params = body.get("params") or {}

    if method == "initialize":
        return _ok(rid, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "remy-trading", "version": "2026.7.17"},
        })

    if method in ("ping", "notifications/initialized"):
        return _ok(rid, {})

    if method == "tools/list":
        return _ok(rid, {
            "tools": [
                {"name": s.name, "description": s.description, "inputSchema": s.input_schema}
                for s in registry.list()
            ]
        })

    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        result = await registry.call(name, args)
        return _ok(rid, {
            "content": [{"type": "text", "text": result.text}],
            "isError": not result.ok,
        })

    return JSONResponse(
        {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    )


def _ok(rid: Any, result: Any) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": result})
