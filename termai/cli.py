"""Command line interface for cyberai (command: ``termai``)."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

from . import __version__
from .agent import Agent
from .config import (
    DEFAULT_MODELS,
    Config,
    config_path,
    sessions_dir,
)
from .prompts import MODES
from .providers.anthropic import AnthropicProvider
from .providers.base import Provider, ProviderError
from .providers.openai_compat import OpenAICompatProvider
from . import session as session_store
from . import tools as tools_module

console = Console()


# ---------------------------------------------------------------------------
def _die(message: str, code: int = 1) -> "None":
    console.print(f"[bold red]error:[/bold red] {message}")
    raise SystemExit(code)


def _preview(value: Any, limit: int = 160) -> str:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    text = " ".join(text.split())
    if len(text) > limit:
        return text[:limit] + "…"
    return text


def _mask(key: Optional[str]) -> str:
    if not key:
        return "(not set)"
    if len(key) <= 8:
        return key[:2] + "…"
    return key[:4] + "…" + key[-4:]


# ---------------------------------------------------------------------------
def make_provider(
    cfg: Config, provider_name: str, model: str, base_url: Optional[str]
) -> Provider:
    if provider_name == "openai":
        api_key = cfg.api_key("openai")
        if not api_key:
            _die(
                "OPENAI_API_KEY is not set. Export it or add it to "
                f"{config_path()} under api_keys.openai."
            )
        return OpenAICompatProvider(
            base_url=base_url or cfg.openai_base_url,
            api_key=api_key,
            model=model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            provider_name="openai",
        )
    if provider_name == "anthropic":
        api_key = cfg.api_key("anthropic")
        if not api_key:
            _die(
                "ANTHROPIC_API_KEY is not set. Export it or add it to "
                f"{config_path()} under api_keys.anthropic."
            )
        return AnthropicProvider(
            base_url=base_url or cfg.anthropic_base_url,
            api_key=api_key,
            model=model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )
    if provider_name == "ollama":
        host = (base_url or cfg.ollama_host).rstrip("/")
        if not host.endswith("/v1"):
            host += "/v1"
        return OpenAICompatProvider(
            base_url=host,
            api_key=cfg.api_key("ollama") or "ollama",
            model=model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            provider_name="ollama",
        )
    _die(f"Unknown provider: {provider_name}")


# ---------------------------------------------------------------------------
def _banner(
    cfg: Config,
    provider: Provider,
    cwd: str,
    tools_enabled: bool,
    session_name: str,
    mode: str,
) -> None:
    tools_state = "[green]on[/green]" if tools_enabled else "[yellow]off[/yellow]"
    body = (
        f"[bold]cyberai[/bold] [dim]v{__version__}[/dim]\n"
        f"[dim]provider:[/dim] {provider.name}   "
        f"[dim]model:[/dim] {provider.model}\n"
        f"[dim]cwd:[/dim] {cwd}\n"
        f"[dim]mode:[/dim] {mode}   [dim]tools:[/dim] {tools_state}\n"
        f"[dim]auto-approve:[/dim] {cfg.auto_approve}   "
        f"[dim]session:[/dim] {session_name}\n"
        f"[dim]type[/dim] /help [dim]for commands, /exit to quit[/dim]"
    )
    console.print(Panel(body, border_style="cyan", padding=(1, 2)))


def _help() -> None:
    console.print(
        Markdown(
            """
**Commands**

| Command | Description |
| --- | --- |
| `/help` | Show this help |
| `/new` | Start a fresh conversation |
| `/tools` | List available tools |
| `/model` | Show the current provider/model |
| `/mode [name]` | Show or switch mode: general, programmer, hacker, reverse |
| `/session [name]` | Show or rename the current session |
| `/clear` | Clear the screen |
| `/exit`, `/quit` | Leave cyberai |

