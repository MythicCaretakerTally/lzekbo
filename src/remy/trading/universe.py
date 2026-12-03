# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""The tradable universe: 24 stocks, ETFs, and crypto with simulation parameters."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SymbolMeta:
    symbol: str
    name: str
    asset_class: str  # "stock" | "etf" | "crypto"
    base_price: float
    vol: float  # annualized volatility, e.g. 0.45 = 45%
    drift: float  # annualized drift


UNIVERSE: list[SymbolMeta] = [
    SymbolMeta("AAPL", "Apple", "stock", 254.3, 0.24, 0.08),
    SymbolMeta("TSLA", "Tesla", "stock", 412.6, 0.55, 0.10),
    SymbolMeta("NVDA", "NVIDIA", "stock", 172.4, 0.48, 0.18),
    SymbolMeta("MSFT", "Microsoft", "stock", 512.9, 0.22, 0.10),
    SymbolMeta("AMZN", "Amazon", "stock", 236.7, 0.30, 0.10),
    SymbolMeta("GOOGL", "Alphabet", "stock", 198.2, 0.28, 0.09),
    SymbolMeta("META", "Meta Platforms", "stock", 742.1, 0.34, 0.11),
    SymbolMeta("AMD", "Advanced Micro Devices", "stock", 164.8, 0.50, 0.08),
    SymbolMeta("NFLX", "Netflix", "stock", 1189.5, 0.32, 0.09),
    SymbolMeta("PLTR", "Palantir", "stock", 148.2, 0.62, 0.14),
    SymbolMeta("HOOD", "Robinhood Markets", "stock", 98.4, 0.58, 0.15),
    SymbolMeta("COIN", "Coinbase", "stock", 342.5, 0.60, 0.08),
    SymbolMeta("SOFI", "SoFi Technologies", "stock", 21.7, 0.55, 0.07),
    SymbolMeta("DIS", "Disney", "stock", 112.3, 0.26, 0.04),
    SymbolMeta("UBER", "Uber", "stock", 92.6, 0.35, 0.08),
    SymbolMeta("SPY", "SPDR S&P 500 ETF", "etf", 628.4, 0.14, 0.08),
    SymbolMeta("QQQ", "Invesco QQQ", "etf", 561.2, 0.18, 0.10),
    SymbolMeta("VTI", "Vanguard Total Market", "etf", 308.9, 0.13, 0.08),
    SymbolMeta("BTC", "Bitcoin", "crypto", 118450, 0.50, 0.15),
    SymbolMeta("ETH", "Ethereum", "crypto", 3620, 0.62, 0.12),
    SymbolMeta("SOL", "Solana", "crypto", 176.4, 0.80, 0.14),
    SymbolMeta("DOGE", "Dogecoin", "crypto", 0.242, 0.95, 0.05),
    SymbolMeta("XRP", "XRP", "crypto", 2.94, 0.85, 0.06),
    SymbolMeta("AVAX", "Avalanche", "crypto", 38.6, 0.85, 0.08),
]

BY_SYMBOL: dict[str, SymbolMeta] = {s.symbol: s for s in UNIVERSE}
