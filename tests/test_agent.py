from google.genai import types

from agentcli.agent import Agent
from agentcli.permissions import PermissionManager
from agentcli.tools import default_registry

from conftest import FakeLLM, call_response, text_response


def make_agent(ctx, responses, auto=True, ask=None, **kw):
    perms = PermissionManager(auto_approve=auto, ask_fn=ask)
    llm = FakeLLM(responses)
    return Agent(llm, default_registry(), perms, ctx, **kw), llm


def test_plain_answer_no_tools(ctx):
    agent, llm = make_agent(ctx, [text_response("Hello!")])
    assert agent.run("hi") == "Hello!"
    assert [c.role for c in agent.history] == ["user", "model"]


def test_tool_loop_writes_file_then_answers(ctx):
    agent, llm = make_agent(
        ctx,
        [
            call_response(("write_file", {"path": "hello.py", "content": "print('hi')\n"})),
            call_response(("bash", {"command": "python3 hello.py"})),
            text_response("Created and ran hello.py."),
        ],
    )
    answer = agent.run("make hello.py and run it")
    assert answer == "Created and ran hello.py."
    assert (ctx.workdir / "hello.py").exists()
    assert [c.role for c in agent.history] == ["user", "model", "user", "model", "user", "model"]
    # the bash result was fed back to the model
    fr = agent.history[4].parts[0].function_response
    assert fr.name == "bash" and "hi" in fr.response["output"]
    assert fr.id == "call-0"
    assert len(llm.calls) == 3


def test_parallel_calls_answered_in_one_turn(ctx):
    (ctx.workdir / "a.txt").write_text("A")
    (ctx.workdir / "b.txt").write_text("B")
    agent, _ = make_agent(
        ctx,
        [
            call_response(("read_file", {"path": "a.txt"}), ("read_file", {"path": "b.txt"})),
            text_response("done"),
        ],
    )
    agent.run("read both")
    results = agent.history[2].parts
    assert len(results) == 2 and all(p.function_response for p in results)


def test_tool_error_is_returned_to_model_not_raised(ctx):
    agent, _ = make_agent(
        ctx,
        [call_response(("read_file", {"path": "missing.txt"})), text_response("It does not exist.")],
    )
    assert agent.run("read it") == "It does not exist."
    fr = agent.history[2].parts[0].function_response
    assert "error" in fr.response and "not found" in fr.response["error"].lower()


def test_unknown_tool(ctx):
    agent, _ = make_agent(ctx, [call_response(("nope", {})), text_response("ok")])
    agent.run("x")
    assert "Unknown tool" in agent.history[2].parts[0].function_response.response["error"]


def test_permission_denied_blocks_write(ctx):
    agent, _ = make_agent(
        ctx,
        [call_response(("write_file", {"path": "x.txt", "content": "hi"})), text_response("Understood.")],
        auto=False,
        ask=lambda tool, summary: "n",
    )
    agent.run("write x")
    assert not (ctx.workdir / "x.txt").exists()
    assert "denied" in agent.history[2].parts[0].function_response.response["error"]


def test_always_allow_only_prompts_once(ctx):
    asked = []

    def ask(tool, summary):
        asked.append(tool.name)
        return "a"

    agent, _ = make_agent(
        ctx,
        [
            call_response(("write_file", {"path": "1.txt", "content": "1"})),
            call_response(("write_file", {"path": "2.txt", "content": "2"})),
            text_response("done"),
        ],
        auto=False,
        ask=ask,
    )
    agent.run("write two files")
    assert asked == ["write_file"]
    assert (ctx.workdir / "2.txt").exists()


def test_read_only_tools_never_prompt(ctx):
    (ctx.workdir / "f.txt").write_text("x")

    def ask(tool, summary):
        raise AssertionError("should not prompt for read-only tools")

    agent, _ = make_agent(
        ctx, [call_response(("read_file", {"path": "f.txt"}), ("list_dir", {})), text_response("ok")], auto=False, ask=ask
    )
    agent.run("look")


def test_dangerous_bash_refused_even_with_auto_approve(ctx):
    agent, _ = make_agent(ctx, [call_response(("bash", {"command": "rm -rf /"})), text_response("ok")])
    agent.run("wipe it")
    assert "Refused" in agent.history[2].parts[0].function_response.response["error"]


def test_max_iterations_stops_runaway_loop(ctx):
    looping = [call_response(("list_dir", {})) for _ in range(10)]
    agent, llm = make_agent(ctx, looping, max_iterations=3)
    result = agent.run("loop forever")
    assert "Stopped after 3 steps" in result
    assert len(llm.calls) == 3
    assert agent.history[-1].role == "user"  # ends on tool results, so the next message is valid


def test_history_sent_to_model_grows_each_step(ctx):
    agent, llm = make_agent(ctx, [call_response(("list_dir", {})), text_response("done")])
    agent.run("go")
    assert len(llm.calls[0]) == 1 and len(llm.calls[1]) == 3


def test_second_message_keeps_conversation(ctx):
    agent, llm = make_agent(ctx, [text_response("one"), text_response("two")])
    agent.run("first")
    agent.run("second")
    assert [c.role for c in llm.calls[1]] == ["user", "model", "user"]


def test_reset_clears_history(ctx):
    agent, _ = make_agent(ctx, [text_response("a")])
    agent.run("x")
    agent.reset()
    assert agent.history == []


def test_thought_parts_not_shown_but_kept(ctx):
    resp = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text="secret reasoning", thought=True), types.Part(text="Answer.")],
                )
            )
        ]
    )
    agent, _ = make_agent(ctx, [resp])
    assert agent.run("q") == "Answer."
    assert len(agent.history[1].parts) == 2


def test_empty_model_response_raises(ctx):
    import pytest

    from agentcli.agent import AgentError

    empty = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[]))])
    agent, _ = make_agent(ctx, [empty])
    with pytest.raises(AgentError):
        agent.run("q")


def test_interrupt_repair_adds_missing_function_responses(ctx):
    agent, _ = make_agent(ctx, [])
    agent.history = [
        types.Content(role="user", parts=[types.Part(text="go")]),
        call_response(("bash", {"command": "sleep 100"})).candidates[0].content,
    ]
    agent._repair_history()
    assert agent.history[-1].role == "user"
    fr = agent.history[-1].parts[0].function_response
    assert fr.name == "bash" and "Interrupted" in fr.response["error"]
