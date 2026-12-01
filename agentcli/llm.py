"""Thin wrapper around the Google Gen AI SDK (`google-genai`)."""
from __future__ import annotations

import time
from typing import Any

from google import genai
from google.genai import errors, types

RETRYABLE_CODES = {429, 500, 502, 503, 504}
MAX_RETRIES = 5


class LLMError(Exception):
    """The Gemini API call failed (after retries)."""


_NETWORK_LIBS = {"httpx", "httpx2", "httpcore", "requests", "urllib3"}


def _is_network_error(exc: BaseException) -> bool:
    """Transient connection/timeouts. Checked by name so we don't depend on the SDK's HTTP library."""
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    return type(exc).__module__.split(".")[0] in _NETWORK_LIBS


def build_tools(declarations: list[dict[str, Any]]) -> list[types.Tool]:
    return [
        types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in declarations])
    ]


class GeminiLLM:
    def __init__(self, api_key: str, model: str, system_prompt: str, declarations: list[dict[str, Any]]):
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=build_tools(declarations),
            # We run the tool loop ourselves (that's the point of this project).
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    def generate(self, contents: list[types.Content]) -> types.GenerateContentResponse:
        for attempt in range(MAX_RETRIES + 1):
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=contents, config=self.config
                )
            except errors.APIError as exc:
                if exc.code in RETRYABLE_CODES and attempt < MAX_RETRIES:
                    time.sleep(min(2**attempt, 30))
                    continue
                hint = ""
                if exc.code == 404:
                    hint = f" (model '{self.model}' not found - run `agent models` to list valid names)"
                elif exc.code in (401, 403):
                    hint = " (check your GEMINI_API_KEY)"
                raise LLMError(f"Gemini API error {exc.code}: {exc.message}{hint}") from exc
            except Exception as exc:
                if not _is_network_error(exc):
                    raise
                if attempt < MAX_RETRIES:
                    time.sleep(min(2**attempt, 30))
                    continue
                raise LLMError(f"Network error talking to Gemini: {exc}") from exc
        raise LLMError("Gemini request failed.")  # pragma: no cover


def list_generative_models(api_key: str) -> list[str]:
    """Model names this API key can use with generateContent."""
    client = genai.Client(api_key=api_key)
    names = []
    try:
        for model in client.models.list():
            actions = model.supported_actions or []
            if "generateContent" in actions:
                names.append((model.name or "").removeprefix("models/"))
    except errors.APIError as exc:
        raise LLMError(f"Could not list models: {exc.code} {exc.message}") from exc
    return sorted(n for n in names if n)
