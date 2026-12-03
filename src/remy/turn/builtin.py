"""Builtin deterministic agent.

Runs when no LLM provider key is configured. Parses trading intents from natural
language and executes REAL MCP tool calls through the same registry the LLM path
uses. Ported from the original TypeScript intent engine.
"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

CallTool = Callable[[str, dict[str, Any]], Awaitable[Any]]

STOPWORDS = {
    "THE", "OF", "AND", "FOR", "WITH", "BUY", "SELL", "SHARES", "SHARE", "STOCK", "STOCKS", "COINS",
    "WORTH", "AT", "TO", "ME", "MY", "A", "AN", "IN", "ON", "IS", "WHAT", "WHATS", "HOW", "MUCH",
    "PRICE", "QUOTE", "SHOW", "GET", "TOP", "GAINER", "LOSER", "MARKET", "LIMIT", "ORDER", "PLEASE",
    "NOW", "TODAY", "ALL", "IT", "SOME", "DOLLARS", "USD", "CHART", "ABOUT", "TELL", "THEN", "DO",
    "CAN", "YOU", "I", "AM", "ARE", "WAS", "BE", "THIS", "THAT", "OR", "NOT", "NO", "YES", "OK",
    "JUST", "INTO", "FROM", "MORE", "LESS", "HALF", "REST", "TREND", "MOVE", "HOT", "GO", "UP",
    "DOWN", "WEEK", "DAY", "K",
}


def usd(v: float) -> str:
    digits = 4 if abs(v) < 1 else 2
    return f"${v:,.{digits}f}"


def pct(v: float) -> str:
    return f"{'+' if v >= 0 else ''}{v:.2f}%"


def qty(v: float) -> str:
    fixed = f"{v:.6f}" if abs(v) < 1 else f"{v:.4f}"
    return str(float(fixed))


def parse_amount(raw: str) -> float:
    n = float(re.sub(r"[$,]", "", raw).strip().rstrip("kK"))
    return n * 1000 if raw.strip().lower().endswith("k") else n


def extract_symbols(text: str) -> list[str]:
    tokens = re.split(r"[^A-Z$]+", text.upper())
    seen: list[str] = []
    for t in tokens:
        sym = t.replace("$", "")
        if re.fullmatch(r"[A-Z]{1,6}", sym) and sym not in STOPWORDS and sym not in seen:
            seen.append(sym)
    return seen


async def run_builtin_agent(text: str, call: CallTool) -> str:
    lower = text.strip().lower()

    if re.match(r"^(help|what can you do|hi|hello|hey)\b", lower):
        return (
            "I'm Remy's trading agent. I execute every request through real MCP tool calls. Try:\n\n"
            "- `buy $1000 of AAPL` / `sell 5 shares of TSLA` / `buy $500 of BTC`\n"
            "- `buy $2k of the top gainer` / `limit buy 10 NVDA at $150`\n"
            "- `what are today's movers` / `quote HOOD` / `analyze TSLA`\n"
            "- `show my portfolio` / `positions` / `orders` / `fills`\n"
            "- `sell everything` / `cancel <order id>` / `reset my account`\n\n"
            "Add an `OPENROUTER_API_KEY` (or OpenAI/Anthropic) via `remy onboard` to upgrade me to a full LLM strategist."
        )

    if re.search(r"reset.*(account|portfolio)|start over", lower):
        await call("reset_account", {})
        return "Done — paper account reset. Clean slate."

    if re.search(r"sell (everything|all|it all)|liquidate|close all", lower):
        positions = await call("get_positions", {})
        if not positions:
            return "Nothing to sell — you have no open positions."
        lines = []
        for p in positions:
            order = await call("place_order", {"symbol": p["symbol"], "side": "sell", "type": "market", "quantity": p["quantity"]})
            lines.append(f"- Sold {qty(order['quantity'])} **{p['symbol']}** @ {usd(order['fillPrice'])}")
        pf = await call("get_portfolio", {})
        return f"Liquidated {len(positions)} position(s):\n" + "\n".join(lines) + f"\n\nCash balance: **{usd(pf['cash'])}**."

    cancel = re.search(r"cancel\s+(?:order\s+)?([a-f0-9-]{4,})", lower)
    if cancel:
        order = await call("cancel_order", {"orderId": cancel.group(1)})
        return f"Cancelled the open {order['side']} order on **{order['symbol']}**."

    side_match = re.search(r"\b(buy|sell)\b", lower)
    if side_match:
        return await _handle_trade(text, lower, side_match.group(1), call)

    if re.search(r"mover|gainer|loser|market (today|now)|what.?s (hot|moving)", lower):
        both = not re.search(r"gainer|loser", lower)
        direction = "losers" if re.search(r"loser", lower) else "gainers"

        def fmt(rows):
            return "\n".join(f"- **{m['symbol']}** {usd(m['price'])} ({pct(m['changePct'])})" for m in rows)

        if both:
            g = await call("get_movers", {"direction": "gainers", "limit": 4})
            losers = await call("get_movers", {"direction": "losers", "limit": 4})
            return f"**Top gainers**\n{fmt(g)}\n\n**Top losers**\n{fmt(losers)}"
        rows = await call("get_movers", {"direction": direction, "limit": 4})
        return f"**Top {direction}**\n{fmt(rows)}"

    if re.search(r"portfolio|balance|account|equity|buying power|how am i doing|p&?l|pnl", lower):
        pf = await call("get_portfolio", {})
        positions = await call("get_positions", {})
        if positions:
            positions.sort(key=lambda p: p["marketValue"], reverse=True)
            pos_lines = "\n".join(
                f"- **{p['symbol']}** · {qty(p['quantity'])} · {usd(p['marketValue'])} · "
                f"{'▲' if p['unrealizedPnl'] >= 0 else '▼'} {usd(p['unrealizedPnl'])} ({pct(p['unrealizedPnlPct'])})"
                for p in positions
            )
        else:
            pos_lines = "_No open positions._"
        return (
            f"**Equity {usd(pf['equity'])}** · today {pct(pf['dayChangePct'])} ({usd(pf['dayChange'])}) · "
            f"all-time {pct(pf['totalReturnPct'])}\n"
            f"Cash {usd(pf['cash'])} · invested {usd(pf['marketValue'])}\n\n**Positions**\n{pos_lines}"
        )

    if re.search(r"position|holding", lower):
        positions = await call("get_positions", {})
        if not positions:
            return "No open positions. Try `buy $1000 of the top gainer`."
        positions.sort(key=lambda p: p["marketValue"], reverse=True)
        return "\n".join(
            f"- **{p['symbol']}** {qty(p['quantity'])} @ avg {usd(p['avgCost'])} → now {usd(p['price'])} · "
            f"{usd(p['marketValue'])} · {pct(p['unrealizedPnlPct'])}"
            for p in positions
        )

    if re.search(r"\border|working|pending\b", lower):
        orders = await call("get_orders", {"limit": 8})
        if not orders:
            return "No orders yet."
        return "\n".join(
            f"- {o['side'].upper()} {qty(o['quantity'])} **{o['symbol']}** {o['type']} · {o['status']}"
            f"{(' @ ' + usd(o['fillPrice'])) if o.get('fillPrice') else ((' lmt ' + usd(o['limitPrice'])) if o.get('limitPrice') else '')}"
            f" · `{o['id'][:8]}`"
            for o in orders
        )

    if re.search(r"fill|trade history|executions", lower):
        fills = await call("get_fills", {"limit": 8})
        if not fills:
            return "No executions yet."
        return "\n".join(
            f"- {f['side'].upper()} {qty(f['quantity'])} **{f['symbol']}** @ {usd(f['price'])}"
            f"{(' · realized ' + usd(f['realizedPnl'])) if f.get('realizedPnl') is not None else ''}"
            for f in fills
        )

    if re.search(r"analy[sz]e|chart|trend|history", lower):
        return await _handle_analyze(text, call)

    syms = extract_symbols(text)
    if syms:
        quotes = await call("get_quote", {"symbols": syms[:6]})
        if quotes:
            return "\n".join(
                f"**{q['symbol']}** ({q['name']}) — {usd(q['price'])} · {pct(q['changePct'])} today · "
                f"H {usd(q['dayHigh'])} L {usd(q['dayLow'])}"
                for q in quotes
            )

    return (
        "I didn't catch a trading intent there. Try `help` to see what I can do — "
        "or add an LLM API key via `remy onboard` for free-form conversation."
    )


async def _handle_trade(text: str, lower: str, side: str, call: CallTool) -> str:
    limit_match = re.search(r"(?:at|@)\s*\$?([\d,]+(?:\.\d+)?)", lower)
    order_type = "limit" if ("limit" in lower or limit_match) else "market"
    limit_price = parse_amount(limit_match.group(1)) if limit_match else None

    mover = re.search(r"top\s+(gainer|loser)|biggest\s+(gainer|loser)", lower)
    if mover:
        direction = "gainers" if (mover.group(1) or mover.group(2)) == "gainer" else "losers"
        movers = await call("get_movers", {"direction": direction, "limit": 1})
        symbol = movers[0]["symbol"] if movers else None
    else:
        syms = extract_symbols(text)
        symbol = syms[0] if syms else None

    if not symbol:
        return "Which symbol? e.g. `buy $500 of AAPL` or `buy $1k of the top gainer`."

    args: dict[str, Any] = {"symbol": symbol, "side": side, "type": order_type}
    if order_type == "limit":
        args["limitPrice"] = limit_price

    notional_match = re.search(r"\$\s?([\d,]+(?:\.\d+)?\s*k?)", text, re.I)
    qty_match = re.search(r"\b([\d.]+)\s*(?:shares?|coins?|units?)\b", lower)

    if notional_match and not (limit_match and notional_match.group(0).strip().lstrip("$") == limit_match.group(1)):
        args["notional"] = parse_amount(notional_match.group(1))
    elif qty_match:
        args["quantity"] = float(qty_match.group(1))
    else:
        num = re.search(r"\b(?:buy|sell)\s+([\d.]+)\b", lower)
        if num:
            args["quantity"] = float(num.group(1))
        else:
            return f"How much {symbol}? Give me dollars (`{side} $500 of {symbol}`) or shares (`{side} 3 shares of {symbol}`)."

    order = await call("place_order", args)
    if order["status"] == "filled":
        total = order["quantity"] * order["fillPrice"]
        return f"**Filled** — {side} {qty(order['quantity'])} {symbol} @ {usd(order['fillPrice'])} (total {usd(total)})."
    if order["status"] == "open":
        return (
            f"**Working** — {side} {qty(order['quantity'])} {symbol}, limit {usd(order['limitPrice'])}. "
            f"It will fill automatically when the tape gets there. Order id `{order['id'][:8]}`."
        )
    return f"Order rejected: {order.get('reason')}"


async def _handle_analyze(text: str, call: CallTool) -> str:
    import math

    syms = extract_symbols(text)
    if not syms:
        return "Analyze what? e.g. `analyze TSLA`."
    symbol = syms[0]
    hist = await call("get_history", {"symbol": symbol, "interval": "1h", "bars": 168})
    quotes = await call("get_quote", {"symbols": [symbol]})
    q = quotes[0]
    closes = [c["c"] for c in hist["candles"]]
    first = closes[0]
    week_ret = ((q["price"] - first) / first) * 100
    hi = max(c["h"] for c in hist["candles"])
    lo = min(c["l"] for c in hist["candles"])
    rets = [math.log(closes[i + 1] / closes[i]) for i in range(len(closes) - 1)]
    vol = (sum(r * r for r in rets) / len(rets)) ** 0.5 * math.sqrt(24 * 365) * 100 if rets else 0
    trend = (
        "Momentum is positive on the week."
        if week_ret > 2
        else "Downtrend on the week — size accordingly."
        if week_ret < -2
        else "Range-bound on the week."
    )
    return (
        f"**{q['name']} ({q['symbol']})** — {usd(q['price'])} ({pct(q['changePct'])} today)\n\n"
        f"- 7-day return: **{pct(week_ret)}**\n"
        f"- 7-day range: {usd(lo)} – {usd(hi)}\n"
        f"- Annualized volatility (1h bars): ~{vol:.0f}%\n"
        f"- Book: bid {usd(q['bid'])} / ask {usd(q['ask'])}\n\n{trend}"
    )
