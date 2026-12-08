"""Anthropic (Claude) provider using the native Messages API."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

import httpx

from .base import AssistantTurn, Provider, ProviderError, ToolCall

ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        timeout: float = 300.0,
        api_version: str = ANTHROPIC_VERSION,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.api_version = api_version

    # -- message conversion ----------------------------------------------
    def _convert_messages(
        self, messages: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        converted: List[Dict[str, Any]] = []
        for message in messages:
            role = message.get("role")
            if role == "user":
                converted.append(
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": message.get("content", "")}
                        ],
                    }
                )
            elif role == "assistant":
                blocks: List[Dict[str, Any]] = []
                if message.get("content"):
                    blocks.append({"type": "text", "text": message["content"]})
                for call in message.get("tool_calls") or []:
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": call.get("id")
                            or f"toolu_{uuid.uuid4().hex[:12]}",
                            "name": call.get("name", ""),
                            "input": call.get("arguments") or {},
                        }
                    )
                if blocks:
                    converted.append({"role": "assistant", "content": blocks})
            elif role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": message.get("tool_call_id", ""),
                    "content": [
                        {"type": "text", "text": message.get("content", "")}
                    ],
                }
                # Consecutive tool results must live in a single user message.
                if (
                    converted
                    and converted[-1]["role"] == "user"
                    and isinstance(converted[-1]["content"], list)
                    and converted[-1]["content"]
                    and all(
                        item.get("type") == "tool_result"
                        for item in converted[-1]["content"]
                    )
                ):
                    converted[-1]["content"].append(block)
                else:
                    converted.append({"role": "user", "content": [block]})
        return converted

    # -- request ---------------------------------------------------------
    def chat(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AssistantTurn:
        payload: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": self._convert_messages(messages),
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [
                {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "input_schema": tool.get("parameters", {"type": "object"}),
                }
                for tool in tools
            ]

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.api_version,
            "content-type": "application/json",
        }

        url = f"{self.base_url}/v1/messages"
        try:
            response = httpx.post(
                url,
                headers=headers,
                json=payload,
                timeout=httpx.Timeout(self.timeout, connect=20.0),
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Could not reach {url}: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text[:800]
            raise ProviderError(
                f"anthropic HTTP {response.status_code}: {detail}"
            )

        try:
            data = response.json()
            blocks = data["content"]
        except (ValueError, KeyError) as exc:
            raise ProviderError(
                f"Unexpected response from anthropic: {response.text[:500]}"
            ) from exc

        text_parts: List[str] = []
        tool_calls: List[ToolCall] = []
        for block in blocks:
            block_type = block.get("type")
            if block_type == "text":
                text_parts.append(block.get("text", ""))
            elif block_type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.get("id") or f"toolu_{uuid.uuid4().hex[:12]}",
                        name=block.get("name", ""),
                        arguments=block.get("input") or {},
                    )
                )

        text = "".join(text_parts).strip()
        return AssistantTurn(content=text or None, tool_calls=tool_calls)
