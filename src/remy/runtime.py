# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Shared runtime singletons and the background tick loop.

Everything (gateway, CLI, MCP server, turn loop) reads from this one runtime so
paper state and market tape stay consistent across every surface.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from remy.config import Config
from remy.trading.broker import PaperBroker
from remy.trading.market import market
from remy.trading.robinhood import create_live_client


def _now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class ActivityEvent:
    id: str
    tool: str
    args: Any
    resultPreview: str
    ok: bool
    ms: int
    at: int


class ActivityBus:
    """Records every MCP tool invocation from any client for the live log."""

    def __init__(self) -> None:
        self.events: deque[ActivityEvent] = deque(maxlen=200)
        self._listeners: list[Callable[[ActivityEvent], None]] = []

    def subscribe(self, fn: Callable[[ActivityEvent], None]) -> None:
        self._listeners.append(fn)

    def record(self, tool: str, args: Any, result: Any, ok: bool, ms: int) -> ActivityEvent:
        preview = result if isinstance(result, str) else _json(result)
        event = ActivityEvent(
            id=str(uuid.uuid4()),
            tool=tool,
            args=args,
            resultPreview=preview[:220] + ("…" if len(preview) > 220 else ""),
            ok=ok,
            ms=ms,
            at=_now_ms(),
        )
        self.events.appendleft(event)
        for fn in self._listeners:
            fn(event)
        return event


@dataclass
class Runtime:
    config: Config
    broker: PaperBroker
    activity: ActivityBus = field(default_factory=ActivityBus)
    live_mode: bool = False
    _task: asyncio.Task | None = None
    _tick_listeners: list[Callable[[list[Any]], None]] = field(default_factory=list)

    @property
    def market(self):  # noqa: ANN201 - simple passthrough
        return market

    def on_tick(self, fn: Callable[[list[Any]], None]) -> None:
        self._tick_listeners.append(fn)

    async def _loop(self) -> None:
        last_equity = time.time()
        while True:
            await asyncio.sleep(1.2)
            quotes = market.tick()
            self.broker.on_tick()
            if time.time() - last_equity > 5:
                self.broker.record_equity()
                last_equity = time.time()
            for fn in self._tick_listeners:
                fn(quotes)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None


def _json(value: Any) -> str:
    import json

    try:
        return json.dumps(value, default=str)
    except (TypeError, ValueError):
        return str(value)


_runtime: Runtime | None = None


def get_runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        config = Config.load()
        broker = PaperBroker(market, config)
        _runtime = Runtime(config=config, broker=broker, live_mode=create_live_client() is not None)
    return _runtime
