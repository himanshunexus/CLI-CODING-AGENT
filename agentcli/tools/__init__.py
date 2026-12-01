from __future__ import annotations

from .bash import BashTool
from .base import Tool, ToolContext, ToolError
from .edit_file import EditFileTool
from .grep import GrepTool
from .list_dir import ListDirTool
from .read_file import ReadFileTool
from .write_file import WriteFileTool


class ToolRegistry:
    def __init__(self, tools: list[Tool]):
        self._tools = {t.name: t for t in tools}

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def declarations(self) -> list[dict]:
        return [t.declaration() for t in self._tools.values()]


def default_registry() -> ToolRegistry:
    return ToolRegistry(
        [ReadFileTool(), ListDirTool(), GrepTool(), WriteFileTool(), EditFileTool(), BashTool()]
    )


__all__ = ["Tool", "ToolContext", "ToolError", "ToolRegistry", "default_registry"]
