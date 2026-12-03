# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""TurnRunner — the one engine behind CLI, control UI, and terminal chat.

Message lifecycle: user turn -> router picks a tier/model -> provider tool-calling
loop (or builtin intent engine) -> tools execute (with approval gates) -> reply.
Emits streaming events so every surface can render tool chips live.
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from remy.approvals import ApprovalQueue
from remy.config import Config
from remy.mcp.tools import ToolRegistry
from remy.memory import memory
from remy.providers import Provider, Turn, build_provider, model_for_tier
from remy.router import RouterState, route
from remy.runtime import Runtime
from remy.sessions import ChatMessage, SessionStore, ToolStep, _now_ms
from remy.turn.builtin import run_builtin_agent

SYSTEM_PROMPT = """You are Remy, an elite trading agent operating a Robinhood-style brokerage through MCP tools.

Rules:
- Use tools for EVERYTHING market- or account-related. Never invent prices or balances.
- To buy by dollar amount, pass "notional" directly to place_order.
- After placing orders, report the actual fill price and quantity from the tool result.
- Be concise and precise: short sentences, real numbers, markdown for structure (bold tickers, bullet lists).
- Format money like $1,234.56 and percentages like +1.23%.
- You trade a paper account unless live Robinhood crypto tools (rh_crypto_*) are present."""

MAX_TOOL_ROUNDS = 8
EventSink = Callable[[str, ChatMessage], None]


class TurnRunner:
    def __init__(
        self,
        runtime: Runtime,
        registry: ToolRegistry,
        store: SessionStore,
        approvals: ApprovalQueue,
        config: Config,
    ) -> None:
        self.runtime = runtime
        self.registry = registry
        self.store = store
        self.approvals = approvals
        self.config = config
        self.provider: Provider | None = build_provider(config)
        self._router_states: dict[str, RouterState] = {}
        self._sinks: list[EventSink] = []

    @property
    def provider_info(self) -> dict[str, str]:
        if self.provider:
            return {"kind": self.provider.id, "model": model_for_tier(self.config, "R1")}
        return {"kind": "builtin", "model": "remy-rules-v1"}

    def subscribe(self, sink: EventSink) -> None:
        self._sinks.append(sink)

    def _emit(self, event: str, message: ChatMessage) -> None:
        for sink in self._sinks:
            sink(event, message)

    def _tools_for_llm(self) -> list[dict[str, Any]]:
        return [
            {"name": s.name, "description": s.description, "input_schema": s.input_schema}
            for s in self.registry.list()
        ]

    async def _run_tool(self, message: ChatMessage, name: str, args: dict[str, Any]) -> str:
        step = ToolStep(id=str(uuid.uuid4()), tool=name, args=args, result="…", ok=True, ms=0)
        message.steps.append(step)
        self._emit("update", message)

        reason = self.approvals.needs_approval(name, args)
        if reason:
            approved = await self.approvals.request(name, args, reason)
            if not approved:
                step.result = f"Denied by approval policy: {reason}"
                step.ok = False
                self._emit("update", message)
                return step.result

        result = await self.registry.call(name, args)
        step.result = result.text[:4000]
        step.ok = result.ok
        step.ms = next((e.ms for e in self.runtime.activity.events if e.tool == name), 0)
        self._emit("update", message)
        return result.text

    async def handle(self, session_id: str, text: str) -> ChatMessage:
        state = self._router_states.setdefault(session_id, RouterState(active_tier=self.config.router.default_tier))
        decision = route(
            text,
            state,
            strategy=self.config.router.strategy,
            default_tier=self.config.router.default_tier,
            sticky_turns=self.config.router.sticky_turns,
        )

        user_msg = ChatMessage(id=str(uuid.uuid4()), role="user", content=text, at=_now_ms())
        self.store.append(session_id, user_msg)
        self._emit("update", user_msg)

        reply = ChatMessage(
            id=str(uuid.uuid4()),
            role="assistant",
            content="",
            at=_now_ms(),
            status="streaming",
            tier=decision.tier,
            model=model_for_tier(self.config, decision.tier) if self.provider else "remy-rules-v1",
        )
        self.store.append(session_id, reply)
        self._emit("update", reply)

        try:
            if self.provider:
                await self._run_llm(session_id, text, reply, decision.tier)
            else:
                await self._run_builtin(reply, text)
            reply.status = "done"
        except Exception as exc:  # noqa: BLE001 - surface errors into the chat
            reply.status = "error"
            state.last_failed = True
            reply.content = reply.content or f"Agent error: {exc}"
        finally:
            self.store.update_message(session_id, reply)
            self.store.add_usage(session_id, reply.usage)
            self._emit("update", reply)
        return reply

    async def _run_builtin(self, reply: ChatMessage, text: str) -> None:
        async def call(name: str, args: dict[str, Any]) -> Any:
            import json

            raw = await self._run_tool(reply, name, args)
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return raw

        reply.content = await run_builtin_agent(text, call)

    async def _run_llm(self, session_id: str, text: str, reply: ChatMessage, tier: str) -> None:
        history = self._history_for_llm(session_id)
        history.append({"role": "user", "text": text})
        model = model_for_tier(self.config, tier)
        tools = self._tools_for_llm()
        system = SYSTEM_PROMPT
        facts = memory.search(text)
        if facts:
            system += "\n\nRemembered preferences:\n" + "\n".join(f"- {f}" for f in facts)

        for _ in range(MAX_TOOL_ROUNDS):
            turn: Turn = await self.provider.complete(model, system, history, tools)  # type: ignore[union-attr]
            _add_usage(reply, turn.usage)
            history.append(
                {"role": "assistant", "text": turn.text, "toolCalls": [vars(tc) for tc in turn.tool_calls]}
            )
            if turn.text:
                reply.content = f"{reply.content}\n\n{turn.text}".strip() if reply.content else turn.text
                self._emit("update", reply)
            if not turn.tool_calls:
                return
            for tc in turn.tool_calls:
                result = await self._run_tool(reply, tc.name, tc.args)
                history.append({"role": "tool", "toolCallId": tc.id, "name": tc.name, "result": result})
        reply.content += "\n\n_(stopped after 8 tool rounds)_"

    def _history_for_llm(self, session_id: str) -> list[dict[str, Any]]:
        history: list[dict[str, Any]] = []
        for m in self.store.messages(session_id):
            if m["role"] == "user":
                history.append({"role": "user", "text": m["content"]})
            elif m["role"] == "assistant" and m.get("content"):
                history.append({"role": "assistant", "text": m["content"], "toolCalls": []})
        return history[-20:]


def _add_usage(reply: ChatMessage, usage: dict[str, int]) -> None:
    for k, v in usage.items():
        reply.usage[k] = reply.usage.get(k, 0) + v
