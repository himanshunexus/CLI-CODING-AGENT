from google.genai import types

from agentcli.context import PLACEHOLDER, compact, history_size


def tool_turn(i, size):
    call = types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(id=str(i), name="read_file", args={"path": f"{i}"}))]
    )
    resp = types.Content(
        role="user",
        parts=[types.Part(function_response=types.FunctionResponse(id=str(i), name="read_file", response={"output": "x" * size}))],
    )
    return [call, resp]


def build(n, size):
    history = [types.Content(role="user", parts=[types.Part(text="task")])]
    for i in range(n):
        history += tool_turn(i, size)
    return history


def test_under_budget_unchanged():
    h = build(2, 100)
    assert compact(h, budget_chars=10_000) is h


def test_old_outputs_pruned_recent_kept():
    h = build(20, 5000)
    out = compact(h, budget_chars=20_000, keep_recent=6)
    assert len(out) == len(h)  # structure preserved
    assert out[2].parts[0].function_response.response["output"] == PLACEHOLDER
    assert out[-1].parts[0].function_response.response["output"] == "x" * 5000
    assert history_size(out) < history_size(h)


def test_roles_and_ids_preserved():
    h = build(10, 5000)
    out = compact(h, budget_chars=5_000, keep_recent=2)
    assert [c.role for c in out] == [c.role for c in h]
    assert out[2].parts[0].function_response.id == "0"
