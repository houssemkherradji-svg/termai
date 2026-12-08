# termai

**Your own AI agent, right in the terminal.** Multi-provider, with real tools:
read/write/edit files, run shell commands, search with globs and fetch the web.

```text
╭──────────────────────────────────────────────────────╮
│ termai v0.1.0                                        │
│ provider: anthropic   model: claude-sonnet-4-5       │
│ cwd: /home/you/project                               │
│ tools: on   auto-approve: False   session: session-… │
│ type /help for commands, /exit to quit               │
╰──────────────────────────────────────────────────────╯

you › find the bug in src/parser.py and fix it

▸ read_file  {"path": "src/parser.py"}
  …def parse(tokens):… 
▸ run_shell  {"command": "pytest -q"}
  3 passed, 1 failed [exit code: 1]
▸ edit_file  {"path": "src/parser.py", "old_string": "…", "new_string": "…"}
termai
Fixed the off-by-one in the token cursor. Tests now pass (4 passed).
```

## Features

- **Multi-provider** — OpenAI, Anthropic (Claude), and Ollama / any
  OpenAI-compatible endpoint (LM Studio, vLLM, OpenRouter, …).
- **Real tools** — `read_file`, `write_file`, `edit_file`, `list_dir`, `glob`,
  `run_shell`, `web_fetch`.
- **Safe by default** — writes, edits and shell commands ask for approval;
  file tools are confined to the working directory unless you opt out.
- **Sessions** — conversations are saved and can be resumed with `--session`.
- **Nice terminal UI** — markdown rendering and tool-call traces via
  [rich](https://github.com/Textualize/rich).
- **Small dependency surface** — just `httpx` and `rich`.

## Install

```bash
git clone https://github.com/houssemkherradji-svg/termai.git
cd termai

# Recommended: isolated install
pipx install .

# or with plain pip
pip install .
```

After installation the `termai` command is available everywhere.

You need **Python 3.9+**.

## Quick start

```bash
# OpenAI
export OPENAI_API_KEY="sk-..."
termai --provider openai --model gpt-4o

# Anthropic (Claude)
export ANTHROPIC_API_KEY="sk-ant-..."
termai --provider anthropic --model claude-sonnet-4-5

# Local models with Ollama (no API key, no cloud)
ollama serve            # in another terminal
ollama pull llama3.1
termai --provider ollama --model llama3.1
```

Run `termai` with no flags to use the provider stored in your config.

## Providers

| Provider | Flag | Default model | Requires |
| --- | --- | --- | --- |
| OpenAI | `--provider openai` | `gpt-4o` | `OPENAI_API_KEY` |
| Anthropic | `--provider anthropic` | `claude-sonnet-4-5` | `ANTHROPIC_API_KEY` |
| Ollama | `--provider ollama` | `llama3.1` | local Ollama server |

### Any OpenAI-compatible API

Point `--base-url` at any server that speaks the OpenAI chat completions API:

```bash
# LM Studio
termai --provider openai --base-url http://localhost:1234/v1 --model local-model

# OpenRouter
export OPENAI_API_KEY="sk-or-..."
termai --provider openai --base-url https://openrouter.ai/api/v1 --model anthropic/claude-3.5-sonnet
```

## Usage

```bash
termai                      # start a chat in the current directory
termai --cwd ~/project      # run the agent against another directory
termai --no-tools           # plain chat, no tool access
termai -y                   # auto-approve tool actions (use with care)
termai --session work       # save/resume a named session
termai sessions             # list saved sessions
termai config init          # create ~/.config/termai/config.json
termai config show          # show config (API keys masked)
termai config path          # print the config path
```

### In-chat commands

| Command | Description |
| --- | --- |
| `/help` | Show help |
| `/new` | Start a fresh conversation |
| `/tools` | List available tools |
| `/model` | Show current provider/model |
| `/session [name]` | Show or rename the session |
| `/clear` | Clear the screen |
| `/exit`, `/quit` | Quit |

## Configuration

`termai config init` creates `~/.config/termai/config.json`:

```json
{
  "provider": "openai",
  "model": "gpt-4o",
  "openai_base_url": "https://api.openai.com/v1",
  "anthropic_base_url": "https://api.anthropic.com",
  "ollama_host": "http://localhost:11434",
  "max_tokens": 4096,
  "temperature": 0.2,
  "auto_approve": false,
  "max_tool_rounds": 12,
  "allow_outside_cwd": false,
  "api_keys": {}
}
```

Environment variables override the file:

| Variable | Purpose |
| --- | --- |
| `TERMAI_PROVIDER` | Default provider |
| `TERMAI_MODEL` | Default model |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `OLLAMA_API_KEY` | API keys |
| `OPENAI_BASE_URL` / `ANTHROPIC_BASE_URL` / `OLLAMA_HOST` | Endpoints |
| `TERMAI_MAX_TOKENS`, `TERMAI_TEMPERATURE` | Generation settings |
| `TERMAI_AUTO_APPROVE`, `TERMAI_ALLOW_OUTSIDE_CWD` | Safety toggles |
| `TERMAI_MAX_TOOL_ROUNDS` | Max tool iterations per turn |

The config file is written with `0600` permissions.

## Tools

| Tool | What it does |
| --- | --- |
| `read_file` | Read a file with line numbers (optional range) |
| `write_file` | Create or overwrite a file |
| `edit_file` | Exact-string replacement (unique by default) |
| `list_dir` | List a directory |
| `glob` | Find files by pattern (`**/*.py`) |
| `run_shell` | Run a command, returns output + exit code |
| `web_fetch` | Fetch a URL and return text |

## Security

- File tools refuse paths outside the working directory unless you pass
  `--allow-outside-cwd` (or set `allow_outside_cwd`).
- `write_file`, `edit_file` and `run_shell` require confirmation unless you
  pass `-y` / `--yes` or set `auto_approve`.
- The model can still be wrong. Review diffs and commands before approving,
  and never run auto-approve on a machine you do not trust.
- API keys live in your config or environment; they are never printed in full.

## Development

```bash
git clone https://github.com/houssemkherradji-svg/termai.git
cd termai
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

Layout:

```text
termai/
  cli.py               # argument parsing + interactive loop
  agent.py             # model <-> tool loop
  tools.py             # tool specs + implementations
  config.py            # config + env handling
  session.py           # saved conversations
  providers/
    base.py            # shared dataclasses
    openai_compat.py   # OpenAI / Ollama / compatible APIs
    anthropic.py       # Claude Messages API
```

## License

MIT © 2026 DarkPirate
