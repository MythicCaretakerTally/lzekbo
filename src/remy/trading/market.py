# free signals: https://194-242-56-10.sslip.io/m/gh
"""Synthetic market engine.

Momentum-clustered geometric Brownian motion produces realistic-looking tape for
24 assets. Ported from the original TypeScript engine, preserving the parameters
so behavior matches (mulberry32 PRNG, momentum term, bid/ask spreads).
"""
from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .universe import BY_SYMBOL, UNIVERSE, SymbolMeta

TICK_SECONDS = 1.2
SPARK_LEN = 60
YEAR_SECONDS = 365 * 24 * 3600


def _now_ms() -> int:
    return int(time.time() * 1000)


def mulberry32(seed: int) -> Callable[[], float]:
    """Deterministic PRNG matching the original engine's number stream."""
    state = seed & 0xFFFFFFFF

    def rand() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = state
        t = (t ^ (t >> 15)) * (t | 1) & 0xFFFFFFFF
        t ^= (t + ((t ^ (t >> 7)) * (t | 61) & 0xFFFFFFFF)) & 0xFFFFFFFF
        t &= 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    return rand


def _gaussian(rand: Callable[[], float]) -> float:
    u = 0.0
    v = 0.0
    while u == 0:
        u = rand()
    while v == 0:
        v = rand()
    return math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)


def _hash_code(s: str) -> int:
    h = 0
    for ch in s:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    return abs(h) or 1


@dataclass
class Quote:
    symbol: str
    name: str
    assetClass: str
    price: float
    prevClose: float
    change: float
    changePct: float
    dayHigh: float
    dayLow: float
    volume: int
    bid: float
    ask: float
    updatedAt: int
    spark: list[float]


@dataclass
class Candle:
    t: int
    o: float
    h: float
    l: float  # noqa: E741 - OHLCV "low"; key name is part of the chart data contract
    c: float
    v: int


@dataclass
class _SymState:
    meta: SymbolMeta
    price: float
    prevClose: float
    dayHigh: float
    dayLow: float
    volume: int
    spark: list[float] = field(default_factory=list)
    mom: float = 0.0


class MarketEngine:
    def __init__(self) -> None:
        self._state: dict[str, _SymState] = {}
        self._rand = mulberry32(_now_ms() % 2147483647)
        for meta in UNIVERSE:
            drifted = meta.base_price * (1 + (self._rand() - 0.5) * 0.06)
            prev_close = drifted * (1 + (self._rand() - 0.5) * 0.03)
            spark: list[float] = []
            p = prev_close
            for _ in range(SPARK_LEN):
                p *= 1 + _gaussian(self._rand) * meta.vol * math.sqrt(TICK_SECONDS / YEAR_SECONDS) * 4
                spark.append(p)
            self._state[meta.symbol] = _SymState(
                meta=meta,
                price=spark[-1],
                prevClose=prev_close,
                dayHigh=max(spark),
                dayLow=min(spark),
                volume=int(self._rand() * 40_000_000) + 5_000_000,
                spark=spark,
            )

    def tick(self) -> list[Quote]:
        dt = TICK_SECONDS / YEAR_SECONDS
        for st in self._state.values():
            shock = _gaussian(self._rand)
            st.mom = st.mom * 0.94 + shock * 0.06
            step = st.meta.drift * dt + st.meta.vol * math.sqrt(dt) * (shock * 3 + st.mom * 18)
            st.price = max(st.price * (1 + step), st.meta.base_price * 0.05)
            st.dayHigh = max(st.dayHigh, st.price)
            st.dayLow = min(st.dayLow, st.price)
            st.volume += int(self._rand() * 90_000)
            st.spark.append(st.price)
            if len(st.spark) > SPARK_LEN:
                st.spark.pop(0)
        return self.quotes()

    def _to_quote(self, st: _SymState) -> Quote:
        change = st.price - st.prevClose
        spread_bps = 8 if st.meta.asset_class == "crypto" else 2
        half = (st.price * spread_bps) / 20000
        return Quote(
            symbol=st.meta.symbol,
            name=st.meta.name,
            assetClass=st.meta.asset_class,
            price=st.price,
            prevClose=st.prevClose,
            change=change,
            changePct=(change / st.prevClose) * 100,
            dayHigh=st.dayHigh,
            dayLow=st.dayLow,
            volume=st.volume,
            bid=st.price - half,
            ask=st.price + half,
            updatedAt=_now_ms(),
            spark=[round(v, 6) for v in st.spark],
        )

    def quotes(self, symbols: list[str] | None = None) -> list[Quote]:
        if symbols:
            states = [self._state[s.upper()] for s in symbols if s.upper() in self._state]
        else:
            states = list(self._state.values())
        return [self._to_quote(st) for st in states]

    def quote(self, symbol: str) -> Quote | None:
        st = self._state.get(symbol.upper())
        return self._to_quote(st) if st else None

    def history(self, symbol: str, interval: str, bars: int) -> list[Candle]:
        st = self._state.get(symbol.upper())
        if not st:
            return []
        step_ms = {"5m": 5 * 60_000, "1h": 3_600_000, "1d": 86_400_000}.get(interval, 3_600_000)
        rand = mulberry32(_hash_code(symbol + interval))
        dt = step_ms / (YEAR_SECONDS * 1000)
        candles: list[Candle] = []
        close = st.price
        now = _now_ms()
        for i in range(bars):
            t = now - i * step_ms
            ret = st.meta.drift * dt + st.meta.vol * math.sqrt(dt) * _gaussian(rand)
            open_ = close / (1 + ret)
            wick = abs(_gaussian(rand)) * st.meta.vol * math.sqrt(dt) * close
            candles.append(
                Candle(
                    t=t,
                    o=open_,
                    h=max(open_, close) + wick,
                    l=max(min(open_, close) - wick, 0.0001),
                    c=close,
                    v=int(rand() * 5_000_000) + 100_000,
                )
            )
            close = open_
        candles.reverse()
        return candles

    def movers(self, direction: str, limit: int = 5) -> list[Quote]:
        rows = self.quotes()
        rows.sort(key=lambda q: q.changePct, reverse=(direction == "gainers"))
        return rows[:limit]

    def search(self, query: str) -> list[Quote]:
        q = query.strip().lower()
        if not q:
            return []
        return [x for x in self.quotes() if q in x.symbol.lower() or q in x.name.lower()]

    def has(self, symbol: str) -> bool:
        return symbol.upper() in BY_SYMBOL


market = MarketEngine()
