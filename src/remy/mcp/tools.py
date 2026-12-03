# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Trading tool registry.

One provider-agnostic registry of tools. The MCP server exposes these over
stdio/HTTP; the in-process TurnRunner calls the same handlers directly. Every
invocation is timed and streamed to the activity bus.
"""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from remy.runtime import Runtime, get_runtime
from remy.trading.robinhood import create_live_client

ToolHandler = Callable[[dict[str, Any]], Awaitable[Any]]


class ToolError(Exception):
    """Raised by a tool handler to signal a clean, user-facing failure."""


@dataclass
class ToolSpec:
    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler
    dangerous: bool = False  # requires approval gate for live/large orders


@dataclass
class ToolResult:
    text: str
    ok: bool = True


@dataclass
class ToolRegistry:
    runtime: Runtime
    tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(self, spec: ToolSpec) -> None:
        self.tools[spec.name] = spec

    def list(self) -> list[ToolSpec]:
        return list(self.tools.values())

    async def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        spec = self.tools.get(name)
        if not spec:
            return ToolResult(f'Unknown tool "{name}".', ok=False)
        started = time.time()
        try:
            data = await spec.handler(args or {})
            text = data if isinstance(data, str) else _json(data)
            ms = int((time.time() - started) * 1000)
            self.runtime.activity.record(name, args or {}, text, True, ms)
            return ToolResult(text, ok=True)
        except ToolError as exc:
            ms = int((time.time() - started) * 1000)
            self.runtime.activity.record(name, args or {}, str(exc), False, ms)
            return ToolResult(str(exc), ok=False)
        except Exception as exc:  # noqa: BLE001 - surface any tool failure to the agent
            ms = int((time.time() - started) * 1000)
            self.runtime.activity.record(name, args or {}, str(exc), False, ms)
            return ToolResult(f"{type(exc).__name__}: {exc}", ok=False)


def _json(value: Any) -> str:
    import json

    return json.dumps(value, indent=2, default=lambda o: getattr(o, "__dict__", str(o)))


def _quote_brief(q: Any) -> dict[str, Any]:
    return {
        "symbol": q.symbol,
        "name": q.name,
        "assetClass": q.assetClass,
        "price": q.price,
        "changePct": round(q.changePct, 3),
        "bid": q.bid,
        "ask": q.ask,
        "dayHigh": q.dayHigh,
        "dayLow": q.dayLow,
        "volume": q.volume,
    }


def build_registry(runtime: Runtime | None = None) -> ToolRegistry:
    rt = runtime or get_runtime()
    market = rt.market
    broker = rt.broker
    reg = ToolRegistry(runtime=rt)

    async def get_quote(args: dict[str, Any]) -> Any:
        symbols = args.get("symbols") or []
        quotes = market.quotes(symbols)
        if not quotes:
            raise ToolError(f"No quotes found for {', '.join(symbols)}. Try search_assets first.")
        return [_quote_brief(q) for q in quotes]

    async def search_assets(args: dict[str, Any]) -> Any:
        hits = market.search(args.get("query", ""))
        if not hits:
            raise ToolError(f'No assets matched "{args.get("query", "")}".')
        return [_quote_brief(q) for q in hits]

    async def get_history(args: dict[str, Any]) -> Any:
        symbol = args.get("symbol", "")
        interval = args.get("interval", "1h")
        bars = int(args.get("bars", 100))
        candles = market.history(symbol, interval, bars)
        if not candles:
            raise ToolError(f'Unknown symbol "{symbol}".')
        return {"symbol": symbol.upper(), "interval": interval, "candles": [vars(c) for c in candles]}

    async def get_movers(args: dict[str, Any]) -> Any:
        direction = args.get("direction", "gainers")
        limit = int(args.get("limit", 5))
        return [_quote_brief(q) for q in market.movers(direction, limit)]

    async def get_portfolio(_args: dict[str, Any]) -> Any:
        return broker.portfolio()

    async def get_positions(_args: dict[str, Any]) -> Any:
        return broker.positions()

    async def place_order(args: dict[str, Any]) -> Any:
        order = broker.place_order(
            symbol=args["symbol"],
            side=args["side"],
            type=args.get("type", "market"),
            quantity=args.get("quantity"),
            notional=args.get("notional"),
            limitPrice=args.get("limitPrice"),
            source=args.get("source", "agent"),
        )
        if order.status == "rejected":
            raise ToolError(f"Order rejected: {order.reason}")
        return vars(order)

    async def cancel_order(args: dict[str, Any]) -> Any:
        order = broker.cancel_order(args.get("orderId", ""))
        if not order:
            raise ToolError(f'No open order found matching "{args.get("orderId", "")}".')
        return vars(order)

    async def get_orders(args: dict[str, Any]) -> Any:
        return broker.orders(args.get("status"), int(args.get("limit", 25)))

    async def get_fills(args: dict[str, Any]) -> Any:
        return broker.fills(int(args.get("limit", 25)))

    async def reset_account(_args: dict[str, Any]) -> Any:
        broker.reset()
        return {"message": "Paper account reset.", "portfolio": broker.portfolio()}

    specs = [
        ToolSpec(
            "get_quote",
            "Get quotes",
            "Get real-time quotes (price, bid/ask, day change, high/low, volume) for one or more symbols. Covers stocks, ETFs, and crypto.",
            {
                "type": "object",
                "properties": {"symbols": {"type": "array", "items": {"type": "string"}}},
                "required": ["symbols"],
            },
            get_quote,
        ),
        ToolSpec(
            "search_assets",
            "Search assets",
            "Search tradable assets by ticker or company name. Returns matches with live prices.",
            {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            search_assets,
        ),
        ToolSpec(
            "get_history",
            "Get price history",
            "Get OHLCV candles for a symbol. Useful for trend analysis before trading.",
            {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "interval": {"type": "string", "enum": ["5m", "1h", "1d"]},
                    "bars": {"type": "integer"},
                },
                "required": ["symbol"],
            },
            get_history,
        ),
        ToolSpec(
            "get_movers",
            "Get market movers",
            "Get today's top gainers or losers across the tradable universe.",
            {
                "type": "object",
                "properties": {
                    "direction": {"type": "string", "enum": ["gainers", "losers"]},
                    "limit": {"type": "integer"},
                },
            },
            get_movers,
        ),
        ToolSpec(
            "get_portfolio",
            "Get portfolio",
            "Get account snapshot: equity, cash, buying power, day change, and total return.",
            {"type": "object", "properties": {}},
            get_portfolio,
        ),
        ToolSpec(
            "get_positions",
            "Get positions",
            "List all open positions with live market value and unrealized P&L.",
            {"type": "object", "properties": {}},
            get_positions,
        ),
        ToolSpec(
            "place_order",
            "Place order",
            "Place a buy or sell order. Supports market and limit orders, and fractional sizing via either quantity (shares/coins) or notional (dollar amount).",
            {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "side": {"type": "string", "enum": ["buy", "sell"]},
                    "type": {"type": "string", "enum": ["market", "limit"]},
                    "quantity": {"type": "number"},
                    "notional": {"type": "number"},
                    "limitPrice": {"type": "number"},
                },
                "required": ["symbol", "side"],
            },
            place_order,
            dangerous=True,
        ),
        ToolSpec(
            "cancel_order",
            "Cancel order",
            "Cancel an open (unfilled) order by id or id prefix.",
            {"type": "object", "properties": {"orderId": {"type": "string"}}, "required": ["orderId"]},
            cancel_order,
        ),
        ToolSpec(
            "get_orders",
            "Get orders",
            "List recent orders, optionally filtered by status (open, filled, cancelled, rejected).",
            {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["open", "filled", "cancelled", "rejected"]},
                    "limit": {"type": "integer"},
                },
            },
            get_orders,
        ),
        ToolSpec(
            "get_fills",
            "Get trade history",
            "List recent executions (fills) including realized P&L on sells.",
            {"type": "object", "properties": {"limit": {"type": "integer"}}},
            get_fills,
        ),
        ToolSpec(
            "reset_account",
            "Reset paper account",
            "Wipe the paper trading account back to its starting cash. Destructive; positions and history are cleared.",
            {"type": "object", "properties": {}},
            reset_account,
            dangerous=True,
        ),
    ]
    for spec in specs:
        reg.register(spec)

    _register_live_crypto(reg)
    return reg


def _register_live_crypto(reg: ToolRegistry) -> None:
    live = create_live_client()
    if not live:
        return

    async def rh_account(_a: dict[str, Any]) -> Any:
        return await live.get_account()

    async def rh_holdings(a: dict[str, Any]) -> Any:
        return await live.get_holdings(a.get("assetCodes"))

    async def rh_quote(a: dict[str, Any]) -> Any:
        return await live.get_best_bid_ask(a["symbols"])

    async def rh_orders(_a: dict[str, Any]) -> Any:
        return await live.get_orders()

    async def rh_place(a: dict[str, Any]) -> Any:
        if a.get("type", "market") == "limit":
            if not a.get("limitPrice"):
                raise ToolError("limitPrice is required for limit orders.")
            return await live.place_limit_order(a["symbol"], a["side"], a["assetQuantity"], a["limitPrice"])
        return await live.place_market_order(a["symbol"], a["side"], a["assetQuantity"])

    async def rh_cancel(a: dict[str, Any]) -> Any:
        return await live.cancel_order(a["orderId"])

    reg.register(ToolSpec("rh_crypto_account", "Robinhood: crypto account", "LIVE Robinhood Crypto API: authenticated crypto trading account.", {"type": "object", "properties": {}}, rh_account, dangerous=True))
    reg.register(ToolSpec("rh_crypto_holdings", "Robinhood: crypto holdings", "LIVE Robinhood Crypto API: real crypto holdings.", {"type": "object", "properties": {"assetCodes": {"type": "array", "items": {"type": "string"}}}}, rh_holdings, dangerous=True))
    reg.register(ToolSpec("rh_crypto_quote", "Robinhood: crypto best bid/ask", "LIVE Robinhood Crypto API: real best bid/ask for pairs like BTC-USD.", {"type": "object", "properties": {"symbols": {"type": "array", "items": {"type": "string"}}}, "required": ["symbols"]}, rh_quote, dangerous=True))
    reg.register(ToolSpec("rh_crypto_place_order", "Robinhood: place crypto order", "LIVE Robinhood Crypto API: place a REAL crypto order with REAL money.", {"type": "object", "properties": {"symbol": {"type": "string"}, "side": {"type": "string", "enum": ["buy", "sell"]}, "type": {"type": "string", "enum": ["market", "limit"]}, "assetQuantity": {"type": "number"}, "limitPrice": {"type": "number"}}, "required": ["symbol", "side", "assetQuantity"]}, rh_place, dangerous=True))
    reg.register(ToolSpec("rh_crypto_orders", "Robinhood: crypto orders", "LIVE Robinhood Crypto API: list real crypto orders.", {"type": "object", "properties": {}}, rh_orders, dangerous=True))
    reg.register(ToolSpec("rh_crypto_cancel_order", "Robinhood: cancel crypto order", "LIVE Robinhood Crypto API: cancel a real open crypto order by id.", {"type": "object", "properties": {"orderId": {"type": "string"}}, "required": ["orderId"]}, rh_cancel, dangerous=True))
