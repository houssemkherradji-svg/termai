"""Configuration loading for termai.

Configuration is read from ``~/.config/termai/config.json`` (or
``$XDG_CONFIG_HOME/termai/config.json``) and can be overridden by environment
variables. API keys are never written to logs and the config file is created
with ``0600`` permissions.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Dict, Optional

APP_NAME = "termai"

DEFAULT_MODELS = {
    "openai": "gpt-4o",
    "anthropic": "claude-sonnet-4-5",
    "ollama": "llama3.1",
}

_TRUE = {"1", "true", "yes", "on"}


def _xdg(env_name: str, fallback: Path) -> Path:
    value = os.environ.get(env_name)
    return Path(value) if value else fallback


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", Path.home() / ".config") / APP_NAME


def data_dir() -> Path:
    return _xdg("XDG_DATA_HOME", Path.home() / ".local" / "share") / APP_NAME


def config_path() -> Path:
    return config_dir() / "config.json"


def sessions_dir() -> Path:
    return data_dir() / "sessions"


@dataclass
class Config:
    provider: str = "openai"
    model: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_base_url: str = "https://api.anthropic.com"
    ollama_host: str = "http://localhost:11434"
    max_tokens: int = 4096
    temperature: float = 0.2
    auto_approve: bool = False
    max_tool_rounds: int = 12
    allow_outside_cwd: bool = False
    api_keys: Dict[str, str] = field(default_factory=dict)

    # -- loading / saving -------------------------------------------------
    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        path = config_path()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raw = {}
            known = {f.name for f in fields(cls)}
            for key, value in raw.items():
                if key in known:
                    setattr(cfg, key, value)
        cfg._apply_env()
        return cfg

    def _apply_env(self) -> None:
        env = os.environ
        if env.get("TERMAI_PROVIDER"):
            self.provider = env["TERMAI_PROVIDER"]
        if env.get("TERMAI_MODEL"):
            self.model = env["TERMAI_MODEL"]
        if env.get("OPENAI_BASE_URL"):
            self.openai_base_url = env["OPENAI_BASE_URL"]
        if env.get("ANTHROPIC_BASE_URL"):
            self.anthropic_base_url = env["ANTHROPIC_BASE_URL"]
        if env.get("OLLAMA_HOST"):
            host = env["OLLAMA_HOST"]
            if not host.startswith(("http://", "https://")):
                host = "http://" + host
            self.ollama_host = host
        if env.get("TERMAI_MAX_TOKENS"):
            try:
                self.max_tokens = int(env["TERMAI_MAX_TOKENS"])
            except ValueError:
                pass
        if env.get("TERMAI_TEMPERATURE"):
            try:
                self.temperature = float(env["TERMAI_TEMPERATURE"])
            except ValueError:
                pass
        if env.get("TERMAI_AUTO_APPROVE", "").lower() in _TRUE:
            self.auto_approve = True
        if env.get("TERMAI_ALLOW_OUTSIDE_CWD", "").lower() in _TRUE:
            self.allow_outside_cwd = True
        if env.get("TERMAI_MAX_TOOL_ROUNDS"):
            try:
                self.max_tool_rounds = int(env["TERMAI_MAX_TOOL_ROUNDS"])
            except ValueError:
                pass

    def save(self) -> Path:
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return path

    # -- helpers ----------------------------------------------------------
    def api_key(self, provider: Optional[str] = None) -> Optional[str]:
        provider = provider or self.provider
        env_name = {
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "ollama": "OLLAMA_API_KEY",
        }.get(provider)
        if env_name and os.environ.get(env_name):
            return os.environ[env_name]
        return self.api_keys.get(provider)

    def resolved_model(self, provider: Optional[str] = None) -> str:
        provider = provider or self.provider
        if self.model:
            return self.model
        return DEFAULT_MODELS.get(provider, "gpt-4o")
