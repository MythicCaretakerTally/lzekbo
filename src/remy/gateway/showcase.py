# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live showcase quotes for the marketing terminal — stocks/ETFs via Yahoo, crypto via CoinGecko."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

# Mixed tape for the homepage demo.
UNIVERSE: list[dict[str, str]] = [
    {"sym": "NVDA", "name": "NVIDIA", "kind": "stock", "yahoo": "NVDA"},
    {"sym": "HOOD", "name": "Robinhood", "kind": "stock", "yahoo": "HOOD"},
    {"sym": "SPY", "name": "S&P 500 ETF", "kind": "etf", "yahoo": "SPY"},
    {"sym": "QQQ", "name": "Nasdaq 100 ETF", "kind": "etf", "yahoo": "QQQ"},
    {"sym": "BTC", "name": "Bitcoin", "kind": "crypto", "yahoo": "BTC-USD", "cg": "bitcoin"},
    {"sym": "ETH", "name": "Ethereum", "kind": "crypto", "yahoo": "ETH-USD", "cg": "ethereum"},
    {"sym": "SOL", "name": "Solana", "kind": "crypto", "yahoo": "SOL-USD", "cg": "solana"},
]

_UA = "RemyShowcase/1.0 (+https://github.com/developerdotfun/remysdk)"
_CACHE_TTL = 25.0
_quotes_cache: tuple[float, list[dict[str, Any]]] | None = None
_hist_cache: dict[str, tuple[float, list[float]]] = {}


def _http_json(url: str, timeout: float = 8.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode())


def _yahoo_quote(ticker: str) -> dict[str, float] | None:
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker)
        + "?interval=1d&range=5d"
    )
    try:
        data = _http_json(url)
        result = (data.get("chart") or {}).get("result") or []
        if not result:
            return None
        meta = result[0].get("meta") or {}
        px = meta.get("regularMarketPrice") or meta.get("previousClose")
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        if px is None:
            return None
        px = float(px)
        chg = 0.0
        if prev:
            chg = ((px - float(prev)) / float(prev)) * 100.0
        return {"px": px, "chg": chg}
    except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def _coingecko_quotes(ids: list[str]) -> dict[str, dict[str, float]]:
    if not ids:
        return {}
    url = (
        "https://api.coingecko.com/api/v3/simple/price?ids="
        + ",".join(ids)
        + "&vs_currencies=usd&include_24hr_change=true"
    )
    try:
        data = _http_json(url)
        out: dict[str, dict[str, float]] = {}
        for cid, row in data.items():
            out[cid] = {"px": float(row["usd"]), "chg": float(row.get("usd_24h_change") or 0)}
        return out
    except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return {}


def fetch_quotes() -> list[dict[str, Any]]:
    global _quotes_cache
    now = time.time()
    if _quotes_cache and now - _quotes_cache[0] < _CACHE_TTL:
        return _quotes_cache[1]

    cg_ids = [u["cg"] for u in UNIVERSE if u.get("cg")]
    cg = _coingecko_quotes(cg_ids)
    out: list[dict[str, Any]] = []
    for u in UNIVERSE:
        q: dict[str, float] | None = None
        source = "yahoo"
        if u.get("cg") and u["cg"] in cg:
            q = cg[u["cg"]]
            source = "coingecko"
        if q is None:
            q = _yahoo_quote(u["yahoo"])
            source = "yahoo"
        out.append({
            "symbol": u["sym"],
            "name": u["name"],
            "kind": u["kind"],
            "yahoo": u["yahoo"],
            "price": q["px"] if q else None,
            "changePct": q["chg"] if q else None,
            "source": source if q else None,
        })
    _quotes_cache = (now, out)
    return out


def fetch_history(symbol: str, points: int = 48) -> list[float]:
    sym = symbol.upper()
    meta = next((u for u in UNIVERSE if u["sym"] == sym), None)
    if not meta:
        return []
    now = time.time()
    cached = _hist_cache.get(sym)
    if cached and now - cached[0] < _CACHE_TTL:
        return cached[1]

    ticker = meta["yahoo"]
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker)
        + "?interval=5m&range=1d"
    )
    series: list[float] = []
    try:
        data = _http_json(url)
        result = (data.get("chart") or {}).get("result") or []
        if result:
            closes = ((result[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
            series = [float(c) for c in closes if c is not None]
    except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        series = []

    if not series and meta.get("cg"):
        try:
            cg_url = f"https://api.coingecko.com/api/v3/coins/{meta['cg']}/market_chart?vs_currency=usd&days=1"
            data = _http_json(cg_url)
            prices = data.get("prices") or []
            series = [float(p[1]) for p in prices]
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            series = []

    if len(series) > points:
        step = max(1, len(series) // points)
        series = series[::step][-points:]
    _hist_cache[sym] = (now, series)
    return series
