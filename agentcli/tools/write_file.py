from __future__ import annotations

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError, unified_diff


class WriteFileArgs(BaseModel):
    path: str = Field(description="Path of the file to create or overwrite, relative to the working directory.")
    content: str = Field(description="The complete new contents of the file.")


class WriteFileTool(Tool):
    name = "write_file"
    description = (
        "Create a new file, or completely overwrite an existing one, with the given content. "
        "For small changes to an existing file prefer edit_file."
    )
    args_model = WriteFileArgs
    requires_permission = True
    preview_lexer = "diff"

    def summary(self, args: WriteFileArgs, ctx: ToolContext) -> str:
        return f"{args.path} ({len(args.content.splitlines())} lines)"

    def preview(self, args: WriteFileArgs, ctx: ToolContext) -> str:
        path = ctx.resolve(args.path)
        old = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        return unified_diff(old, args.content, args.path)

    def run(self, args: WriteFileArgs, ctx: ToolContext) -> str:
        path = ctx.resolve(args.path)
        if path.is_dir():
            raise ToolError(f"{args.path} is a directory.")
        existed = path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args.content, encoding="utf-8")
        verb = "Overwrote" if existed else "Created"
        return f"{verb} {args.path} ({len(args.content.encode('utf-8'))} bytes)."
