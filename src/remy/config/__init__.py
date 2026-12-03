# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Configuration and on-disk paths for the Remy home directory (~/.remy)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

from remy import DEFAULT_PORT


def home_dir() -> Path:
    """Root of Remy's persistent state. Override with REMY_HOME."""
    root = os.environ.get("REMY_HOME")
    path = Path(root).expanduser() if root else Path.home() / ".remy"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return home_dir() / "config.toml"


def data_dir() -> Path:
    d = home_dir() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def runs_dir() -> Path:
    d = home_dir() / "runs"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class ProviderConfig:
    default: str = "openrouter"
    # Map of provider id -> environment variable holding its API key.
    api_key_envs: dict[str, str] = field(
        default_factory=lambda: {
            "openrouter": "OPENROUTER_API_KEY",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
        }
    )
    # Optional explicit model per tier (falls back to provider defaults).
    tier_models: dict[str, str] = field(default_factory=dict)
    base_urls: dict[str, str] = field(default_factory=dict)


@dataclass
class RouterConfig:
    strategy: str = "llm_judge"  # or "rules"
    default_tier: str = "R1"
    sticky_turns: int = 5


@dataclass
class TradingConfig:
    starting_cash: float = 100_000.0
    # Orders at or above this notional (or any live-crypto order) need approval.
    approval_notional: float = 5_000.0
    require_trade_approval: bool = False


@dataclass
class GatewayConfig:
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT


@dataclass
class Config:
    provider: ProviderConfig = field(default_factory=ProviderConfig)
    router: RouterConfig = field(default_factory=RouterConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    gateway: GatewayConfig = field(default_factory=GatewayConfig)
    onboarded: bool = False

    @classmethod
    def load(cls) -> Config:
        path = config_path()
        if not path.exists():
            return cls()
        raw = tomllib.loads(path.read_text())
        return cls(
            provider=ProviderConfig(**raw.get("provider", {})),
            router=RouterConfig(**raw.get("router", {})),
            trading=TradingConfig(**raw.get("trading", {})),
            gateway=GatewayConfig(**raw.get("gateway", {})),
            onboarded=raw.get("onboarded", False),
        )

    def save(self) -> None:
        payload: dict[str, Any] = {
            "onboarded": self.onboarded,
            "provider": _asdict(self.provider),
            "router": _asdict(self.router),
            "trading": _asdict(self.trading),
            "gateway": _asdict(self.gateway),
        }
        config_path().write_text(tomli_w.dumps(payload))

    def active_api_key(self, provider: str | None = None) -> str | None:
        provider = provider or self.provider.default
        env = self.provider.api_key_envs.get(provider)
        return os.environ.get(env) if env else None


def _asdict(obj: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(obj).items()}
