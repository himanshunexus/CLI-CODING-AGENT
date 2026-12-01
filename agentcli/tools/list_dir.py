from __future__ import annotations

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError

MAX_ENTRIES = 300


class ListDirArgs(BaseModel):
    path: str = Field(default=".", description="Directory to list, relative to the working directory.")


class ListDirTool(Tool):
    name = "list_dir"
    description = "List the files and subdirectories in a directory (directories end with '/')."
    args_model = ListDirArgs

    def summary(self, args: ListDirArgs, ctx: ToolContext) -> str:
        return args.path

    def run(self, args: ListDirArgs, ctx: ToolContext) -> str:
        path = ctx.resolve(args.path)
        if not path.is_dir():
            raise ToolError(f"Not a directory: {args.path}")
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        lines = [f"{p.name}/" if p.is_dir() else p.name for p in entries[:MAX_ENTRIES]]
        if len(entries) > MAX_ENTRIES:
            lines.append(f"... [{len(entries) - MAX_ENTRIES} more entries]")
        return "\n".join(lines) if lines else "(empty directory)"
