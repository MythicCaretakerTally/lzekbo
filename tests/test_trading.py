"""Trading engine and router unit tests."""
from __future__ import annotations

import pytest

from remy.config import Config, TradingConfig
from remy.router import RouterState, route
from remy.trading.market import MarketEngine


@pytest.fixture
def market() -> MarketEngine:
    return MarketEngine()


def test_universe_has_24_symbols(market: MarketEngine) -> None:
    assert len(market.quotes()) == 24


def test_quote_has_positive_price_and_spread(market: MarketEngine) -> None:
    q = market.quote("HOOD")
    assert q is not None
    assert q.price > 0
    assert q.bid < q.price < q.ask


def test_history_returns_requested_bars(market: MarketEngine) -> None:
    candles = market.history("BTC", "1h", 50)
    assert len(candles) == 50
    assert all(c.h >= c.l for c in candles)


def test_movers_sorted(market: MarketEngine) -> None:
    for _ in range(5):
        market.tick()
    gainers = market.movers("gainers", 3)
    assert gainers[0].changePct >= gainers[-1].changePct


def _make_broker():
    from remy.trading.broker import PaperBroker

    market = MarketEngine()
    cfg = Config()
    cfg.trading = TradingConfig(starting_cash=100_000)
    broker = PaperBroker(market, cfg)
    broker.reset()
    return market, broker


def test_market_buy_fills_and_debits_cash() -> None:
    _market, broker = _make_broker()
    order = broker.place_order("AAPL", "buy", "market", notional=1000)
    assert order.status == "filled"
    assert broker.portfolio()["cash"] < 100_000
    assert broker.positions()[0]["symbol"] == "AAPL"


def test_oversell_is_rejected() -> None:
    _market, broker = _make_broker()
    order = broker.place_order("AAPL", "sell", "market", quantity=5)
    assert order.status == "rejected"
    assert "Insufficient" in (order.reason or "")


def test_insufficient_buying_power_rejected() -> None:
    _market, broker = _make_broker()
    order = broker.place_order("BTC", "buy", "market", notional=1_000_000)
    assert order.status == "rejected"


def test_router_tiers() -> None:
    assert route("hi", RouterState()).tier == "R0"
    assert route("buy $100 of AAPL", RouterState()).tier == "R1"
    assert route("analyze the risk in my portfolio", RouterState()).tier == "R2"
    assert route("liquidate everything now", RouterState()).tier == "R3"


def test_router_complaint_bumps_tier() -> None:
    state = RouterState(active_tier="R1", last_failed=True)
    decision = route("buy $100 of AAPL", state)
    assert decision.tier == "R2"
