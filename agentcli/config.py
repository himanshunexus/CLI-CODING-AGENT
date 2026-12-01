"""Settings: API key, model name, limits. Values come from env vars / .env / CLI flags."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

# Override with GEMINI_MODEL or --model. Run `agent models` to see what your key can use.
DEFAULT_MODEL = "gemini-3.5-flash"


class ConfigError(Exception):
    """Raised when required configuration (e.g. the API key) is missing."""


@dataclass
class Settings:
    api_key: str
    model: str = DEFAULT_MODEL
    workdir: Path = field(default_factory=Path.cwd)
    max_iterations: int = 25          # hard cap on agent-loop steps per user message
    auto_approve: bool = False        # skip y/n prompts for write/edit/bash
    bash_timeout: int = 60            # seconds
    max_output_chars: int = 20_000    # per tool result sent back to the model
    context_char_budget: int = 400_000  # rough budget before old tool output is pruned

    @classmethod
    def load(
        cls,
        model: str | None = None,
        workdir: Path | None = None,
        auto_approve: bool = False,
        max_iterations: int | None = None,
    ) -> "Settings":
        # usecwd=True: look for .env in the directory you run the command from.
        load_dotenv(find_dotenv(usecwd=True))
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ConfigError(
                "No API key found. Set GEMINI_API_KEY (get one at https://aistudio.google.com/apikey) "
                "in your environment or in a .env file."
            )
        wd = Path(workdir).expanduser().resolve() if workdir else Path.cwd().resolve()
        if not wd.is_dir():
            raise ConfigError(f"Working directory does not exist: {wd}")
        settings = cls(
            api_key=api_key,
            model=model or os.getenv("GEMINI_MODEL") or DEFAULT_MODEL,
            workdir=wd,
            auto_approve=auto_approve,
        )
        if max_iterations:
            settings.max_iterations = max_iterations
        return settings
