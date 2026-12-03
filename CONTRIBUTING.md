# Contributing to Remy SDK

Thanks for helping build the Trading Agent OS.

## Setup

```bash
git clone https://github.com/developerdotfun/remysdk.git
cd remysdk
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[recommended,dev]"
for app in terminal control; do (cd apps/$app && npm install); done
```

## Checks before a PR

```bash
ruff check src/
pytest -q
```

Build UIs when you touch `apps/`:

```bash
for app in terminal control; do (cd apps/$app && npm run build); done
```

## Guidelines

- Keep the **turn loop** the single path for CLI, UIs, and MCP.
- Prefer small, focused PRs with a clear “why”.
- Do not commit secrets, `.env`, or `~/.remy` data.
- Paper trading stays the default; live paths must require explicit keys + approvals.
- Match existing style; no drive-by refactors in feature PRs.
- Run `remy doctor` before filing install or gateway issues.

## Reporting bugs

Open an issue with: OS, Python/`uv` version, `remy doctor` output, and steps to reproduce.

Security-sensitive reports → [SECURITY.md](./SECURITY.md).


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
