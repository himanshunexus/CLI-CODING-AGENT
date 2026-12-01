from __future__ import annotations

import re

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", "dist", "build"}
MAX_FILE_BYTES = 1_000_000


class GrepArgs(BaseModel):
    pattern: str = Field(description="Regular expression to search for.")
    path: str = Field(default=".", description="File or directory to search, relative to the working directory.")
    ignore_case: bool = Field(default=False, description="Match case-insensitively.")
    max_results: int = Field(default=50, description="Maximum number of matching lines to return.")


class GrepTool(Tool):
    name = "grep"
    description = "Search file contents with a regular expression. Returns 'path:line: text' for each match."
    args_model = GrepArgs

    def summary(self, args: GrepArgs, ctx: ToolContext) -> str:
        return f"{args.pattern!r} in {args.path}"

    def run(self, args: GrepArgs, ctx: ToolContext) -> str:
        try:
            regex = re.compile(args.pattern, re.IGNORECASE if args.ignore_case else 0)
        except re.error as exc:
            raise ToolError(f"Invalid regex: {exc}") from exc
        root = ctx.resolve(args.path)
        if not root.exists():
            raise ToolError(f"Path not found: {args.path}")

        files = [root] if root.is_file() else self._walk(root)
        results: list[str] = []
        for file in files:
            try:
                if file.stat().st_size > MAX_FILE_BYTES:
                    continue
                data = file.read_bytes()
            except OSError:
                continue
            if b"\x00" in data[:8192]:
                continue
            for lineno, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
                if regex.search(line):
                    results.append(f"{ctx.rel(file)}:{lineno}: {line.strip()[:200]}")
                    if len(results) >= args.max_results:
                        results.append(f"... [stopped at {args.max_results} results]")
                        return "\n".join(results)
        return "\n".join(results) if results else "No matches."

    @staticmethod
    def _walk(root):
        for path in sorted(root.rglob("*")):
            if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
                continue
            if path.is_file():
                yield path
