"""The agent loop - the heart of the project.

    user message -> model -> (tool calls -> run tools -> tool results -> model)* -> final answer
"""
from __future__ import annotations

from typing import Any, Protocol

from google.genai import types

from .context import compact
from .permissions import PermissionManager
from .tools import ToolContext, ToolError, ToolRegistry
from .ui import AgentUI


class AgentError(Exception):
    """The model returned something the loop can't continue from."""


class LLM(Protocol):
    def generate(self, contents: list[types.Content]) -> types.GenerateContentResponse: ...


class Agent:
    def __init__(
        self,
        llm: LLM,
        registry: ToolRegistry,
        permissions: PermissionManager,
        ctx: ToolContext,
        ui: AgentUI | None = None,
        max_iterations: int = 25,
        context_budget: int = 400_000,
    ):
        self.llm = llm
        self.registry = registry
        self.permissions = permissions
        self.ctx = ctx
        self.ui = ui or AgentUI()
        self.max_iterations = max_iterations
        self.context_budget = context_budget
        self.history: list[types.Content] = []

    def reset(self) -> None:
        self.history = []

    # ------------------------------------------------------------------ main loop
    def run(self, user_input: str) -> str:
        """Process one user message. Returns the model's final text answer."""
        self.history.append(types.Content(role="user", parts=[types.Part(text=user_input)]))
        try:
            for _ in range(self.max_iterations):
                self.history = compact(self.history, self.context_budget)

                with self.ui.thinking():
                    response = self.llm.generate(self.history)
                content = self._model_content(response)

                # Keep the model's turn exactly as received (Gemini 3 needs its
                # thought signatures echoed back on later requests).
                self.history.append(content)

                text = "".join(p.text for p in content.parts or [] if p.text and not p.thought)
                calls = [p.function_call for p in content.parts or [] if p.function_call]
                if text.strip():
                    self.ui.on_text(text)
                if not calls:
                    return text or "(the model returned no text)"

                results = [self._run_call(call) for call in calls]
                self.history.append(types.Content(role="user", parts=results))

            message = (
                f"Stopped after {self.max_iterations} steps without finishing. "
                "Send another message to let me continue."
            )
            self.ui.on_notice(message)
            # History ends with function results (a user turn), so the next message continues cleanly.
            return message
        except KeyboardInterrupt:
            self._repair_history()
            raise

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _model_content(response: types.GenerateContentResponse) -> types.Content:
        if not response.candidates:
            reason = getattr(response.prompt_feedback, "block_reason", None)
            raise AgentError(f"The model returned no candidates (block_reason={reason}).")
        candidate = response.candidates[0]
        if candidate.content is None or not candidate.content.parts:
            raise AgentError(f"The model returned an empty response (finish_reason={candidate.finish_reason}).")
        return candidate.content

    def _run_call(self, call: types.FunctionCall) -> types.Part:
        name = call.name or ""
        raw_args: dict[str, Any] = dict(call.args or {})
        output, is_error = self._execute(name, raw_args)
        self.ui.on_tool_result(name, output, is_error)
        payload = {"error": output} if is_error else {"output": output}
        return types.Part(function_response=types.FunctionResponse(id=call.id, name=name, response=payload))

    def _execute(self, name: str, raw_args: dict[str, Any]) -> tuple[str, bool]:
        tool = self.registry.get(name)
        if tool is None:
            self.ui.on_tool_call(name, str(raw_args)[:100])
            known = ", ".join(t.name for t in self.registry.all())
            return f"Unknown tool '{name}'. Available tools: {known}.", True
        try:
            args = tool.parse(raw_args)
            self.ui.on_tool_call(name, tool.summary(args, self.ctx))
            if not self.permissions.check(tool, args, self.ctx):
                return "The user denied permission for this action. Do not retry it; ask what to do instead.", True
            return tool.run(args, self.ctx), False
        except ToolError as exc:
            return str(exc), True
        except Exception as exc:  # a buggy tool must not crash the whole session
            return f"Unexpected error in {name}: {type(exc).__name__}: {exc}", True

    def _repair_history(self) -> None:
        """After Ctrl+C: make sure every function_call in the last model turn has a response."""
        if not self.history:
            return
        last = self.history[-1]
        if last.role != "model":
            return
        calls = [p.function_call for p in last.parts or [] if p.function_call]
        if calls:
            self.history.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            function_response=types.FunctionResponse(
                                id=c.id, name=c.name or "", response={"error": "Interrupted by the user."}
                            )
                        )
                        for c in calls
                    ],
                )
            )
