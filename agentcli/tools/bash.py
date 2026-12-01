from __future__ import annotations

import re
import subprocess

from pydantic import BaseModel, Field

from .base import Tool, ToolContext, ToolError

# Refused even in --yes mode. This is a safety net, not a sandbox.
DANGEROUS_PATTERNS = [
    r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*\s+(-[a-zA-Z]+\s+)*(/|~|\$HOME|\*)(\s|$)",
    r":\(\)\s*\{",            # fork bomb
    r"\bmkfs(\.\w+)?\b",
    r"\bdd\s+.*\bof=/dev/",
    r">\s*/dev/sd[a-z]",
    r"\b(shutdown|reboot|halt|poweroff)\b",
    r"\bchmod\s+-R\s+777\s+/(\s|$)",
    r"\bformat\s+[a-zA-Z]:",
    r"\bdel\s+/[sS]\b.*[a-zA-Z]:\\",
]


class BashArgs(BaseModel):
    command: str = Field(description="Shell command to run in the working directory.")
    timeout: int = Field(default=0, description="Timeout in seconds (0 = use the default).")


class BashTool(Tool):
    name = "bash"
    description = (
        "Run a shell command in the working directory and return its exit code, stdout and stderr. "
        "Use it to run tests, install dependencies, run scripts, or inspect git. "
        "Commands must be non-interactive."
    )
    args_model = BashArgs
    requires_permission = True
    preview_lexer = "bash"

    def summary(self, args: BashArgs, ctx: ToolContext) -> str:
        return args.command

    def preview(self, args: BashArgs, ctx: ToolContext) -> str:
        self._check_safe(args.command)
        return args.command

    @staticmethod
    def _check_safe(command: str) -> None:
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, command):
                raise ToolError("Refused: this command matches a destructive-command safety rule.")

    def run(self, args: BashArgs, ctx: ToolContext) -> str:
        self._check_safe(args.command)
        timeout = args.timeout if args.timeout > 0 else ctx.bash_timeout
        timeout = min(timeout, 600)
        try:
            proc = subprocess.run(
                args.command,
                shell=True,
                cwd=ctx.workdir,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            partial = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            raise ToolError(
                f"Command timed out after {timeout}s.\n--- partial stdout ---\n{ctx.truncate(partial)}"
            ) from exc
        parts = [f"exit code: {proc.returncode}"]
        if proc.stdout:
            parts.append(f"--- stdout ---\n{proc.stdout.rstrip()}")
        if proc.stderr:
            parts.append(f"--- stderr ---\n{proc.stderr.rstrip()}")
        return ctx.truncate("\n".join(parts))
