# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`remy` CLI: onboard, gateway, chat, agent, doctor, approvals, reset."""
from __future__ import annotations

import asyncio
import os
import shutil
import socket

import click
import httpx
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from remy import __version__
from remy.config import Config, config_path, home_dir
from remy.providers import BASE_URLS, build_provider

console = Console()


def _gateway_url(config: Config) -> str:
    return f"http://{config.gateway.host}:{config.gateway.port}"


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="remy")
def cli() -> None:
    """Remy — a downloadable Trading Agent OS."""


@cli.command()
@click.option("--provider", type=click.Choice(["openrouter", "openai", "anthropic", "ollama"]))
@click.option("--api-key-env", help="Environment variable that holds the provider API key.")
def onboard(provider: str | None, api_key_env: str | None) -> None:
    """Interactive setup: provider, API key, router strategy, paper seed."""
    config = Config.load()
    console.print(Panel.fit("[bold #00C805]Remy[/] onboarding", border_style="#00C805"))

    provider = provider or Prompt.ask(
        "Model provider", choices=["openrouter", "openai", "anthropic", "ollama"], default="openrouter"
    )
    config.provider.default = provider
    default_env = {"openrouter": "OPENROUTER_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "ollama": ""}[provider]
    if provider != "ollama":
        api_key_env = api_key_env or Prompt.ask("Env var holding the API key", default=default_env)
        config.provider.api_key_envs[provider] = api_key_env
        if not os.environ.get(api_key_env):
            console.print(f"[yellow]Note:[/] {api_key_env} is not set. Export it before starting the gateway:")
            console.print(f"  export {api_key_env}=sk-...")
    else:
        config.provider.base_urls["ollama"] = BASE_URLS["ollama"]

    config.router.strategy = Prompt.ask("Router strategy", choices=["llm_judge", "rules"], default="llm_judge")
    config.trading.starting_cash = float(Prompt.ask("Paper account starting cash", default=str(int(config.trading.starting_cash))))
    config.trading.require_trade_approval = Confirm.ask("Require approval on every trade?", default=False)
    config.onboarded = True
    config.save()

    console.print(f"\n[green]Saved[/] {config_path()}")
    console.print("Start the gateway with:  [bold]remy gateway run[/]")


@cli.group()
def gateway() -> None:
    """Manage the local gateway."""


@gateway.command("run")
@click.option("--host", default=None)
@click.option("--port", type=int, default=None)
def gateway_run(host: str | None, port: int | None) -> None:
    """Start the gateway (WS + REST + MCP HTTP) and background tick loop."""
    from remy.gateway.app import run as run_gateway

    config = Config.load()
    if host:
        config.gateway.host = host
    if port:
        config.gateway.port = port
    url = _gateway_url(config)
    console.print(Panel.fit(
        f"[bold #00C805]Remy gateway[/] v{__version__}\n\n"
        f"Trading terminal  {url}/trade/\n"
        f"Control console   {url}/control/\n"
        f"MCP (HTTP)        {url}/mcp\n"
        f"Live crypto       {'ENABLED' if os.environ.get('ROBINHOOD_API_KEY') else 'paper only'}",
        border_style="#00C805",
    ))
    run_gateway(config)


@cli.command()
@click.option("--session", "session_id", default=None, help="Resume an existing session id.")
def chat(session_id: str | None) -> None:
    """Interactive REPL connected to the running gateway."""
    config = Config.load()
    url = _gateway_url(config)
    if not _gateway_up(url):
        console.print("[red]Gateway is not running.[/] Start it with: [bold]remy gateway run[/]")
        raise SystemExit(1)
    console.print(Panel.fit("Remy chat — type 'exit' to quit", border_style="#00C805"))
    asyncio.run(_chat_loop(url, session_id))


@cli.command()
@click.option("-m", "--message", required=True, help="One-shot instruction for the agent.")
@click.option("--session", "session_id", default=None)
def agent(message: str, session_id: str | None) -> None:
    """Run a single agent turn and print the reply."""
    config = Config.load()
    url = _gateway_url(config)
    if not _gateway_up(url):
        console.print("[red]Gateway is not running.[/] Start it with: [bold]remy gateway run[/]")
        raise SystemExit(1)
    asyncio.run(_one_shot(url, message, session_id))


@cli.command()
def doctor() -> None:
    """Diagnose the install: uv, Python, port, data dir, provider readiness."""
    config = Config.load()
    table = Table(title="Remy doctor", border_style="#00C805")
    table.add_column("Check")
    table.add_column("Result")

    def row(name: str, ok: bool, detail: str) -> None:
        table.add_row(name, ("[green]OK[/] " if ok else "[red]FAIL[/] ") + detail)

    row("uv", shutil.which("uv") is not None, shutil.which("uv") or "not found (needed for install)")
    import sys

    row("python", sys.version_info >= (3, 12), sys.version.split()[0])
    row("home dir", home_dir().exists(), str(home_dir()))
    row("config", config_path().exists(), "onboarded" if config.onboarded else "run `remy onboard`")

    port_free = _port_free(config.gateway.host, config.gateway.port)
    gw_up = _gateway_up(_gateway_url(config))
    row("gateway port", port_free or gw_up, f"{config.gateway.port} " + ("in use by gateway" if gw_up else "free" if port_free else "busy"))

    provider = build_provider(config)
    key = config.active_api_key()
    row("provider", provider is not None or config.provider.default == "ollama",
        f"{config.provider.default} " + ("key present" if key else "no key → builtin agent"))
    console.print(table)


@cli.group()
def approvals() -> None:
    """Manage pending trade approvals."""


@approvals.command("list")
def approvals_list() -> None:
    """Show pending approvals and approve/deny them interactively."""
    config = Config.load()
    url = _gateway_url(config)
    pending = httpx.get(f"{url}/api/approvals", timeout=5).json()
    if not pending:
        console.print("No pending approvals.")
        return
    for a in pending:
        console.print(Panel(f"[bold]{a['tool']}[/]\n{a['reason']}\nargs: {a['args']}", border_style="yellow"))
        if Confirm.ask("Approve?", default=False):
            httpx.post(f"{url}/api/approvals/{a['id']}", json={"approved": True}, timeout=5)
            console.print("[green]Approved.[/]")
        else:
            httpx.post(f"{url}/api/approvals/{a['id']}", json={"approved": False}, timeout=5)
            console.print("[red]Denied.[/]")


@cli.command()
def mcp() -> None:
    """Run the trading MCP server over stdio (for Cursor/Claude configs)."""
    from remy.mcp.server import run_stdio

    asyncio.run(run_stdio())


@cli.command()
def reset() -> None:
    """Reset the paper trading account to starting cash."""
    config = Config.load()
    url = _gateway_url(config)
    if _gateway_up(url):
        httpx.post(f"{url}/api/reset", timeout=5)
    else:
        from remy.runtime import get_runtime

        get_runtime().broker.reset()
    console.print("[green]Paper account reset.[/]")


# ---------- helpers ----------


def _gateway_up(url: str) -> bool:
    try:
        return httpx.get(f"{url}/health", timeout=2).text.strip() == "ok"
    except (httpx.HTTPError, OSError):
        return False


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((host, port)) != 0


async def _post_chat(client: httpx.AsyncClient, url: str, message: str, session_id: str | None) -> str:
    resp = await client.post(f"{url}/api/chat", json={"message": message, "sessionId": session_id})
    return resp.json()["sessionId"]


async def _stream_reply(url: str, session_id: str) -> None:
    """Poll the session until the latest assistant reply is done, rendering tool chips."""
    seen_steps: set[str] = set()
    async with httpx.AsyncClient(timeout=10) as client:
        with console.status("[#00C805]thinking…", spinner="dots") as status:
            for _ in range(150):  # ~30s budget
                await asyncio.sleep(0.2)
                try:
                    msgs = (await client.get(f"{url}/api/sessions/{session_id}")).json()
                except httpx.HTTPError:
                    continue
                if not msgs or msgs[-1]["role"] != "assistant":
                    continue
                reply = msgs[-1]
                for step in reply.get("steps", []):
                    if step["id"] not in seen_steps:
                        seen_steps.add(step["id"])
                        status.stop()
                        console.print(f"[dim]· {step['tool']}({_short(step['args'])}) {'✓' if step['ok'] else '✗'}[/]")
                        status.start()
                if reply["status"] in ("done", "error"):
                    status.stop()
                    console.print(Markdown(reply["content"] or "_(no reply)_"))
                    if reply.get("tier"):
                        console.print(f"[dim]tier {reply['tier']} · {reply.get('model')}[/]")
                    return
    console.print("[yellow]Timed out waiting for the agent.[/]")


async def _chat_loop(url: str, session_id: str | None) -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            try:
                text = Prompt.ask("[bold #00C805]you[/]")
            except (EOFError, KeyboardInterrupt):
                return
            if text.strip().lower() in {"exit", "quit", ":q"}:
                return
            session_id = await _post_chat(client, url, text, session_id)
            await _stream_reply(url, session_id)


async def _one_shot(url: str, message: str, session_id: str | None) -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        session_id = await _post_chat(client, url, message, session_id)
    await _stream_reply(url, session_id)


def _short(args: dict) -> str:
    import json

    s = json.dumps(args)
    return s[:60] + ("…" if len(s) > 60 else "")


if __name__ == "__main__":
    cli()
