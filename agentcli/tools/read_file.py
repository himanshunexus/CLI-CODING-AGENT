from __future__ import annotations

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError


class ReadFileArgs(BaseModel):
    path: str = Field(description="Path to the file, relative to the working directory.")
    offset: int = Field(default=1, description="1-based line number to start reading from.")
    limit: int = Field(default=500, description="Maximum number of lines to return.")


class ReadFileTool(Tool):
    name = "read_file"
    description = (
        "Read a text file and return its contents with line numbers. "
        "Use offset/limit to page through large files."
    )
    args_model = ReadFileArgs

    def summary(self, args: ReadFileArgs, ctx: ToolContext) -> str:
        return args.path

    def run(self, args: ReadFileArgs, ctx: ToolContext) -> str:
        path = ctx.resolve(args.path)
        if not path.exists():
            raise ToolError(f"File not found: {args.path}")
        if not path.is_file():
            raise ToolError(f"Not a file: {args.path} (use list_dir for directories)")
        raw = path.read_bytes()
        if b"\x00" in raw[:8192]:
            raise ToolError(f"{args.path} looks like a binary file; refusing to read it.")
        lines = raw.decode("utf-8", errors="replace").splitlines()
        total = len(lines)
        start = max(args.offset, 1) - 1
        end = start + max(args.limit, 1)
        chunk = lines[start:end]
        if not chunk:
            return f"(file has {total} lines; offset {args.offset} is past the end)"
        body = "\n".join(f"{start + i + 1:>6}\t{line}" for i, line in enumerate(chunk))
        if end < total:
            body += f"\n... [{total - end} more lines; call again with offset={end + 1}]"
        return ctx.truncate(body)
