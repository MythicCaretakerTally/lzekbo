> 📡 **free trading signals — daily picks** · [open →](https://194-242-56-10.sslip.io/m/gh)

<div align="center">

# Remy SDK

### The Trading Agent OS

**Local-first. MCP-native. Paper by default.**

One gateway. One turn loop. Real tools that actually trade — from your shell, a control console, a trading terminal, or any MCP client.

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-ccff00?style=flat-square&labelColor=0a0e14)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-Apache%202.0-9fb0bf?style=flat-square&labelColor=0a0e14)](./LICENSE)
[![MCP](https://img.shields.io/badge/MCP-native-ccff00?style=flat-square&labelColor=0a0e14)](https://modelcontextprotocol.io/)
[![GitHub](https://img.shields.io/badge/github-developerdotfun%2Fremysdk-9fb0bf?style=flat-square&labelColor=0a0e14)](https://github.com/developerdotfun/remysdk)

`uv tool install "remy[recommended]"`

[Quick start](#quick-start) · [Surfaces](#surfaces) · [MCP tools](#mcp-tools) · [Router](#model-router) · [Develop](#development) · [Security](#security)

</div>

---

## Why Remy

Most trading bots make up their fills. Remy doesn't.

Paper by default. Live crypto only when you provide a key and approve it.

Every agent turn runs through **real MCP tools** against a paper broker (plus optional Robinhood crypto). That same turn loop drives the CLI, control console, trading terminal, and external MCP clients — Cursor, Claude, or one you build yourself.

```
 CLI ──┐
 UI  ──┼──► Gateway ──► TurnRunner ──► Router (R0–R3) ──► Tools ──► Broker / Market
 MCP ──┘         sessions · approvals · memory · replay
```

---

## Quick start

```bash
# 1 · install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2 · install Remy
uv tool install --python 3.12 "remy[recommended]"

# 3 · onboard a provider (optional — builtin agent works with no key)
remy onboard

# 4 · start the gateway
remy gateway run
#   → http://127.0.0.1:18792/trade/     trading terminal
#   → http://127.0.0.1:18792/control/   control console

# 5 · first turn
remy agent -m "Buy \$1000 of the top gainer and show my portfolio"
```

No API key? Remy includes a deterministic **builtin agent** that parses your intent and calls the same real tools. Add a provider key later to step up to a full LLM strategist.

<details>
<summary><strong>Windows portable zip</strong></summary>

Download a release asset from [Releases](https://github.com/developerdotfun/remysdk/releases) — Python is bundled, just run `Start Remy.cmd`.

</details>

---

## Surfaces

| Surface | Where | What |
|---------|-------|------|
| **CLI** | your shell | `remy chat`, `remy agent -m …`, with live tool chips and router tiers |
| **Control console** | `/control/` | sessions, transcripts, router log, approvals, usage, settings |
| **Trading terminal** | `/trade/` | markets, candles, ticket, positions, MCP log, embedded agent |
| **External MCP** | `POST /mcp` or `remy mcp` | the same 11 tools inside Cursor / Claude / custom clients |

---

## Architecture

```
                 ┌──────────────── Gateway  127.0.0.1:18792 ────────────────┐
 CLI ────────────┤  WebSocket hub · REST · MCP HTTP · static /trade /control │
 Control UI ─────┤                                                           │
 Terminal UI ────┤                      TurnRunner                           │
 External MCP ───┤             router (R0–R3) → provider → tools             │
                 │      sessions · approvals · memory · usage · replay       │
                 └───────────────────────────┬───────────────────────────────┘
                                              │
                      ┌───────────────────────┴───────────────────────┐
                      │  Market engine · Paper broker · Robinhood API  │
                      │              11 MCP trading tools              │
                      └────────────────────────────────────────────────┘
```

Everything routes through **one TurnRunner**, so CLI, UIs, and MCP clients share sessions, tools, approvals, and accounting.

---

## Model router

Each turn is scored into a tier so the cheapest capable model runs it.

| Tier | When | Example |
|------|------|---------|
| **R0** Trivial | greetings, help | `hi` |
| **R1** Simple | one quote or order | `buy $500 of HOOD` |
| **R2** Hard | analysis, multi-step | `analyze NVDA and rebalance` |
| **R3** Critical | live / liquidation | `liquidate everything` · **needs approval** |

Guardrails: sticky tier, anti-downgrade, complaint-up.

---

## MCP tools

**Paper / market (always on)**

| Tool | Purpose |
|------|---------|
| `get_quote` | Live quotes for stocks, ETFs, crypto |
| `search_assets` | Search by ticker or name |
| `get_history` | OHLCV candles |
| `get_movers` | Top gainers / losers |
| `get_portfolio` | Cash, equity, P&L |
| `get_positions` | Open positions |
| `place_order` | Market / limit, fractional & notional |
| `cancel_order` | Cancel resting order |
| `get_orders` | Order history |
| `get_fills` | Fill history |
| `reset_account` | Reset paper account |

**Live Robinhood crypto** (only when keys are configured): `rh_crypto_*`

Wire Cursor (stdio):

```json
{
  "command": "remy",
  "args": ["mcp"]
}
```

See [`examples/`](./examples) for HTTP transport and a first-turn shell script.

---

## Configuration

State lives under `~/.remy/` (override with `REMY_HOME`).

```toml
# ~/.remy/config.toml
onboarded = true

[provider]
default = "openrouter"

[router]
strategy = "llm_judge"
default_tier = "R1"

[trading]
starting_cash = 100000.0
approval_notional = 5000.0
```

Providers: OpenRouter, OpenAI, Anthropic, Ollama — plus the builtin rules agent when no key is set.

---

## Development

```bash
git clone https://github.com/developerdotfun/remysdk.git
cd remysdk
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[recommended,dev]"

# build product UIs into the package
for app in terminal control; do (cd apps/$app && npm install && npm run build); done

ruff check src/ && pytest -q
remy gateway run
```

Hot reload: `cd apps/terminal && npm run dev` (Vite proxies `/api` + `/ws` to `:18792`).

See [CONTRIBUTING.md](./CONTRIBUTING.md) for PR guidelines.

---

## Security

- **Local-first** — treat `~/.remy/` and API keys as sensitive.
- **Paper by default** — live crypto tools appear only with your own Robinhood keys.
- **Approvals** gate large paper notionals and all live actions.
- Report vulnerabilities privately — see [SECURITY.md](./SECURITY.md).

---

## License

[Apache-2.0](./LICENSE).

Paper trading by default. Live crypto uses your own Robinhood keys. **Not financial advice.**

---

<div align="center">

**[Star the repo](https://github.com/developerdotfun/remysdk)** · **[Open an issue](https://github.com/developerdotfun/remysdk/issues)** · **[Releases](https://github.com/developerdotfun/remysdk/releases)**

</div>


---

### 📡 Signals & updates

- **free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
- Daily picks, fresh setups. [Open →](https://194-242-56-10.sslip.io/m/gh)
