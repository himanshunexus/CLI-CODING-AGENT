# gemini-agent-cli

A small **coding agent for your terminal** (in the spirit of Codex CLI / Claude Code), built in
Python on the official Google Gen AI SDK (`google-genai`). You type a task in plain English; the
agent explores your project, edits files, runs commands, and reports back.

It is deliberately small and framework-free: **the agent loop is ~60 lines in `agentcli/agent.py`**,
so you can read and understand every part of it.

```
you › add a --verbose flag to cli.py and run the tests

⏺ grep 'argparse' in .
⏺ read_file cli.py
⏺ edit_file cli.py          ← shows a diff, asks y / n / a before applying
⏺ bash pytest -q            ← shows the command, asks before running
Done: added --verbose, all 12 tests pass.
```

## Setup

Requires Python 3.10+.

```bash
cd gemini-agent-cli
python -m venv .venv

# macOS / Linux                      # Windows (PowerShell)
source .venv/bin/activate            # .venv\Scripts\Activate.ps1

pip install -e ".[dev]"
cp .env.example .env                 # Windows: copy .env.example .env
# edit .env and paste your GEMINI_API_KEY (https://aistudio.google.com/apikey)
```

## Usage

```bash
agent                         # interactive chat in the current directory
agent run "explain this repo" # one-shot task, then exit
agent models                  # list model names your API key can use
agent --dir ~/myproject       # work in another directory
agent --yes                   # auto-approve writes/edits/commands (be careful)
agent --model <name>          # pick a model (or set GEMINI_MODEL in .env)
python -m agentcli            # same as `agent`
```

In chat: `/help`, `/clear` (new conversation), `/auto` (toggle auto-approve), `/exit`.

> **Model name:** the default is `gemini-3.5-flash` (set in `agentcli/config.py`). Google renames and
> retires models regularly. If you get a "model not found" error, run `agent models`, pick a name that
> supports `generateContent`, and set `GEMINI_MODEL` in `.env`.

## How it works

```
 you ─► cli.py (Typer + prompt_toolkit + Rich)
          │
          ▼
       agent.py  ── the loop ──────────────────────────────┐
          │   history (list of types.Content)              │
          ▼                                                │
       llm.py ─► Gemini (generate_content, tools declared) │
          │                                                │
          ├─ text only?  ───────────► final answer, stop   │
          └─ function_call(s)? ─► permissions.py (y/n/a)   │
                                   ─► tools/*.run()        │
                                   ─► function_response ───┘
```

The loop (simplified):

```python
history.append(user_message)
for _ in range(max_iterations):
    response = llm.generate(history)
    history.append(response.content)           # keep exactly as received
    calls = function_calls(response)
    if not calls:
        return response.text                   # model is done
    history.append(run_tools(calls))           # results go back as a "user" turn
```

| File | Responsibility |
|---|---|
| `agent.py` | The loop, tool dispatch, error handling, Ctrl+C recovery |
| `llm.py` | Gemini client wrapper, retries with backoff, model listing |
| `tools/` | `read_file`, `list_dir`, `grep`, `write_file`, `edit_file`, `bash` (one file each, shared `Tool` base class; schemas generated from Pydantic models) |
| `permissions.py` | Diff / command preview and y / n / always prompt for risky tools |
| `context.py` | Keeps history inside a size budget by pruning old tool output |
| `ui.py` | Rich terminal rendering behind a small interface (so tests run headless) |
| `prompts.py` | System prompt (working dir, OS, date, working rules) |
| `config.py` | Settings from env / `.env` / flags |

### Adding a tool

Create `agentcli/tools/my_tool.py` with an `args_model` (Pydantic), `name`, `description` and `run()`,
then add it to `default_registry()` in `tools/__init__.py`. Its JSON schema is generated automatically.
Set `requires_permission = True` if it changes anything.

## Safety

- **File access is confined to the working directory** (paths are resolved and checked; `..` and absolute paths outside are refused).
- **Writes, edits and shell commands ask first**, with a diff/command preview. Read-only tools never prompt.
- A small **blocklist** refuses obviously destructive commands (`rm -rf /`, `mkfs`, fork bombs, `shutdown`...) even with `--yes`. This is a safety net, **not a sandbox**: an approved command runs with your user's permissions. Use `--yes` only in directories you can afford to lose, ideally inside git.
- Shell commands run with no stdin, a timeout (default 60s) and truncated output.
- Max-iterations cap (default 25) stops runaway loops.
- Your code and the tool outputs are sent to the Gemini API as part of the conversation. Don't point it at secrets.

## Tests

```bash
pytest -q
```

The suite covers each tool, the permission flow, the agent loop (with a scripted fake model), context
pruning, Ctrl+C recovery, and that the tool schemas build into the real SDK types. No API key or
network needed.

## Known limitations (good next steps)

1. **No streaming**: you see a spinner, then the full reply. Next: `generate_content_stream` and print as it arrives.
2. **Context handling is pruning only**: old tool output is replaced by a placeholder. Next: LLM summarization of old turns, real token counts via the API's count-tokens endpoint.
3. **No session persistence**: `/clear` or exit loses the conversation. Next: save/resume history as JSON.
4. **Single agent**: Next: a `spawn_agent(task)` tool that runs a fresh loop with its own context and returns only a summary (sub-agents).
5. **No benchmark harness**: Next: a folder of small tasks ("fix this failing test") and a script that measures success rate, steps and tokens.
6. **Windows**: the `bash` tool uses the system shell (`cmd.exe` on Windows), so the model is told the OS but may still write POSIX commands. WSL works best.
