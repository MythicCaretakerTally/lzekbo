"""Approval queue for risky tool calls (large paper orders and all live-crypto actions)."""
from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from remy.config import Config


def _now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class Approval:
    id: str
    tool: str
    args: dict[str, Any]
    reason: str
    at: int
    status: str = "pending"  # pending | approved | denied
    _event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)


class ApprovalQueue:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._pending: dict[str, Approval] = {}
        self._listeners: list[Callable[[Approval], None]] = []

    def subscribe(self, fn: Callable[[Approval], None]) -> None:
        self._listeners.append(fn)

    def needs_approval(self, tool: str, args: dict[str, Any]) -> str | None:
        """Return a human reason if this call must be approved, else None."""
        if tool.startswith("rh_crypto_") and tool != "rh_crypto_quote" and tool != "rh_crypto_account":
            return "Live Robinhood crypto action with real money"
        if tool == "place_order":
            notional = args.get("notional")
            if notional and notional >= self._config.trading.approval_notional:
                return f"Order notional ${notional:,.0f} at or above approval threshold"
            if self._config.trading.require_trade_approval:
                return "Trade approval required by policy"
        if tool == "reset_account":
            return "Destructive: wipes the paper account"
        return None

    def pending(self) -> list[dict[str, Any]]:
        return [
            {"id": a.id, "tool": a.tool, "args": a.args, "reason": a.reason, "at": a.at, "status": a.status}
            for a in self._pending.values()
            if a.status == "pending"
        ]

    async def request(self, tool: str, args: dict[str, Any], reason: str, timeout_s: float = 300) -> bool:
        approval = Approval(id=str(uuid.uuid4()), tool=tool, args=args, reason=reason, at=_now_ms())
        self._pending[approval.id] = approval
        for fn in self._listeners:
            fn(approval)
        try:
            async with asyncio.timeout(timeout_s):
                await approval._event.wait()
        except TimeoutError:
            approval.status = "denied"
        return approval.status == "approved"

    def resolve(self, approval_id: str, approved: bool) -> Approval | None:
        approval = self._pending.get(approval_id)
        if not approval or approval.status != "pending":
            return None
        approval.status = "approved" if approved else "denied"
        approval._event.set()
        for fn in self._listeners:
            fn(approval)
        return approval
