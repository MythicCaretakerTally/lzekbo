# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Starlette application wiring every surface to the shared runtime."""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from remy import __version__
from remy.approvals import ApprovalQueue
from remy.config import Config
from remy.gateway.mcp_http import handle_mcp
from remy.gateway import showcase
from remy.mcp.tools import build_registry
from remy.runtime import get_runtime
from remy.sessions import store
from remy.turn.runner import TurnRunner

_PKG_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _PKG_ROOT.parent.parent


def _webui_dir(name: str) -> Path:
    """Prefer the packaged build; fall back to the repo's apps/<name>/dist in dev."""
    packaged = _PKG_ROOT / "webui" / name
    if (packaged / "index.html").is_file():
        return packaged
    return _REPO_ROOT / "apps" / name / "dist"


class Hub:
    """Fan-out of runtime events to all connected WebSocket clients."""

    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def broadcast(self, kind: str, data: Any) -> None:
        if not self.clients or self.loop is None:
            return
        payload = json.dumps({"type": kind, "data": _plain(data)})
        for ws in list(self.clients):
            self.loop.call_soon_threadsafe(lambda w=ws, p=payload: asyncio.create_task(_safe_send(w, p)))


async def _safe_send(ws: WebSocket, payload: str) -> None:
    try:
        await ws.send_text(payload)
    except Exception:  # noqa: BLE001
        pass


