"""Command-line entry point.

    agent                       interactive chat in the current directory
    agent run "fix the bug"     one-shot task
    agent models                list models your API key can use
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from rich.console import Console
from rich.panel import Panel

from . import __version__
from .agent import Agent, AgentError
from .config import ConfigError, Settings
from .llm import GeminiLLM, LLMError, list_generative_models
from .permissions import PermissionManager
from .prompts import build_system_prompt
from .tools import ToolContext, default_registry
from .ui import RichUI

app = typer.Typer(add_completion=False, help="A small coding agent for your terminal, powered by Gemini.")
console = Console()

ModelOpt = Annotated[Optional[str], typer.Option("--model", "-m", help="Gemini model name (default: $GEMINI_MODEL).")]
DirOpt = Annotated[Optional[Path], typer.Option("--dir", "-d", help="Working directory for the agent (default: current).")]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Auto-approve file writes/edits and shell commands.")]
StepsOpt = Annotated[Optional[int], typer.Option("--max-steps", help="Max agent-loop steps per message.")]

HELP_TEXT = """\
[bold]Commands[/]
  /help    show this help
  /clear   start a fresh conversation
  /auto    toggle auto-approve for writes and commands
  /exit    quit (or Ctrl+D)"""


def build_agent(settings: Settings, ui: RichUI) -> tuple[Agent, PermissionManager]:
    registry = default_registry()
    llm = GeminiLLM(
        api_key=settings.api_key,
        model=settings.model,
        system_prompt=build_system_prompt(settings.workdir),
        declarations=registry.declarations(),
    )
    permissions = PermissionManager(auto_approve=settings.auto_approve, console=console)
    ctx = ToolContext(
        workdir=settings.workdir,
        bash_timeout=settings.bash_timeout,
        max_output_chars=settings.max_output_chars,
    )
    agent = Agent(
        llm=llm,
        registry=registry,
        permissions=permissions,
        ctx=ctx,
        ui=ui,
        max_iterations=settings.max_iterations,
        context_budget=settings.context_char_budget,
    )
    return agent, permissions


def _load_settings(model, workdir, yes, steps) -> Settings:
    try:
        return Settings.load(model=model, workdir=workdir, auto_approve=yes, max_iterations=steps)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/] {exc}")
        raise typer.Exit(1)


def _repl(agent: Agent, permissions: PermissionManager, ui: RichUI, settings: Settings) -> None:
    console.print(
        Panel.fit(
            f"[bold]gemini-agent-cli[/] v{__version__}\n"
            f"model: [cyan]{settings.model}[/]   dir: [cyan]{settings.workdir}[/]\n"
            f"approvals: [cyan]{'auto' if permissions.auto_approve else 'ask before write/edit/bash'}[/]   "
            "type [bold]/help[/] for commands",
            border_style="cyan",
        )
    )
    session: PromptSession = PromptSession(history=FileHistory(str(Path.home() / ".gemini_agent_history")))
    while True:
        try:
            text = session.prompt("\nyou › ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]bye[/]")
            return
        if not text:
            continue
        if text in {"/exit", "/quit"}:
            return
        if text == "/help":
            console.print(HELP_TEXT, highlight=False)
            continue
        if text == "/clear":
            agent.reset()
            console.print("[dim]Conversation cleared.[/]")
            continue
        if text == "/auto":
            permissions.auto_approve = not permissions.auto_approve
            console.print(f"[dim]Auto-approve is now {'ON' if permissions.auto_approve else 'OFF'}.[/]")
            continue
        try:
            agent.run(text)
        except KeyboardInterrupt:
            ui.on_notice("Interrupted.")
        except (LLMError, AgentError) as exc:
            ui.error(str(exc))


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    model: ModelOpt = None,
    dir: DirOpt = None,
    yes: YesOpt = False,
    max_steps: StepsOpt = None,
) -> None:
    """Start an interactive session (default), or use a subcommand."""
    if ctx.invoked_subcommand is not None:
        return
    settings = _load_settings(model, dir, yes, max_steps)
    ui = RichUI(console)
    agent, permissions = build_agent(settings, ui)
    _repl(agent, permissions, ui, settings)


@app.command()
def run(
    prompt: Annotated[str, typer.Argument(help="The task for the agent.")],
    model: ModelOpt = None,
    dir: DirOpt = None,
    yes: YesOpt = False,
    max_steps: StepsOpt = None,
) -> None:
    """Run a single task and exit."""
    settings = _load_settings(model, dir, yes, max_steps)
    ui = RichUI(console)
    agent, _ = build_agent(settings, ui)
    try:
        agent.run(prompt)
    except (LLMError, AgentError) as exc:
        ui.error(str(exc))
        raise typer.Exit(1)
    except KeyboardInterrupt:
        ui.on_notice("Interrupted.")
        raise typer.Exit(130)


@app.command()
def models() -> None:
    """List models available to your API key."""
    settings = _load_settings(None, None, False, None)
    try:
        names = list_generative_models(settings.api_key)
    except LLMError as exc:
        console.print(f"[bold red]Error:[/] {exc}")
        raise typer.Exit(1)
    for name in names:
        console.print(name)


if __name__ == "__main__":
    app()
