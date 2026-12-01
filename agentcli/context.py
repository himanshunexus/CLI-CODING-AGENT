"""Context management: keep the conversation inside a rough size budget.

Strategy (v1): when the history grows past the budget, replace *old* tool outputs
(file contents, command output - usually the bulk of the tokens) with a short placeholder.
Recent turns are always kept intact, and message structure (function_call <-> function_response
pairs) is never changed, so the API accepts the pruned history.
"""
from __future__ import annotations

from google.genai import types

PLACEHOLDER = "[old tool output removed to save context - re-run the tool if you need it again]"
MIN_PRUNE_CHARS = 300  # don't bother replacing tiny outputs


def content_size(content: types.Content) -> int:
    """Rough size in characters (tokens are roughly chars / 4)."""
    total = 0
    for part in content.parts or []:
        if part.text:
            total += len(part.text)
        if part.function_call:
            total += len(str(part.function_call.args or {})) + len(part.function_call.name or "")
        if part.function_response:
            total += len(str(part.function_response.response or {}))
    return total


def history_size(history: list[types.Content]) -> int:
    return sum(content_size(c) for c in history)


def estimate_tokens(history: list[types.Content]) -> int:
    return history_size(history) // 4


def compact(history: list[types.Content], budget_chars: int, keep_recent: int = 8) -> list[types.Content]:
    """Return a history within budget if possible; otherwise as small as pruning allows."""
    if history_size(history) <= budget_chars:
        return history

    cutoff = max(len(history) - keep_recent, 0)
    pruned: list[types.Content] = []
    for index, content in enumerate(history):
        if index >= cutoff or not content.parts:
            pruned.append(content)
            continue
        new_parts: list[types.Part] = []
        for part in content.parts:
            fr = part.function_response
            if fr and len(str(fr.response or {})) > MIN_PRUNE_CHARS:
                new_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=fr.id, name=fr.name, response={"output": PLACEHOLDER}
                        )
                    )
                )
            else:
                new_parts.append(part)
        pruned.append(types.Content(role=content.role, parts=new_parts))
    return pruned
