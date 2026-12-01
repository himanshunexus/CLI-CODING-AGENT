from __future__ import annotations

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError, unified_diff


class EditFileArgs(BaseModel):
    path: str = Field(description="Path of the existing file to edit, relative to the working directory.")
    old_str: str = Field(
        description="Exact text to replace, including whitespace. Must appear exactly once in the file; "
        "include enough surrounding lines to make it unique."
    )
    new_str: str = Field(description="Text to put in its place (may be empty to delete old_str).")


class EditFileTool(Tool):
    name = "edit_file"
    description = (
        "Edit an existing file by replacing one exact, unique occurrence of old_str with new_str. "
        "Read the file first so old_str matches exactly."
    )
    args_model = EditFileArgs
    requires_permission = True
    preview_lexer = "diff"

    def summary(self, args: EditFileArgs, ctx: ToolContext) -> str:
        return args.path

    def _apply(self, args: EditFileArgs, ctx: ToolContext) -> tuple[str, str]:
        path = ctx.resolve(args.path)
        if not path.is_file():
            raise ToolError(f"File not found: {args.path}")
        if not args.old_str:
            raise ToolError("old_str must not be empty (use write_file to create a file).")
        old = path.read_text(encoding="utf-8")
        count = old.count(args.old_str)
        if count == 0:
            raise ToolError("old_str was not found in the file. Re-read the file and copy the text exactly.")
        if count > 1:
            raise ToolError(
                f"old_str appears {count} times; include more surrounding context so it is unique."
            )
        return old, old.replace(args.old_str, args.new_str, 1)

    def preview(self, args: EditFileArgs, ctx: ToolContext) -> str:
        old, new = self._apply(args, ctx)
        return unified_diff(old, new, args.path)

    def run(self, args: EditFileArgs, ctx: ToolContext) -> str:
        _, new = self._apply(args, ctx)
        ctx.resolve(args.path).write_text(new, encoding="utf-8")
        return f"Edited {args.path}."
