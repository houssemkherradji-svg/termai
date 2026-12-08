# Python programming notes

## Project hygiene
- Use a virtualenv: `python -m venv .venv && . .venv/bin/activate`
- Pin dependencies in `pyproject.toml`; use `pip install -e ".[dev]"`.
- Format and lint: `ruff format`, `ruff check`; type-check with `mypy`.
- Tests: `pytest -q`, keep tests fast and deterministic.

## Idioms
- Prefer `pathlib.Path` over string paths.
- Use context managers (`with open(...)`) for files.
- Use `dataclasses` for plain records; `typing` for annotations.
- Handle errors explicitly; avoid bare `except`.
- Use `subprocess.run([...], check=...)` (never `shell=True` with untrusted input).
- Use `argparse` for CLI; `rich` for terminal output.
- `logging` over `print` for libraries; `print` is fine for CLIs.

## Security
- Never hardcode secrets; read from env or a 0600 config file.
- Validate and constrain filesystem paths; avoid path traversal.
- Treat external input (HTTP, files, CLI) as untrusted.
- Avoid `pickle`/`eval` on untrusted data; prefer JSON.

## Performance
- Use generators and streaming for large data.
- Batch I/O; avoid repeated network calls.
- Profile before optimising: `cProfile`, `py-spy`.

## Packaging
- `pyproject.toml` with `[project]` metadata and console scripts.
- Build: `python -m build`; publish to PyPI only when ready.
