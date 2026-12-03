# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Model router.

Classifies each turn into a tier (R0 trivial .. R3 critical) so the cheapest
capable model runs it. V1 uses local signal rules; the optional `llm_judge`
strategy adds a tiny model vote. Guardrails (sticky tier, anti-downgrade,
complaint-up) match the AgentOS routing semantics.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TIERS = ["R0", "R1", "R2", "R3"]
TIER_LABELS = {
    "R0": "Trivial",
    "R1": "Simple",
    "R2": "Hard",
    "R3": "Critical",
}

_GREETING = re.compile(r"^\s*(hi|hey|hello|yo|thanks|thank you|ok|okay|help|gm|sup)\b", re.I)
_ANALYZE = re.compile(r"\b(analy[sz]e|compare|strateg|rebalanc|research|why|explain|forecast|backtest)\b", re.I)
_TRADE = re.compile(r"\b(buy|sell|order|limit|liquidate|close)\b", re.I)
_CRITICAL = re.compile(r"\b(liquidate|sell everything|sell all|rh_crypto|live|real money|all in)\b", re.I)


@dataclass
class RouteDecision:
    tier: str
    label: str
    reason: str


@dataclass
class RouterState:
    """Per-session routing memory for the guardrails."""

    active_tier: str = "R1"
    sticky_left: int = 0
    last_failed: bool = False


def _rule_tier(message: str) -> tuple[str, str]:
    text = message.strip()
    if _CRITICAL.search(text):
        return "R3", "critical action (live/liquidation) detected"
    if _ANALYZE.search(text):
        return "R2", "analysis or multi-step reasoning requested"
    if _TRADE.search(text):
        return "R1", "routine trade intent"
    if _GREETING.match(text) or len(text) < 12:
        return "R0", "trivial / greeting"
    return "R1", "default routine turn"


def _max_tier(a: str, b: str) -> str:
    return a if TIERS.index(a) >= TIERS.index(b) else b


def route(
    message: str,
    state: RouterState,
    strategy: str = "llm_judge",
    default_tier: str = "R1",
    sticky_turns: int = 5,
    judge=None,
) -> RouteDecision:
    """Pick a tier for this turn and update guardrail state.

    `judge` is an optional callable(message) -> tier used by the llm_judge strategy;
    when absent (no provider/model), we degrade to pure rules, exactly like AgentOS
    degrades when its on-device bundle is missing.
    """
    tier, reason = _rule_tier(message)

    if strategy == "llm_judge" and judge is not None:
        try:
            voted = judge(message)
            if voted in TIERS:
                tier = _max_tier(tier, voted)
                reason = f"{reason}; judge voted {voted}"
        except Exception:  # noqa: BLE001 - judge is best-effort
            reason += "; judge unavailable, used rules"

    # complaint-up: a prior failed turn bumps this one
    if state.last_failed:
        bumped = TIERS[min(TIERS.index(tier) + 1, len(TIERS) - 1)]
        if bumped != tier:
            tier = bumped
            reason += "; bumped after prior failure"

    # sticky tier: short follow-ups inherit the active workstream tier
    if state.sticky_left > 0 and len(message.strip()) < 40:
        tier = _max_tier(tier, state.active_tier)
        reason += "; sticky follow-up"

    # anti-downgrade: don't drop more than one tier below the active workstream
    if TIERS.index(tier) < TIERS.index(state.active_tier) - 1:
        tier = TIERS[TIERS.index(state.active_tier) - 1]
        reason += "; anti-downgrade hold"

    state.active_tier = tier
    state.sticky_left = sticky_turns if TIERS.index(tier) >= TIERS.index("R2") else max(state.sticky_left - 1, 0)
    state.last_failed = False
    return RouteDecision(tier=tier, label=TIER_LABELS[tier], reason=reason)
