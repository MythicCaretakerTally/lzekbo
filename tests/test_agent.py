"""Builtin agent and MCP registry tests (no LLM key required)."""
from __future__ import annotations

import json

import pytest

from remy.config import Config, TradingConfig
from remy.mcp.tools import build_registry
from remy.runtime import Runtime
from remy.trading.broker import PaperBroker
from remy.trading.market import MarketEngine
from remy.turn.builtin import extract_symbols, parse_amount, run_builtin_agent


def _runtime() -> Runtime:
    market = MarketEngine()
    cfg = Config()
    cfg.trading = TradingConfig(starting_cash=100_000)
    broker = PaperBroker(market, cfg)
    broker.reset()
    rt = Runtime(config=cfg, broker=broker)
    # Runtime.market is a module-level singleton passthrough; keep broker's market in sync.
    return rt


def test_parse_amount_handles_k_suffix() -> None:
    assert parse_amount("1k") == 1000
    assert parse_amount("$2,500") == 2500


def test_extract_symbols_ignores_stopwords() -> None:
    assert extract_symbols("buy $500 of the top AAPL") == ["AAPL"]
    assert "BUY" not in extract_symbols("buy TSLA")


def test_registry_exposes_core_tools() -> None:
    reg = build_registry(_runtime())
    names = {s.name for s in reg.list()}
    assert {"get_quote", "place_order", "get_portfolio", "reset_account"} <= names


@pytest.mark.asyncio
async def test_registry_place_order_and_portfolio() -> None:
    reg = build_registry(_runtime())
    result = await reg.call("place_order", {"symbol": "HOOD", "side": "buy", "notional": 500})
    assert result.ok
    pf = await reg.call("get_portfolio", {})
    assert json.loads(pf.text)["cash"] < 100_000


@pytest.mark.asyncio
async def test_builtin_agent_buys_via_tools() -> None:
    reg = build_registry(_runtime())

    async def call(name, args):
        raw = (await reg.call(name, args)).text
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw

    reply = await run_builtin_agent("buy $1000 of AAPL", call)
    assert "Filled" in reply
    positions = await call("get_positions", {})
    assert any(p["symbol"] == "AAPL" for p in positions)
