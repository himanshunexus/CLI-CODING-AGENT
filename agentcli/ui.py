"""Terminal UI. The agent only talks to the small `AgentUI` interface, so it stays testable."""
from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.text import Text


class AgentUI:
    """No-op UI (used in tests / headless runs). Subclass to display things."""

    def on_text(self, text: str) -> None: ...
    def on_tool_call(self, name: str, summary: str) -> None: ...
    def on_tool_result(self, name: str, result: str, is_error: bool) -> None: ...
    def on_notice(self, message: str) -> None: ...
    def thinking(self) -> AbstractContextManager[Any]:
        return nullcontext()


class RichUI(AgentUI):
    PREVIEW_LINES = 8

    def __init__(self, console: Console | None = None):
        self.console = console or Console()

    def on_text(self, text: str) -> None:
        self.console.print()
        self.console.print(Markdown(text))

    def on_tool_call(self, name: str, summary: str) -> None:
        self.console.print(f"[bold cyan]⏺ {escape(name)}[/] [dim]{escape(summary[:200])}[/]")

    def on_tool_result(self, name: str, result: str, is_error: bool) -> None:
        lines = result.splitlines() or [""]
        shown = lines[: self.PREVIEW_LINES]
        if len(lines) > self.PREVIEW_LINES:
            shown.append(f"… (+{len(lines) - self.PREVIEW_LINES} more lines)")
        style = "red" if is_error else "dim"
        prefix = "  ✗ " if is_error else "  ⎿ "
        self.console.print(Text(prefix + ("\n    ".join(shown)), style=style))

    def on_notice(self, message: str) -> None:
        self.console.print(f"[yellow]{escape(message)}[/]")

    def error(self, message: str) -> None:
        self.console.print(f"[bold red]Error:[/] {escape(message)}")

    def thinking(self) -> AbstractContextManager[Any]:
        return self.console.status("[dim]thinking…[/]", spinner="dots")
