"""Tools the agent can call: files, shell, web, binaries and knowledge.

Every tool returns a plain string observation. Errors are returned as text so
the model can recover instead of crashing the session.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

MAX_OBSERVATION_CHARS = 20_000
MAX_GLOB_RESULTS = 200

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
GHIDRA_SCRIPT_DIR = Path(__file__).parent / "ghidra_scripts"

Confirm = Callable[[str], bool]


class ToolError(Exception):
    """A user-facing tool failure."""


TOOL_SPECS: List[Dict[str, Any]] = [
    {
        "name": "read_file",
        "description": (
            "Read a text file from the working directory. Returns the content "
            "with line numbers. Use start_line/end_line for large files."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path."},
                "start_line": {"type": "integer", "description": "1-based start."},
                "end_line": {"type": "integer", "description": "1-based end (inclusive)."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Create or overwrite a file with the given content. Parent folders "
            "are created automatically. Prefer edit_file for small changes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path."},
                "content": {"type": "string", "description": "Full file content."},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Replace an exact string in a file. By default old_string must "
            "appear exactly once. Set replace_all to replace every occurrence."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path."},
                "old_string": {"type": "string", "description": "Exact text to find."},
                "new_string": {"type": "string", "description": "Replacement text."},
                "replace_all": {"type": "boolean", "default": False},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
    {
        "name": "list_dir",
        "description": "List the entries of a directory (files and folders).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative directory path.", "default": "."}
            },
        },
    },
    {
        "name": "glob",
        "description": (
            "Find files matching a glob pattern, e.g. '**/*.py' or 'src/*.ts'. "
            "Returns matching paths relative to the working directory."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern."},
                "path": {"type": "string", "description": "Base directory.", "default": "."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "run_shell",
        "description": (
            "Run a shell command in the working directory and return combined "
            "stdout/stderr plus the exit code. Requires user approval unless "
            "auto-approve is enabled."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Command to run."},
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds (default 120).",
                    "default": 120,
                },
            },
            "required": ["command"],
        },
    },
    {
        "name": "web_fetch",
        "description": "Fetch a URL and return its text content (HTML is stripped).",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "HTTP(S) URL to fetch."},
                "max_chars": {"type": "integer", "default": 8000},
            },
            "required": ["url"],
        },
    },
    {
        "name": "knowledge",
        "description": (
            "Search or read the built-in knowledge base of cheatsheets "
            "(security recon, web/network security, privesc, reverse "
            "engineering, Ghidra, Python, Git). Pass topic to read a page, "
            "query to search, or neither to list topics."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic name, e.g. 'ghidra'."},
                "query": {"type": "string", "description": "Text to search for."},
            },
        },
    },
    {
        "name": "file_info",
        "description": "Return file type, size and SHA-256 hash (useful for triage).",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File path."}},
            "required": ["path"],
        },
    },
    {
        "name": "strings_extract",
        "description": "Extract printable strings from a binary file (RE triage).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path."},
                "min_len": {"type": "integer", "description": "Min string length.", "default": 6},
                "max_items": {"type": "integer", "description": "Max strings to return.", "default": 300},
            },
            "required": ["path"],
        },
    },
    {
        "name": "binary_info",
        "description": (
            "Show binary headers/sections using readelf (ELF) or objdump. "
            "Useful to identify architecture, PIE, sections and protections."
        ),
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Binary path."}},
            "required": ["path"],
        },
    },
    {
        "name": "disassemble",
        "description": (
            "Disassemble a binary with objdump (Intel syntax). Optionally limit "
            "to one symbol/function."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Binary path."},
                "symbol": {"type": "string", "description": "Optional function name."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "ghidra_analyze",
        "description": (
            "Analyze a binary with Ghidra headless and return its function list. "
            "Requires Ghidra (set GHIDRA_HOME or have analyzeHeadless on PATH)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Binary path."},
                "timeout": {"type": "integer", "description": "Seconds (default 300).", "default": 300},
            },
            "required": ["path"],
        },
    },
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _truncate(text: str, limit: int = MAX_OBSERVATION_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} characters]"


def _resolve(path: str, cwd: str, allow_outside_cwd: bool) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = Path(cwd) / candidate
    candidate = candidate.resolve()
    root = Path(cwd).resolve()
    if not allow_outside_cwd:
        if candidate != root and root not in candidate.parents:
            raise ToolError(
                f"Refusing to access '{path}': outside working directory {root}"
            )
    return candidate


def _confirm(confirm: Optional[Confirm], auto_approve: bool, message: str) -> bool:
    if auto_approve or confirm is None:
        return True
    return confirm(message)


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


# ---------------------------------------------------------------------------
# file / shell / web tools
# ---------------------------------------------------------------------------
def _read_file(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise ToolError(f"Could not read {args['path']}: {exc}") from exc

    start = max(1, int(args.get("start_line") or 1))
    end = int(args.get("end_line") or len(lines))
    end = min(end, len(lines))
    selected = lines[start - 1 : end]
    numbered = "\n".join(
        f"{start + offset:6d}\t{line}" for offset, line in enumerate(selected)
    )
    if not numbered:
        return "(empty file)"
    return _truncate(numbered)


def _write_file(
    args: Dict[str, Any], cwd: str, allow_outside_cwd: bool, confirm: Optional[Confirm], auto: bool
) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    content = str(args.get("content", ""))
    if not _confirm(confirm, auto, f"Write file: {path}"):
        raise ToolError("User declined the write.")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ToolError(f"Could not write {args['path']}: {exc}") from exc
    return f"Wrote {len(content)} characters to {args['path']}."


def _edit_file(
    args: Dict[str, Any], cwd: str, allow_outside_cwd: bool, confirm: Optional[Confirm], auto: bool
) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    old = str(args.get("old_string", ""))
    new = str(args.get("new_string", ""))
    replace_all = bool(args.get("replace_all", False))
    if old == "":
        raise ToolError("old_string must not be empty.")
    try:
        original = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ToolError(f"Could not read {args['path']}: {exc}") from exc

    occurrences = original.count(old)
    if occurrences == 0:
        raise ToolError("old_string was not found in the file.")
    if occurrences > 1 and not replace_all:
        raise ToolError(
            f"old_string appears {occurrences} times; provide more context or "
            "set replace_all=true."
        )
    updated = original.replace(old, new) if replace_all else original.replace(old, new, 1)
    if not _confirm(confirm, auto, f"Edit file: {path}"):
        raise ToolError("User declined the edit.")
    try:
        path.write_text(updated, encoding="utf-8")
    except OSError as exc:
        raise ToolError(f"Could not write {args['path']}: {exc}") from exc
    return f"Edited {args['path']} ({occurrences} replacement(s))."


def _list_dir(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args.get("path") or "."), cwd, allow_outside_cwd)
    if not path.is_dir():
        raise ToolError(f"Not a directory: {args.get('path')}")
    entries = []
    for entry in sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        entries.append(f"{entry.name}/" if entry.is_dir() else entry.name)
    return _truncate("\n".join(entries) if entries else "(empty directory)")


def _glob(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    base = _resolve(str(args.get("path") or "."), cwd, allow_outside_cwd)
    pattern = str(args["pattern"])
    matches = []
    for item in base.glob(pattern):
        try:
            rel = item.relative_to(Path(cwd).resolve())
        except ValueError:
            rel = item
        matches.append(f"{rel}/" if item.is_dir() else str(rel))
        if len(matches) >= MAX_GLOB_RESULTS:
            break
    if not matches:
        return "(no matches)"
    return _truncate("\n".join(sorted(matches)))


def _run_shell(
    args: Dict[str, Any], cwd: str, confirm: Optional[Confirm], auto: bool
) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        raise ToolError("command must not be empty.")
    timeout = int(args.get("timeout") or 120)
    if not _confirm(confirm, auto, f"Run shell command: {command}"):
        raise ToolError("User declined to run the command.")
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ToolError(f"Command timed out after {timeout}s.")
    except OSError as exc:
        raise ToolError(f"Could not run command: {exc}") from exc

    parts = []
    if result.stdout:
        parts.append(result.stdout.rstrip())
    if result.stderr:
        parts.append("[stderr]\n" + result.stderr.rstrip())
    parts.append(f"[exit code: {result.returncode}]")
    return _truncate("\n".join(parts))


def _web_fetch(args: Dict[str, Any]) -> str:
    url = str(args.get("url", ""))
    if not url.startswith(("http://", "https://")):
        raise ToolError("Only http(s) URLs are supported.")
    max_chars = int(args.get("max_chars") or 8000)
    try:
        response = httpx.get(
            url,
            follow_redirects=True,
            timeout=httpx.Timeout(30.0, connect=10.0),
            headers={"User-Agent": "cyberai/0.2 (+https://github.com/houssemkherradji-svg/termai)"},
        )
    except httpx.HTTPError as exc:
        raise ToolError(f"Could not fetch {url}: {exc}") from exc
    if response.status_code >= 400:
        raise ToolError(f"{url} returned HTTP {response.status_code}.")
    content_type = response.headers.get("content-type", "")
    text = response.text
    if "html" in content_type or text.lstrip().startswith("<"):
        text = _strip_html(text)
    return _truncate(text, max_chars)


# ---------------------------------------------------------------------------
# knowledge base
# ---------------------------------------------------------------------------
def _knowledge_topics() -> List[str]:
    if not KNOWLEDGE_DIR.is_dir():
        return []
    return sorted(path.stem for path in KNOWLEDGE_DIR.glob("*.md"))


def _knowledge(args: Dict[str, Any]) -> str:
    topic = str(args.get("topic") or "").strip().lower()
    query = str(args.get("query") or "").strip()
    topics = _knowledge_topics()
    if not topics:
        raise ToolError("Knowledge base not found in this installation.")

    if topic:
        if topic not in topics:
            raise ToolError(
                f"Unknown topic '{topic}'. Available: {', '.join(topics)}"
            )
        return _truncate((KNOWLEDGE_DIR / f"{topic}.md").read_text(encoding="utf-8"))

    if not query:
        return "Available topics:\n" + "\n".join(f"- {name}" for name in topics)

    results: List[str] = []
    needle = query.lower()
    for name in topics:
        text = (KNOWLEDGE_DIR / f"{name}.md").read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                results.append(f"{name}:{number}: {line.strip()}")
                if len(results) >= 100:
                    break
        if len(results) >= 100:
            break
    if not results:
        return f"No matches for {query!r}."
    return _truncate("\n".join(results))


# ---------------------------------------------------------------------------
# reverse-engineering tools
# ---------------------------------------------------------------------------
def _file_info(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    file_type = "unknown"
    file_bin = shutil.which("file")
    if file_bin:
        try:
            result = subprocess.run(
                [file_bin, "-b", str(path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.stdout.strip():
                file_type = result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass

    size = path.stat().st_size
    return (
        f"path: {args['path']}\n"
        f"size: {size} bytes\n"
        f"sha256: {digest.hexdigest()}\n"
        f"type: {file_type}"
    )


def _strings_extract(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    min_len = max(4, min(int(args.get("min_len") or 6), 64))
    max_items = max(1, int(args.get("max_items") or 300))
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ToolError(f"Could not read {args['path']}: {exc}") from exc

    pattern = re.compile(rb"[\x20-\x7e]{%d,}" % min_len)
    found = [match.group().decode("latin-1") for match in pattern.finditer(data)]
    shown = found[:max_items]
    suffix = ""
    if len(found) > len(shown):
        suffix = f"\n... ({len(found)} strings total, showing {len(shown)})"
    return _truncate("\n".join(shown) + suffix)


def _binary_info(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")

    outputs: List[str] = []
    readelf = shutil.which("readelf")
    if readelf:
        try:
            result = subprocess.run(
                [readelf, "-h", "-l", "-S", str(path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and result.stdout.strip():
                outputs.append(result.stdout)
        except (OSError, subprocess.TimeoutExpired):
            pass

    if not outputs:
        objdump = shutil.which("objdump")
        if objdump:
            try:
                result = subprocess.run(
                    [objdump, "-f", "-h", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if result.stdout.strip():
                    outputs.append(result.stdout)
                elif result.stderr.strip():
                    outputs.append(result.stderr)
            except (OSError, subprocess.TimeoutExpired):
                pass

    if not outputs:
        raise ToolError("Neither readelf nor objdump produced output (not installed?).")
    return _truncate("\n".join(outputs))


def _disassemble(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    objdump = shutil.which("objdump")
    if not objdump:
        raise ToolError("objdump is not installed.")

    command = [objdump, "-d", "-M", "intel"]
    symbol = str(args.get("symbol") or "").strip()
    if symbol:
        command.append(f"--disassemble={symbol}")
    command.append(str(path))
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"objdump failed: {exc}") from exc
    output = result.stdout or result.stderr
    if not output.strip():
        raise ToolError("objdump returned no output.")
    return _truncate(output)


def _find_ghidra() -> Optional[Path]:
    env = os.environ.get("GHIDRA_HOME")
    if env:
        candidate = Path(env).expanduser() / "support" / "analyzeHeadless"
        if candidate.is_file():
            return candidate
    which = shutil.which("analyzeHeadless")
    if which:
        return Path(which)
    patterns = [
        Path.home() / "ghidra*",
        Path.home() / "Bureau" / "ghidra*",
        Path.home() / "Desktop" / "ghidra*",
        Path("/opt/ghidra*"),
        Path("/usr/local/ghidra*"),
    ]
    for pattern in patterns:
        for directory in sorted(pattern.parent.glob(pattern.name)):
            candidates = [directory / "support" / "analyzeHeadless"]
            candidates.extend(sorted(directory.glob("*/support/analyzeHeadless")))
            for candidate in candidates:
                if candidate.is_file():
                    return candidate
    return None


def _ghidra_analyze(args: Dict[str, Any], cwd: str, allow_outside_cwd: bool) -> str:
    path = _resolve(str(args["path"]), cwd, allow_outside_cwd)
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    analyze = _find_ghidra()
    if analyze is None:
        raise ToolError(
            "Ghidra not found. Install Ghidra and set GHIDRA_HOME, or put "
            "analyzeHeadless on PATH."
        )
    timeout = int(args.get("timeout") or 300)
    project_dir = tempfile.mkdtemp(prefix="termai-ghidra-")
    command = [
        str(analyze),
        project_dir,
        "termai_project",
        "-import",
        str(path),
        "-scriptPath",
        str(GHIDRA_SCRIPT_DIR),
        "-postScript",
        "ListFunctions.java",
        "-deleteProject",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ToolError(f"Ghidra analysis timed out after {timeout}s.")
    except OSError as exc:
        raise ToolError(f"Could not run Ghidra: {exc}") from exc
    finally:
        shutil.rmtree(project_dir, ignore_errors=True)

    output = (result.stdout or "") + "\n" + (result.stderr or "")
    lines = []
    for line in output.splitlines():
        index = line.find("FUNC ")
        if index == -1:
            index = line.find("TOTAL_FUNCTIONS")
        if index != -1:
            lines.append(line[index:].rstrip())
    if not lines:
        raise ToolError(
            "Ghidra produced no function output. Last output:\n"
            + _truncate(output.strip()[-1500:])
        )
    return _truncate("\n".join(lines))


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------
def execute_tool(
    name: str,
    arguments: Dict[str, Any],
    *,
    cwd: str,
    confirm: Optional[Confirm] = None,
    auto_approve: bool = False,
    allow_outside_cwd: bool = False,
) -> str:
    """Run a tool by name and return an observation string."""
    try:
        if name == "read_file":
            return _read_file(arguments, cwd, allow_outside_cwd)
        if name == "write_file":
            return _write_file(arguments, cwd, allow_outside_cwd, confirm, auto_approve)
        if name == "edit_file":
            return _edit_file(arguments, cwd, allow_outside_cwd, confirm, auto_approve)
        if name == "list_dir":
            return _list_dir(arguments, cwd, allow_outside_cwd)
        if name == "glob":
            return _glob(arguments, cwd, allow_outside_cwd)
        if name == "run_shell":
            return _run_shell(arguments, cwd, confirm, auto_approve)
        if name == "web_fetch":
            return _web_fetch(arguments)
        if name == "knowledge":
            return _knowledge(arguments)
        if name == "file_info":
            return _file_info(arguments, cwd, allow_outside_cwd)
        if name == "strings_extract":
            return _strings_extract(arguments, cwd, allow_outside_cwd)
        if name == "binary_info":
            return _binary_info(arguments, cwd, allow_outside_cwd)
        if name == "disassemble":
            return _disassemble(arguments, cwd, allow_outside_cwd)
        if name == "ghidra_analyze":
            return _ghidra_analyze(arguments, cwd, allow_outside_cwd)
        raise ToolError(f"Unknown tool: {name}")
    except ToolError as exc:
        return f"Error: {exc}"
    except KeyError as exc:
        return f"Error: missing required argument {exc}."
    except Exception as exc:  # noqa: BLE001 - surface anything to the model
        return f"Error: {type(exc).__name__}: {exc}"
