"""Asks the user before the agent writes files or runs commands."""
from __future__ import annotations

from typing import Callable

from pydantic import BaseModel
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.syntax import Syntax

from .tools.base import Tool, ToolContext

# (tool, summary) -> "y" | "n" | "a"
AskFn = Callable[[Tool, str], str]


class PermissionManager:
    def __init__(self, auto_approve: bool = False, console: Console | None = None, ask_fn: AskFn | None = None):
        self.auto_approve = auto_approve
        self.console = console or Console()
        self._ask_fn = ask_fn or self._ask_user
        self._always: set[str] = set()

    def _ask_user(self, tool: Tool, summary: str) -> str:
        return Prompt.ask(
            f"[bold yellow]Allow {tool.name}?[/] [dim](y = yes, n = no, a = always allow {tool.name} this session)[/]",
            choices=["y", "n", "a"],
            default="n",
            console=self.console,
        )

    def check(self, tool: Tool, args: BaseModel, ctx: ToolContext) -> bool:
        """Return True if the tool call may proceed. May raise ToolError (e.g. unsafe path/command)."""
        if not tool.requires_permission:
            return True
        # Build the preview first: it also validates paths/commands, so refused calls never prompt.
        preview = tool.preview(args, ctx)
        if self.auto_approve or tool.name in self._always:
            return True
        if preview:
            self.console.print(
                Panel(
                    Syntax(preview, tool.preview_lexer, word_wrap=True, theme="ansi_dark"),
                    title=f"{tool.name}: {tool.summary(args, ctx)[:80]}",
                    border_style="yellow",
                )
            )
        answer = self._ask_fn(tool, tool.summary(args, ctx))
        if answer == "a":
            self._always.add(tool.name)
            return True
        return answer == "y"
