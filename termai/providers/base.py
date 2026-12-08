"""Provider abstractions shared by every backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ToolCall:
    """A model request to run a tool."""

    id: str
    name: str
    arguments: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments": self.arguments}


@dataclass
class AssistantTurn:
    """A single assistant response from a provider."""

    content: Optional[str] = None
    tool_calls: List[ToolCall] = field(default_factory=list)


class ProviderError(RuntimeError):
    """Raised when a provider returns an error response."""


class Provider:
    """Base class for chat providers.

    Messages are passed as a provider-agnostic list of dicts:

    * ``{"role": "user", "content": str}``
    * ``{"role": "assistant", "content": str | None, "tool_calls": [...]}``
    * ``{"role": "tool", "tool_call_id": str, "name": str, "content": str}``
    """

    name = "provider"
    model = ""

    def chat(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AssistantTurn:  # pragma: no cover - interface
        raise NotImplementedError