def create_app(config: Config | None = None) -> Starlette:
    config = config or Config.load()
    runtime = get_runtime()
    registry = build_registry(runtime)
    approvals = ApprovalQueue(config)
    runner = TurnRunner(runtime, registry, store, approvals, config)
    hub = Hub()

    # Wire runtime events into the hub.
    runtime.on_tick(lambda quotes: (hub.broadcast("quotes", quotes), hub.broadcast("portfolio", runtime.broker.portfolio())))
    runtime.broker.subscribe(lambda ev, data: _on_broker(hub, runtime, ev, data))
    runtime.activity.subscribe(lambda ev: hub.broadcast("activity", ev))
    runner.subscribe(lambda ev, msg: hub.broadcast("chat", msg))
    approvals.subscribe(lambda a: hub.broadcast("approval", {"id": a.id, "tool": a.tool, "args": a.args, "reason": a.reason, "status": a.status, "at": a.at}))

    # ---------- REST ----------

    async def status(_req: Request) -> JSONResponse:
        return JSONResponse({
            "name": "remy-trading",
            "version": __version__,
            "liveMode": runtime.live_mode,
            "agent": {**runner.provider_info, "router": config.router.strategy},
            "mcp": {"http": f"http://{config.gateway.host}:{config.gateway.port}/mcp", "stdio": "remy mcp"},
            "tools": len(registry.list()),
            "universe": len(runtime.market.quotes()),
        })

    async def quotes(req: Request) -> JSONResponse:
        syms = req.query_params.get("symbols")
        return JSONResponse(_plain(runtime.market.quotes(syms.split(",") if syms else None)))

    async def history(req: Request) -> JSONResponse:
        symbol = req.query_params.get("symbol", "")
        interval = req.query_params.get("interval", "1h")
        bars = min(int(req.query_params.get("bars", 120)), 500)
        return JSONResponse(_plain(runtime.market.history(symbol, interval, bars)))

    async def showcase_quotes(_req: Request) -> JSONResponse:
        data = await asyncio.to_thread(showcase.fetch_quotes)
        return JSONResponse({"quotes": data, "universe": showcase.UNIVERSE})

    async def showcase_history(req: Request) -> JSONResponse:
        symbol = req.query_params.get("symbol", "NVDA")
        points = min(int(req.query_params.get("points", 48)), 120)
        series = await asyncio.to_thread(showcase.fetch_history, symbol, points)
        return JSONResponse({"symbol": symbol.upper(), "series": series})

    async def portfolio(_req: Request) -> JSONResponse:
        return JSONResponse(runtime.broker.portfolio())

    async def positions(_req: Request) -> JSONResponse:
        return JSONResponse(runtime.broker.positions())

    async def orders(req: Request) -> JSONResponse:
        return JSONResponse(runtime.broker.orders(req.query_params.get("status"), 100))

    async def fills(_req: Request) -> JSONResponse:
        return JSONResponse(runtime.broker.fills(100))

    async def equity_curve(_req: Request) -> JSONResponse:
        return JSONResponse(runtime.broker.equity_curve())

    async def activity(_req: Request) -> JSONResponse:
        return JSONResponse(_plain(list(runtime.activity.events)))

    async def place_order(req: Request) -> JSONResponse:
        body = await req.json()
        order = runtime.broker.place_order(
            symbol=body["symbol"], side=body["side"], type=body.get("type", "market"),
            quantity=body.get("quantity"), notional=body.get("notional"),
            limitPrice=body.get("limitPrice"), source="manual",
        )
        return JSONResponse(vars(order), status_code=422 if order.status == "rejected" else 201)

    async def cancel_order(req: Request) -> JSONResponse:
        order = runtime.broker.cancel_order(req.path_params["oid"])
        return JSONResponse(vars(order) if order else {"error": "not found"}, status_code=200 if order else 404)

    async def reset(_req: Request) -> JSONResponse:
        runtime.broker.reset()
        return JSONResponse(runtime.broker.portfolio())

    # ---------- chat / sessions ----------

    async def sessions_list(_req: Request) -> JSONResponse:
        return JSONResponse(store.list())

    async def session_messages(req: Request) -> JSONResponse:
        return JSONResponse(store.messages(req.path_params["sid"]))

    async def session_delete(req: Request) -> JSONResponse:
        store.delete(req.path_params["sid"])
        return JSONResponse({"ok": True})

    async def chat(req: Request) -> JSONResponse:
        body = await req.json()
        message = str(body.get("message", "")).strip()
        session_id = body.get("sessionId") or store.create(title=message[:48] or "New session")
        if not message:
            return JSONResponse({"error": "message required"}, status_code=400)
        asyncio.create_task(runner.handle(session_id, message))
        return JSONResponse({"accepted": True, "sessionId": session_id}, status_code=202)

    async def tools_list(_req: Request) -> JSONResponse:
        return JSONResponse([{"name": s.name, "description": s.description, "dangerous": s.dangerous} for s in registry.list()])

    async def approvals_list(_req: Request) -> JSONResponse:
        return JSONResponse(approvals.pending())

    async def approval_resolve(req: Request) -> JSONResponse:
        body = await req.json()
        result = approvals.resolve(req.path_params["aid"], bool(body.get("approved")))
        return JSONResponse({"ok": bool(result)}, status_code=200 if result else 404)

    async def mcp_endpoint(req: Request) -> JSONResponse:
        return await handle_mcp(req, registry)

    # ---------- static web UIs ----------

    async def serve_control(req: Request) -> Any:
        return _serve_spa("control", req)

    async def serve_terminal(req: Request) -> Any:
        return _serve_spa("terminal", req)

    async def serve_site(req: Request) -> Any:
        return _serve_spa("site", req)

    # ---------- websocket ----------

    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        hub.loop = asyncio.get_running_loop()
        hub.clients.add(ws)
        try:
            await ws.send_text(json.dumps({"type": "quotes", "data": _plain(runtime.market.quotes())}))
            await ws.send_text(json.dumps({"type": "portfolio", "data": runtime.broker.portfolio()}))
            await ws.send_text(json.dumps({"type": "positions", "data": runtime.broker.positions()}))
            await ws.send_text(json.dumps({"type": "orders", "data": runtime.broker.orders(None, 100)}))
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients.discard(ws)

    routes = [
        Route("/api/status", status),
        Route("/api/quotes", quotes),
        Route("/api/history", history),
        Route("/api/showcase/quotes", showcase_quotes),
        Route("/api/showcase/history", showcase_history),
        Route("/api/portfolio", portfolio),
        Route("/api/positions", positions),
        Route("/api/orders", orders, methods=["GET"]),
        Route("/api/orders", place_order, methods=["POST"]),
        Route("/api/orders/{oid}/cancel", cancel_order, methods=["POST"]),
        Route("/api/fills", fills),
        Route("/api/equity-curve", equity_curve),
        Route("/api/activity", activity),
        Route("/api/reset", reset, methods=["POST"]),
        Route("/api/sessions", sessions_list),
        Route("/api/sessions/{sid}", session_messages),
        Route("/api/sessions/{sid}", session_delete, methods=["DELETE"]),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/api/chat", sessions_list, methods=["GET"]),
        Route("/api/tools", tools_list),
        Route("/api/approvals", approvals_list),
        Route("/api/approvals/{aid}", approval_resolve, methods=["POST"]),
        Route("/mcp", mcp_endpoint, methods=["POST"]),
        Route("/health", lambda r: PlainTextResponse("ok")),
        WebSocketRoute("/ws", ws_endpoint),
        Route("/control", serve_control),
        Route("/control/{path:path}", serve_control),
        Route("/trade", serve_terminal),
        Route("/trade/{path:path}", serve_terminal),
        Route("/", serve_site),
        Route("/{path:path}", serve_site),
    ]

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        hub.loop = asyncio.get_running_loop()
        runtime.start()
        yield
        runtime.stop()

    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.runner = runner
    app.state.runtime = runtime
    return app


def _on_broker(hub: Hub, runtime: Any, event: str, data: Any) -> None:
    if event == "fill":
        hub.broadcast("fill", data)
    hub.broadcast("portfolio", runtime.broker.portfolio())
    hub.broadcast("positions", runtime.broker.positions())
    hub.broadcast("orders", runtime.broker.orders(None, 100))


def _serve_spa(name: str, req: Request | None):
    base = _webui_dir(name)
    index = base / "index.html"
    if req is not None:
        rel = req.path_params.get("path", "")
        if rel:
            candidate = base / rel
            if candidate.is_file() and base in candidate.resolve().parents:
                return FileResponse(candidate)
    if index.is_file():
        return FileResponse(index)
    return PlainTextResponse(
        f"Remy {name} UI is not built yet.\n"
        f"Run: cd apps/{name} && npm install && npm run build\n",
        status_code=200,
    )


def _plain(value: Any) -> Any:
    """Recursively convert dataclasses to plain dicts for JSON."""
    if is_dataclass(value) and not isinstance(value, type):
        return {k: _plain(v) for k, v in asdict(value).items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def run(config: Config | None = None) -> None:
    import uvicorn

    config = config or Config.load()
    app = create_app(config)
    uvicorn.run(app, host=config.gateway.host, port=config.gateway.port, log_level="warning")
