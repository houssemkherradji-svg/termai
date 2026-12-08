"""The agent loop: model -> tool calls -> observations -> model."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .prompts import build_system_prompt
from .providers.base import Provider
from . import tools as tools_module


class Agent:
    def __init__(
        self,
        provider: Provider,
        config: Config,
        cwd: str,
        *,
        tools_enabled: bool = True,
        confirm: Optional[Callable[[str], bool]] = None,
        on_event: Optional[Callable[..., None]] = None,
        messages: Optional[List[Dict[str, Any]]] = None,
        os_name: str = "unknown",
        mode: str = "general",
    ) -> None:
        self.provider = provider
        self.config = config
        self.cwd = cwd
        self.tools_enabled = tools_enabled
        self.confirm = confirm
        self.on_event = on_event or (lambda *args, **kwargs: None)
        self.messages: List[Dict[str, Any]] = messages or []
        self.os_name = os_name
        self.mode = mode

    # -- system prompt ---------------------------------------------------
    def system_prompt(self) -> str:
        return build_system_prompt(self.mode, self.cwd, self.os_name)

    # -- one user turn ---------------------------------------------------
    def run(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})
        specs = tools_module.TOOL_SPECS if self.tools_enabled else []

        for _ in range(self.config.max_tool_rounds + 1):
            self.on_event("thinking")
            turn = self.provider.chat(self.system_prompt(), self.messages, specs)

            assistant: Dict[str, Any] = {
                "role": "assistant",
                "content": turn.content,
            }
            if turn.tool_calls:
                assistant["tool_calls"] = [call.to_dict() for call in turn.tool_calls]
            self.messages.append(assistant)

            if not turn.tool_calls:
                return turn.content or ""

            for call in turn.tool_calls:
                self.on_event("tool_call", call.name, call.arguments)
                observation = tools_module.execute_tool(
                    call.name,
                    call.arguments,
                    cwd=self.cwd,
                    confirm=self.confirm,
                    auto_approve=self.config.auto_approve,
                    allow_outside_cwd=self.config.allow_outside_cwd,
                )
                self.on_event("tool_result", call.name, observation)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": observation,
                    }
                )

        return (
            "Stopped: reached the maximum number of tool rounds "
            f"({self.config.max_tool_rounds}). Try a more specific request "
            "or raise max_tool_rounds in the config."
        )
