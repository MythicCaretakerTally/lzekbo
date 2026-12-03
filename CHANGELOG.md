# Changelog

All notable changes to Remy SDK are documented here.

## Unreleased

### Changed
- Docs: clearer paper-default / live-crypto approval language in the README.

## 2026.7.17 — Trading Agent OS

Complete rewrite into a downloadable, local-first Trading Agent OS.

### Added
- **Python package** installable with `uv tool install "remy[recommended]"`.
- **Local gateway** (`127.0.0.1:18792`): WebSocket hub, REST trading API, Streamable-HTTP MCP, and static web UIs, with an embedded market tick loop + limit-order matcher.
- **TurnRunner**: one turn loop behind the CLI, control console, trading terminal, and external MCP — with sessions, replay logs, usage accounting, and an 8-round tool loop.
- **Router** (R0–R3) with `llm_judge`/`rules` strategies and sticky-tier, anti-downgrade, and complaint-up guardrails.
- **Providers**: OpenRouter, OpenAI, Anthropic, Ollama on one schema; builtin rule-based agent when no key is set.
- **Trading domain**: GBM market engine (24 symbols), paper broker (fractional/notional orders, resting limits, P&L), and the official Robinhood Crypto client (Ed25519).
- **11 MCP tools** + conditional `rh_crypto_*` live tools.
- **Approvals** for large paper orders and all live-crypto actions.
- **Memory**: SQLite + FTS5 keyword recall for preferences.
- **CLI**: `onboard`, `gateway run`, `chat`, `agent`, `doctor`, `approvals`, `mcp`, `reset`.
- **Web UIs**: control console and Robinhood-themed trading terminal (bundled in the wheel).
- **Packaging**: PyPI wheel bundling the built UIs, Windows portable zip builder, GitHub Release CI, and `install.sh`/`install.ps1`.

### Removed
- The previous Node monorepo (`server/`, `web/`).
