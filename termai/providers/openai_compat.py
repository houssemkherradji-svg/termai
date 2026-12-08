"""OpenAI-compatible provider.

Works with the official OpenAI API, Ollama (``/v1``), LM Studio, vLLM,
OpenRouter and any other endpoint that implements the OpenAI chat
completions API with tool calling.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

import httpx

from .base import AssistantTurn, Provider, ProviderError, ToolCall


def _content_to_text(content: Any) -> Optional[str]:
    if content is None:
        return None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif "text" in block:
                    parts.append(str(block["text"]))
            elif isinstance(block, str):
                parts.append(block)
        text = "".join(parts)
        return text or None
    return str(content)


class OpenAICompatProvider(Provider):
    name = "openai"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        provider_name: str = "openai",
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: float = 300.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.name = provider_name
        self.extra_headers = extra_headers or {}
        self.timeout = timeout

    # -- message conversion ----------------------------------------------
    def _convert_messages(
        self, system: str, messages: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        converted: List[Dict[str, Any]] = []
        if system:
            converted.append({"role": "system", "content": system})
        for message in messages:
            role = message.get("role")
            if role == "tool":
                converted.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.get("tool_call_id", ""),
                        "content": message.get("content", ""),
                    }
                )
            elif role == "assistant":
                item: Dict[str, Any] = {
                    "role": "assistant",
                    "content": message.get("content"),
                }
                tool_calls = message.get("tool_calls") or []
                if tool_calls:
                    item["tool_calls"] = [
                        {
                            "id": call.get("id") or f"call_{uuid.uuid4().hex[:12]}",
                            "type": "function",
                            "function": {
                                "name": call.get("name", ""),
                                "arguments": json.dumps(
                                    call.get("arguments") or {},
                                    ensure_ascii=False,
                                ),
                            },
                        }
                        for call in tool_calls
                    ]
                converted.append(item)
            else:
                converted.append(
                    {"role": "user", "content": message.get("content", "")}
                )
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
            "messages": self._convert_messages(system, messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": tool.get("parameters", {"type": "object"}),
                    },
                }
                for tool in tools
            ]
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        headers.update(self.extra_headers)

        url = f"{self.base_url}/chat/completions"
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
                f"{self.name} HTTP {response.status_code}: {detail}"
            )

        try:
            data = response.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError) as exc:
            raise ProviderError(
                f"Unexpected response from {self.name}: {response.text[:500]}"
            ) from exc

        tool_calls: List[ToolCall] = []
        for raw_call in message.get("tool_calls") or []:
            function = raw_call.get("function") or {}
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments) if arguments.strip() else {}
                except json.JSONDecodeError:
                    arguments = {"_raw": arguments}
            if not isinstance(arguments, dict):
                arguments = {"_value": arguments}
            tool_calls.append(
                ToolCall(
                    id=raw_call.get("id") or f"call_{uuid.uuid4().hex[:12]}",
                    name=function.get("name", ""),
                    arguments=arguments,
                )
            )

        return AssistantTurn(
            content=_content_to_text(message.get("content")),
            tool_calls=tool_calls,
        )
