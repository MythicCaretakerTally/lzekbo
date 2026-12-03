# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Paper trading broker.

$100k simulated account with fractional shares, notional (dollar) orders, resting
limit orders worked against the live tape, realized P&L, and JSON persistence.
Ported from the original TypeScript broker.
"""
from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from remy.config import Config, data_dir

from .market import MarketEngine


def _now_ms() -> int:
    return int(time.time() * 1000)


def _new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class Order:
    id: str
    symbol: str
    side: str  # buy | sell
    type: str  # market | limit
    quantity: float
    status: str  # open | filled | cancelled | rejected
    createdAt: int
    source: str  # agent | manual
    limitPrice: float | None = None
    notional: float | None = None
    filledAt: int | None = None
    fillPrice: float | None = None
    reason: str | None = None


@dataclass
class Fill:
    id: str
    orderId: str
    symbol: str
    side: str
    quantity: float
    price: float
    at: int
    source: str
    realizedPnl: float | None = None


@dataclass
class Position:
    symbol: str
    quantity: float
    avgCost: float


@dataclass
class _State:
    cash: float
    startingCash: float
    dayOpenEquity: float
    positions: dict[str, Position] = field(default_factory=dict)
    orders: list[Order] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    equityCurve: list[dict[str, float]] = field(default_factory=list)


class PaperBroker:
    def __init__(self, market: MarketEngine, config: Config) -> None:
        self._market = market
        self._starting = config.trading.starting_cash
        self._file = data_dir() / "broker.json"
        self._listeners: list[Callable[[str, Any], None]] = []
        self._state = self._load()

    # ---- persistence ----

    def _fresh(self) -> _State:
        return _State(cash=self._starting, startingCash=self._starting, dayOpenEquity=self._starting)

    def _load(self) -> _State:
        try:
            raw = json.loads(self._file.read_text())
            return _State(
                cash=raw["cash"],
                startingCash=raw.get("startingCash", self._starting),
                dayOpenEquity=raw.get("dayOpenEquity", raw["cash"]),
                positions={k: Position(**v) for k, v in raw.get("positions", {}).items()},
                orders=[Order(**o) for o in raw.get("orders", [])],
                fills=[Fill(**f) for f in raw.get("fills", [])],
                equityCurve=raw.get("equityCurve", []),
            )
        except (OSError, KeyError, json.JSONDecodeError):
            return self._fresh()

    def flush(self) -> None:
        payload = {
            "cash": self._state.cash,
            "startingCash": self._state.startingCash,
            "dayOpenEquity": self._state.dayOpenEquity,
            "positions": {k: asdict(v) for k, v in self._state.positions.items()},
            "orders": [asdict(o) for o in self._state.orders],
            "fills": [asdict(f) for f in self._state.fills],
            "equityCurve": self._state.equityCurve,
        }
        self._file.write_text(json.dumps(payload))

    # ---- events ----

    def subscribe(self, fn: Callable[[str, Any], None]) -> None:
        self._listeners.append(fn)

    def _emit(self, event: str, data: Any) -> None:
        for fn in self._listeners:
            fn(event, data)

    def _changed(self) -> None:
        self.flush()
        self._emit("change", None)

    # ---- trading ----

    def reset(self) -> None:
        self._state = self._fresh()
        self._changed()

    def place_order(
        self,
        symbol: str,
        side: str,
        type: str = "market",
        quantity: float | None = None,
        notional: float | None = None,
        limitPrice: float | None = None,
        source: str = "agent",
    ) -> Order:
        symbol = symbol.upper()
        quote = self._market.quote(symbol)

        def reject(reason: str) -> Order:
            order = Order(
                id=_new_id(),
                symbol=symbol,
                side=side,
                type=type,
                quantity=quantity or 0,
                status="rejected",
                createdAt=_now_ms(),
                source=source,
                limitPrice=limitPrice,
                notional=notional,
                reason=reason,
            )
            self._state.orders.insert(0, order)
            self._changed()
            return order

        if not quote:
            return reject(f'Unknown symbol "{symbol}". Use search_assets to find tradable symbols.')
        if type == "limit" and (limitPrice is None or limitPrice <= 0):
            return reject("Limit orders require a positive limitPrice.")

        qty = quantity or 0.0
        if not qty and notional:
            ref = limitPrice if type == "limit" and limitPrice else quote.ask
            qty = notional / ref
        qty = round(qty, 8)
        if qty <= 0:
            return reject("Provide a positive quantity or notional (dollar amount).")

        if side == "sell":
            held = self._state.positions[symbol].quantity if symbol in self._state.positions else 0.0
            if qty > held + 1e-9:
                return reject(f"Insufficient shares: you hold {held} {symbol}, tried to sell {qty}.")

        order = Order(
            id=_new_id(),
            symbol=symbol,
            side=side,
            type=type,
            quantity=qty,
            status="open",
            createdAt=_now_ms(),
            source=source,
            limitPrice=limitPrice,
            notional=notional,
        )

        if type == "market":
            px = quote.ask if side == "buy" else quote.bid
            err = self._try_fill(order, px)
            if err:
                order.status = "rejected"
                order.reason = err
        else:
            marketable = (side == "buy" and quote.ask <= limitPrice) or (
                side == "sell" and quote.bid >= limitPrice
            )
            if marketable:
                err = self._try_fill(order, limitPrice)  # type: ignore[arg-type]
                if err:
                    order.status = "rejected"
                    order.reason = err

        self._state.orders.insert(0, order)
        del self._state.orders[500:]
        self._changed()
        return order

    def _try_fill(self, order: Order, price: float) -> str | None:
        cost = price * order.quantity
        if order.side == "buy" and cost > self._state.cash + 1e-6:
            return f"Insufficient buying power: need ${cost:.2f}, have ${self._state.cash:.2f}."

        pos = self._state.positions.get(order.symbol, Position(order.symbol, 0.0, 0.0))
        realized: float | None = None

        if order.side == "buy":
            self._state.cash -= cost
            new_qty = pos.quantity + order.quantity
            pos.avgCost = (pos.avgCost * pos.quantity + cost) / new_qty
            pos.quantity = new_qty
        else:
            self._state.cash += cost
            realized = (price - pos.avgCost) * order.quantity
            pos.quantity = round(pos.quantity - order.quantity, 8)

        if pos.quantity <= 1e-9:
            self._state.positions.pop(order.symbol, None)
        else:
            self._state.positions[order.symbol] = pos

        order.status = "filled"
        order.filledAt = _now_ms()
        order.fillPrice = price

        fill = Fill(
            id=_new_id(),
            orderId=order.id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=price,
            at=_now_ms(),
            source=order.source,
            realizedPnl=realized,
        )
        self._state.fills.insert(0, fill)
        del self._state.fills[500:]
        self._emit("fill", fill)
        return None

    def cancel_order(self, order_id: str) -> Order | None:
        for order in self._state.orders:
            if (order.id == order_id or order.id.startswith(order_id)) and order.status == "open":
                order.status = "cancelled"
                self._changed()
                return order
        return None

    def on_tick(self) -> None:
        """Work resting limit orders against the fresh tape."""
        touched = False
        for order in self._state.orders:
            if order.status != "open" or order.type != "limit":
                continue
            quote = self._market.quote(order.symbol)
            if not quote:
                continue
            marketable = (order.side == "buy" and quote.ask <= order.limitPrice) or (
                order.side == "sell" and quote.bid >= order.limitPrice
            )
            if marketable:
                err = self._try_fill(order, order.limitPrice)  # type: ignore[arg-type]
                if err:
                    order.status = "rejected"
                    order.reason = err
                touched = True
        if touched:
            self._changed()

    def record_equity(self) -> None:
        snap = self.portfolio()
        self._state.equityCurve.append({"t": _now_ms(), "v": snap["equity"]})
        if len(self._state.equityCurve) > 2000:
            self._state.equityCurve = self._state.equityCurve[-2000:]

    # ---- reads ----

    def positions(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for p in self._state.positions.values():
            q = self._market.quote(p.symbol)
            price = q.price if q else p.avgCost
            market_value = price * p.quantity
            unrealized = (price - p.avgCost) * p.quantity
            out.append(
                {
                    "symbol": p.symbol,
                    "name": q.name if q else p.symbol,
                    "quantity": p.quantity,
                    "avgCost": p.avgCost,
                    "price": price,
                    "marketValue": market_value,
                    "unrealizedPnl": unrealized,
                    "unrealizedPnlPct": (unrealized / (p.avgCost * p.quantity)) * 100 if p.avgCost > 0 else 0,
                    "dayChangePct": q.changePct if q else 0,
                }
            )
        return out

    def portfolio(self) -> dict[str, Any]:
        market_value = sum(p["marketValue"] for p in self.positions())
        equity = self._state.cash + market_value
        day_change = equity - self._state.dayOpenEquity
        total_return = equity - self._state.startingCash
        return {
            "cash": self._state.cash,
            "equity": equity,
            "marketValue": market_value,
            "buyingPower": self._state.cash,
            "dayChange": day_change,
            "dayChangePct": (day_change / self._state.dayOpenEquity) * 100 if self._state.dayOpenEquity else 0,
            "totalReturn": total_return,
            "totalReturnPct": (total_return / self._state.startingCash) * 100,
            "startingCash": self._state.startingCash,
        }

    def orders(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        rows = [o for o in self._state.orders if status is None or o.status == status]
        return [asdict(o) for o in rows[:limit]]

    def fills(self, limit: int = 50) -> list[dict[str, Any]]:
        return [asdict(f) for f in self._state.fills[:limit]]

    def equity_curve(self) -> list[dict[str, float]]:
        return self._state.equityCurve
