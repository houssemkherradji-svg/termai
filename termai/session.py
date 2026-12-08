"""Conversation persistence in ``~/.local/share/termai/sessions``."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import sessions_dir


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-.")
    return cleaned or "session"


def session_path(name: str) -> Path:
    return sessions_dir() / f"{_safe_name(name)}.json"


def save_session(
    name: str,
    messages: List[Dict[str, Any]],
    *,
    provider: str,
    model: str,
    cwd: str,
) -> Path:
    path = session_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": name,
        "updated": time.time(),
        "provider": provider,
        "model": model,
        "cwd": cwd,
        "messages": messages,
    }
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


def load_session(name: str) -> Optional[Dict[str, Any]]:
    path = session_path(name)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def list_sessions() -> List[str]:
    directory = sessions_dir()
    if not directory.exists():
        return []
    return sorted(path.stem for path in directory.glob("*.json"))
