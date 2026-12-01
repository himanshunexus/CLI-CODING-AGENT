"""Tool base class, shared context, and JSON-schema cleanup for Gemini function declarations."""
from __future__ import annotations

import difflib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ValidationError


class ToolError(Exception):
    """A tool failed in a way the model should be told about (bad args, missing file...)."""


@dataclass
class ToolContext:
    workdir: Path
    bash_timeout: int = 60
    max_output_chars: int = 20_000

    def resolve(self, path: str) -> Path:
        """Resolve `path` against the working directory and refuse anything outside it."""
        root = self.workdir.resolve()
        resolved = (root / path).resolve()  # absolute `path` replaces root, then gets checked below
        if resolved != root and root not in resolved.parents:
            raise ToolError(f"Path '{path}' is outside the working directory ({root}).")
        return resolved

    def rel(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.workdir.resolve()))
        except ValueError:
            return str(path)

    def truncate(self, text: str) -> str:
        if len(text) <= self.max_output_chars:
            return text
        half = self.max_output_chars // 2
        dropped = len(text) - self.max_output_chars
        return f"{text[:half]}\n... [{dropped} characters truncated] ...\n{text[-half:]}"


# Keys pydantic emits that Gemini's function-declaration schema doesn't accept / need.
_DROP_KEYS = {"title", "default", "additionalProperties", "$defs"}


def _clean_schema(node: Any) -> Any:
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in _DROP_KEYS:
                continue
            if key == "properties":  # keys here are *argument names*, not schema keywords
                out[key] = {name: _clean_schema(sub) for name, sub in value.items()}
            else:
                out[key] = _clean_schema(value)
        return out
    if isinstance(node, list):
        return [_clean_schema(x) for x in node]
    return node


def unified_diff(old: str, new: str, name: str) -> str:
    diff = difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile=f"a/{name}",
        tofile=f"b/{name}",
    )
    text = "".join(diff)
    return text if text else "(no changes)"


class Tool(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[BaseModel]]
    requires_permission: ClassVar[bool] = False
    preview_lexer: ClassVar[str] = "text"  # how the permission prompt syntax-highlights preview()

    def declaration(self) -> dict[str, Any]:
        """Function declaration dict in the shape Gemini expects."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": _clean_schema(self.args_model.model_json_schema()),
        }

    def parse(self, raw_args: dict[str, Any]) -> BaseModel:
        try:
            return self.args_model.model_validate(raw_args or {})
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'args'}: {e['msg']}" for e in exc.errors()
            )
            raise ToolError(f"Invalid arguments for {self.name}: {problems}") from exc

    def summary(self, args: BaseModel, ctx: ToolContext) -> str:
        """One-line description for the UI."""
        return ", ".join(f"{k}={str(v)[:60]!r}" for k, v in args.model_dump().items())

    def preview(self, args: BaseModel, ctx: ToolContext) -> str:
        """What the user sees before approving (diff, command...). Empty = nothing extra."""
        return ""

    @abstractmethod
    def run(self, args: BaseModel, ctx: ToolContext) -> str: ...

    def execute(self, raw_args: dict[str, Any], ctx: ToolContext) -> str:
        return self.run(self.parse(raw_args), ctx)
