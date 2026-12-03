# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""LLM provider layer: one schema, many backends (OpenRouter, OpenAI, Anthropic, Ollama)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from remy.config import Config


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class Turn:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)


class ProviderError(RuntimeError):
    pass


class Provider:
    """Base provider. Subclasses implement complete()."""

    id: str = "base"

    def __init__(self, api_key: str | None, base_url: str | None = None) -> None:
        self.api_key = api_key
        self.base_url = base_url

    async def complete(
        self, model: str, system: str, history: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Turn:
        raise NotImplementedError


class OpenAICompatProvider(Provider):
    """Works for OpenAI, OpenRouter, DeepSeek, Ollama, and any OpenAI-schema endpoint."""

    def __init__(self, id: str, api_key: str | None, base_url: str) -> None:
        super().__init__(api_key, base_url)
        self.id = id

    async def complete(self, model, system, history, tools) -> Turn:
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for item in history:
            messages.append(_to_openai_message(item))
        payload: dict[str, Any] = {"model": model, "messages": messages}
        if tools:
            payload["tools"] = [
                {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
                for t in tools
            ]
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        if self.id == "openrouter":
            headers["HTTP-Referer"] = "https://useagentos.dev/"
            headers["X-Title"] = "Remy Trading Agent OS"
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            if resp.status_code >= 400:
                raise ProviderError(f"{self.id} {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
        msg = data["choices"][0]["message"]
        calls = [
            ToolCall(id=tc["id"], name=tc["function"]["name"], args=_safe_json(tc["function"]["arguments"]))
            for tc in (msg.get("tool_calls") or [])
        ]
        usage = data.get("usage", {})
        return Turn(
            text=msg.get("content") or "",
            tool_calls=calls,
            usage={
                "prompt": usage.get("prompt_tokens", 0),
                "completion": usage.get("completion_tokens", 0),
            },
        )


class AnthropicProvider(Provider):
    id = "anthropic"

    async def complete(self, model, system, history, tools) -> Turn:
        messages: list[dict[str, Any]] = [_to_anthropic_message(i) for i in history]
        payload: dict[str, Any] = {"model": model, "max_tokens": 2048, "system": system, "messages": messages}
        if tools:
            payload["tools"] = [
                {"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
                for t in tools
            ]
        headers = {
            "x-api-key": self.api_key or "",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers)
            if resp.status_code >= 400:
                raise ProviderError(f"anthropic {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
        turn = Turn()
        for block in data.get("content", []):
            if block["type"] == "text":
                turn.text += block.get("text", "")
            elif block["type"] == "tool_use":
                turn.tool_calls.append(ToolCall(id=block["id"], name=block["name"], args=block.get("input", {})))
        usage = data.get("usage", {})
        turn.usage = {"prompt": usage.get("input_tokens", 0), "completion": usage.get("output_tokens", 0)}
        return turn


# Default model per provider per router tier.
TIER_MODELS: dict[str, dict[str, str]] = {
    "openrouter": {
        "R0": "openai/gpt-4o-mini",
        "R1": "openai/gpt-4o-mini",
        "R2": "anthropic/claude-3.5-sonnet",
        "R3": "anthropic/claude-3.5-sonnet",
    },
    "openai": {"R0": "gpt-4o-mini", "R1": "gpt-4o-mini", "R2": "gpt-4o", "R3": "gpt-4o"},
    "anthropic": {
        "R0": "claude-3-5-haiku-20241022",
        "R1": "claude-3-5-haiku-20241022",
        "R2": "claude-3-5-sonnet-20241022",
        "R3": "claude-3-5-sonnet-20241022",
    },
    "ollama": {"R0": "llama3.2", "R1": "llama3.2", "R2": "llama3.1", "R3": "llama3.1"},
}

BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "ollama": "http://127.0.0.1:11434/v1",
}


def build_provider(config: Config) -> Provider | None:
    """Instantiate the configured provider, or None to fall back to the builtin agent."""
    pid = config.provider.default
    api_key = config.active_api_key(pid)
    base = config.provider.base_urls.get(pid) or BASE_URLS.get(pid)
    if pid == "anthropic":
        if not api_key:
            return None
        return AnthropicProvider(api_key)
    if pid == "ollama":
        return OpenAICompatProvider("ollama", api_key or "ollama", base or BASE_URLS["ollama"])
    if not api_key or not base:
        return None
    return OpenAICompatProvider(pid, api_key, base)


def model_for_tier(config: Config, tier: str) -> str:
    override = config.provider.tier_models.get(tier)
    if override:
        return override
    table = TIER_MODELS.get(config.provider.default, TIER_MODELS["openrouter"])
    return table.get(tier, table["R1"])


def _to_openai_message(item: dict[str, Any]) -> dict[str, Any]:
    role = item["role"]
    if role == "tool":
        return {"role": "tool", "tool_call_id": item["toolCallId"], "content": item["result"][:8000]}
    if role == "assistant":
        msg: dict[str, Any] = {"role": "assistant", "content": item.get("text") or None}
        if item.get("toolCalls"):
            msg["tool_calls"] = [
                {"id": tc["id"], "type": "function", "function": {"name": tc["name"], "arguments": _dumps(tc["args"])}}
                for tc in item["toolCalls"]
            ]
        return msg
    return {"role": "user", "content": item["text"]}


def _to_anthropic_message(item: dict[str, Any]) -> dict[str, Any]:
    role = item["role"]
    if role == "user":
        return {"role": "user", "content": item["text"]}
    if role == "assistant":
        content: list[dict[str, Any]] = []
        if item.get("text"):
            content.append({"type": "text", "text": item["text"]})
        for tc in item.get("toolCalls", []):
            content.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["args"]})
        return {"role": "assistant", "content": content}
    return {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": item["toolCallId"], "content": item["result"][:8000]}],
    }


def _safe_json(s: str) -> dict[str, Any]:
    import json

    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return {}


def _dumps(v: Any) -> str:
    import json

    return json.dumps(v)