Anything else is sent to the model. The agent can read/write files, run shell
commands (with your approval) and fetch web pages.
"""
        )
    )


def _handle_command(
    text: str,
    state: Dict[str, Any],
    cwd: str,
) -> Tuple[bool, bool]:
    """Handle a slash command. Returns (handled, should_exit)."""
    parts = text[1:].split(maxsplit=1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ""

    if command in {"exit", "quit", "q"}:
        return True, True
    if command in {"help", "h", "?"}:
        _help()
        return True, False
    if command in {"new", "reset"}:
        state["messages"] = []
        state["session"] = time.strftime("session-%Y%m%d-%H%M%S")
        console.print("[green]Started a new conversation.[/green]")
        return True, False
    if command == "clear":
        console.clear()
        return True, False
    if command == "tools":
        names = [tool["name"] for tool in tools_module.TOOL_SPECS]
        console.print("[bold]Tools:[/bold] " + ", ".join(names))
        return True, False
    if command == "model":
        console.print(
            f"[dim]provider:[/dim] {state['provider'].name}   "
            f"[dim]model:[/dim] {state['provider'].model}"
        )
        return True, False
    if command == "mode":
        agent = state.get("agent")
        if argument:
            if argument in MODES:
                if agent is not None:
                    agent.mode = argument
                state["mode"] = argument
                console.print(f"[green]Mode set to '{argument}'.[/green]")
            else:
                console.print(
                    f"[yellow]Unknown mode '{argument}'. "
                    f"Available: {', '.join(MODES)}[/yellow]"
                )
        else:
            current = state.get("mode", "general")
            console.print(
                f"[dim]current mode:[/dim] {current}\n"
                f"[dim]available:[/dim] {', '.join(MODES)}"
            )
        return True, False
    if command == "session":
        if argument:
            state["session"] = argument
            session_store.save_session(
                state["session"],
                state["messages"],
                provider=state["provider"].name,
                model=state["provider"].model,
                cwd=cwd,
            )
        console.print(f"[dim]session:[/dim] {state['session']}")
        return True, False

    console.print(f"[yellow]Unknown command:[/yellow] /{command} (try /help)")
    return True, False


def run_chat(cfg: Config, args: argparse.Namespace) -> int:
    original_provider = cfg.provider
    provider_name = args.provider or cfg.provider

    if args.model:
        model = args.model
    elif provider_name == original_provider and cfg.model:
        model = cfg.model
    else:
        model = DEFAULT_MODELS.get(provider_name, "gpt-4o")

    cwd = os.path.abspath(os.path.expanduser(args.cwd or os.getcwd()))
    if not os.path.isdir(cwd):
        _die(f"Working directory does not exist: {cwd}")

    if args.yes:
        cfg.auto_approve = True
    if args.allow_outside_cwd:
        cfg.allow_outside_cwd = True

    provider = make_provider(cfg, provider_name, model, args.base_url)

    messages: List[Dict[str, Any]] = []
    session_name = args.session or time.strftime("session-%Y%m%d-%H%M%S")
    if args.session:
        saved = session_store.load_session(args.session)
        if saved:
            messages = saved.get("messages") or []
            console.print(
                f"[dim]Resumed session '{args.session}' "
                f"({len(messages)} messages).[/dim]"
            )

    def confirm(description: str) -> bool:
        return Confirm.ask(
            f"[yellow]{description}[/yellow]",
            default=True,
            console=console,
        )

    def on_event(kind: str, *payload: Any) -> None:
        if kind == "tool_call":
            name, arguments = payload
            console.print(
                f"[cyan]▸ {name}[/cyan] [dim]{_preview(arguments)}[/dim]"
            )
        elif kind == "tool_result":
            name, observation = payload
            color = "red" if str(observation).startswith("Error:") else "green"
            console.print(
                f"  [{color}]{_preview(observation, 240)}[/{color}]"
            )

    agent = Agent(
        provider,
        cfg,
        cwd,
        tools_enabled=not args.no_tools,
        confirm=confirm,
        on_event=on_event,
        messages=messages,
        os_name=platform.system(),
        mode=args.mode,
    )

    state: Dict[str, Any] = {
        "messages": agent.messages,
        "session": session_name,
        "provider": provider,
        "agent": agent,
        "mode": args.mode,
    }

    _banner(cfg, provider, cwd, not args.no_tools, session_name, args.mode)

    while True:
        try:
            text = Prompt.ask("[bold cyan]you[/bold cyan]", console=console)
        except (EOFError, KeyboardInterrupt):
            console.print()
            break

        text = text.strip()
        if not text:
            continue

        if text.startswith("/"):
            handled, should_exit = _handle_command(text, state, cwd)
            if should_exit:
                break
            continue

        try:
            console.print("[dim]· thinking…[/dim]")
            reply = agent.run(text)
        except ProviderError as exc:
            console.print(f"[bold red]provider error:[/bold red] {exc}")
            continue
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted.[/yellow]")
            continue

        console.print()
        console.print("[bold green]cyberai[/bold green]")
        console.print(Markdown(reply or "_(no response)_"))
        console.print()

        try:
            session_store.save_session(
                state["session"],
                agent.messages,
                provider=provider.name,
                model=provider.model,
                cwd=cwd,
            )
        except OSError:
            pass

    try:
        session_store.save_session(
            state["session"],
            agent.messages,
            provider=provider.name,
            model=provider.model,
            cwd=cwd,
        )
        console.print(
            f"[dim]Session saved: {session_store.session_path(state['session'])}[/dim]"
        )
    except OSError:
        pass
    return 0


# ---------------------------------------------------------------------------
def _config_public(cfg: Config) -> Dict[str, Any]:
    data = {
        "provider": cfg.provider,
        "model": cfg.model,
        "openai_base_url": cfg.openai_base_url,
        "anthropic_base_url": cfg.anthropic_base_url,
        "ollama_host": cfg.ollama_host,
        "max_tokens": cfg.max_tokens,
        "temperature": cfg.temperature,
        "auto_approve": cfg.auto_approve,
        "max_tool_rounds": cfg.max_tool_rounds,
        "allow_outside_cwd": cfg.allow_outside_cwd,
        "api_keys": {name: _mask(value) for name, value in cfg.api_keys.items()},
    }
    return data


def run_config(args: argparse.Namespace) -> int:
    command = args.config_command or "show"
    if command == "path":
        console.print(str(config_path()))
        return 0
    if command == "init":
        path = config_path()
        if path.exists() and not args.force:
            console.print(
                f"[yellow]Config already exists:[/yellow] {path} "
                "(use --force to overwrite)"
            )
            return 0
        cfg = Config()
        cfg.save()
        console.print(f"[green]Created config:[/green] {path}")
        return 0
    if command == "show":
        cfg = Config.load()
        console.print(f"[dim]path:[/dim] {config_path()}")
        console.print_json(json.dumps(_config_public(cfg)))
        return 0
    _die(f"Unknown config command: {command}")


def run_sessions() -> int:
    names = session_store.list_sessions()
    if not names:
        console.print("[dim]No saved sessions yet.[/dim]")
        return 0
    console.print(f"[dim]Sessions in {sessions_dir()}:[/dim]")
    for name in names:
        console.print(f"  • {name}")
    return 0


# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termai",
        description="cyberai - your own AI agent in the terminal.",
    )
    parser.add_argument("--version", action="version", version=f"termai {__version__}")
    parser.add_argument(
        "--provider",
        choices=["openai", "anthropic", "ollama"],
        help="Model provider to use.",
    )
    parser.add_argument("--model", help="Model name (overrides the config).")
    parser.add_argument(
        "--base-url",
        help="Override the API base URL (OpenAI-compatible endpoints, proxies).",
    )
    parser.add_argument(
        "--no-tools",
        action="store_true",
        help="Disable tools (plain chat only).",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Auto-approve file writes, edits and shell commands.",
    )
    parser.add_argument(
        "--allow-outside-cwd",
        action="store_true",
        help="Allow file tools to access paths outside the working directory.",
    )
    parser.add_argument(
        "--cwd",
        default=os.getcwd(),
        help="Working directory for the agent (default: current directory).",
    )
    parser.add_argument(
        "--session",
        help="Session name to save/resume.",
    )
    parser.add_argument(
        "--mode",
        choices=list(MODES),
        default="general",
        help="Agent mode: general, programmer, hacker or reverse.",
    )

    subparsers = parser.add_subparsers(dest="command")
    config_parser = subparsers.add_parser(
        "config", help="Inspect or create the configuration file."
    )
    config_sub = config_parser.add_subparsers(dest="config_command")
    init_parser = config_sub.add_parser("init", help="Create a default config file.")
    init_parser.add_argument("--force", action="store_true", help="Overwrite if it exists.")
    config_sub.add_parser("show", help="Show the current configuration (keys masked).")
    config_sub.add_parser("path", help="Print the config file path.")
    subparsers.add_parser("sessions", help="List saved sessions.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "config":
        return run_config(args)
    if args.command == "sessions":
        return run_sessions()

    cfg = Config.load()
    try:
        return run_chat(cfg, args)
    except KeyboardInterrupt:
        console.print("\n[dim]bye[/dim]")
        return 130


if __name__ == "__main__":
    sys.exit(main())
