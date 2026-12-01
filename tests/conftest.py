import pytest
from google.genai import types

from agentcli.tools import ToolContext


@pytest.fixture
def ctx(tmp_path):
    return ToolContext(workdir=tmp_path, bash_timeout=5, max_output_chars=2000)


def text_response(text: str) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))]
    )


def call_response(*calls: tuple[str, dict], text: str = "") -> types.GenerateContentResponse:
    parts = [types.Part(text=text)] if text else []
    for i, (name, args) in enumerate(calls):
        parts.append(types.Part(function_call=types.FunctionCall(id=f"call-{i}", name=name, args=args)))
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))]
    )


class FakeLLM:
    """Replays scripted responses and records what the agent sent."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, contents):
        self.calls.append(list(contents))
        if not self.responses:
            raise AssertionError("FakeLLM ran out of scripted responses")
        return self.responses.pop(0)
