# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Client for the official Robinhood Crypto Trading API.

Docs: https://docs.robinhood.com/crypto/trading/

Auth model (per Robinhood docs):
  - Create API credentials at robinhood.com/account/crypto (web classic)
  - Requests are signed with an Ed25519 private key
  - Signed message: f"{api_key}{timestamp}{path}{method}{body}"
  - Headers: x-api-key, x-signature (base64), x-timestamp (unix seconds)

Robinhood only offers an official public API for CRYPTO. Stock/options endpoints
are private and unsupported, which is why this platform pairs the official crypto
client with a paper-trading engine for equities.
"""
from __future__ import annotations

import base64
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

BASE_URL = "https://trading.robinhood.com"


@dataclass
class RobinhoodCredentials:
    api_key: str
    private_key_base64: str  # base64-encoded Ed25519 seed (32 bytes) or seed+pub (64)


def credentials_from_env() -> RobinhoodCredentials | None:
    api_key = os.environ.get("ROBINHOOD_API_KEY")
    priv = os.environ.get("ROBINHOOD_PRIVATE_KEY_B64")
    if api_key and priv:
        return RobinhoodCredentials(api_key, priv)
    return None


class RobinhoodCryptoClient:
    def __init__(self, creds: RobinhoodCredentials) -> None:
        self._creds = creds
        raw = base64.b64decode(creds.private_key_base64)
        seed = raw[:32]  # accept raw 32-byte seed or 64-byte seed+public
        self._key = Ed25519PrivateKey.from_private_bytes(seed)

    def _headers(self, method: str, path: str, body: str) -> dict[str, str]:
        timestamp = str(int(time.time()))
        message = f"{self._creds.api_key}{timestamp}{path}{method}{body}"
        signature = base64.b64encode(self._key.sign(message.encode())).decode()
        return {
            "x-api-key": self._creds.api_key,
            "x-signature": signature,
            "x-timestamp": timestamp,
            "content-type": "application/json; charset=utf-8",
        }

    async def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        body = "" if payload is None else _compact_json(payload)
        async with httpx.AsyncClient(base_url=BASE_URL, timeout=20) as client:
            resp = await client.request(
                method, path, headers=self._headers(method, path, body), content=body or None
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"Robinhood API {resp.status_code}: {resp.text[:400]}")
            return resp.json()

    async def get_account(self) -> Any:
        return await self._request("GET", "/api/v1/crypto/trading/accounts/")

    async def get_holdings(self, asset_codes: list[str] | None = None) -> Any:
        qs = "?" + "&".join(f"asset_code={c}" for c in asset_codes) if asset_codes else ""
        return await self._request("GET", f"/api/v1/crypto/trading/holdings/{qs}")

    async def get_best_bid_ask(self, symbols: list[str]) -> Any:
        qs = "?" + "&".join(f"symbol={s}" for s in symbols)
        return await self._request("GET", f"/api/v1/crypto/marketdata/best_bid_ask/{qs}")

    async def get_orders(self) -> Any:
        return await self._request("GET", "/api/v1/crypto/trading/orders/")

    async def place_market_order(self, symbol: str, side: str, asset_quantity: float) -> Any:
        return await self._request(
            "POST",
            "/api/v1/crypto/trading/orders/",
            {
                "client_order_id": str(uuid.uuid4()),
                "side": side,
                "symbol": symbol,
                "type": "market",
                "market_order_config": {"asset_quantity": asset_quantity},
            },
        )

    async def place_limit_order(self, symbol: str, side: str, asset_quantity: float, limit_price: float) -> Any:
        return await self._request(
            "POST",
            "/api/v1/crypto/trading/orders/",
            {
                "client_order_id": str(uuid.uuid4()),
                "side": side,
                "symbol": symbol,
                "type": "limit",
                "limit_order_config": {
                    "asset_quantity": asset_quantity,
                    "limit_price": limit_price,
                    "time_in_force": "gtc",
                },
            },
        )

    async def cancel_order(self, order_id: str) -> Any:
        return await self._request("POST", f"/api/v1/crypto/trading/orders/{order_id}/cancel/")


def _compact_json(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, separators=(",", ":"))


def create_live_client() -> RobinhoodCryptoClient | None:
    creds = credentials_from_env()
    return RobinhoodCryptoClient(creds) if creds else None
