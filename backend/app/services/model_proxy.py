"""Model streaming boundary.

无前端运行时配置时使用 deterministic mock stream；配置齐全时按
OpenAI-compatible chat-completions SSE 代理请求。
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx


def _runtime_value(runtime_config: Any, name: str) -> str:
    value = getattr(runtime_config, name, "")
    if value is None:
        return ""
    return str(value).strip()


def _has_runtime_provider(runtime_config: Any | None) -> bool:
    if runtime_config is None:
        return False
    return all(
        [
            _runtime_value(runtime_config, "base_url"),
            _runtime_value(runtime_config, "api_key"),
            _runtime_value(runtime_config, "model_id"),
        ]
    )


def effective_model_id(model_id: str, runtime_config: Any | None = None) -> str:
    """返回实际发给 provider 并写入会话历史的模型 ID。"""
    if _has_runtime_provider(runtime_config):
        return _runtime_value(runtime_config, "model_id")
    return model_id


def _chat_completions_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        return normalized
    return normalized + "/chat/completions"


def _clean_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    clean: list[dict[str, str]] = []
    for message in messages:
        role = str(message.get("role") or "user")
        content = str(message.get("content") or "")
        if content:
            clean.append({"role": role, "content": content})
    return clean


def _create_async_client(*, timeout: httpx.Timeout) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout)


async def _stream_openai_compatible(
    *,
    runtime_config: Any,
    messages: list[dict[str, str]],
) -> AsyncIterator[str]:
    endpoint = _chat_completions_url(_runtime_value(runtime_config, "base_url"))
    headers = {
        "authorization": f"Bearer {_runtime_value(runtime_config, 'api_key')}",
        "content-type": "application/json",
    }
    payload = {
        "model": _runtime_value(runtime_config, "model_id"),
        "messages": _clean_messages(messages),
        "stream": True,
    }

    timeout = httpx.Timeout(60.0, connect=10.0)
    async with _create_async_client(timeout=timeout) as client:
        async with client.stream("POST", endpoint, headers=headers, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue

                data = line.removeprefix("data:").strip()
                if not data or data == "[DONE]":
                    continue

                yield data


async def stream_response(
    *,
    settings: Any,
    model_id: str,
    messages: list[dict[str, str]],
    runtime_config: Any | None = None,
) -> AsyncIterator[str]:
    if _has_runtime_provider(runtime_config):
        async for chunk in _stream_openai_compatible(runtime_config=runtime_config, messages=messages):
            yield chunk
        return

    latest_user_message = next(
        (message["content"] for message in reversed(messages) if message.get("role") == "user"),
        "",
    )
    text = f"本地模型模拟回复：已收到「{latest_user_message}」。"
    midpoint = max(1, len(text) // 2)

    yield text[:midpoint]
    yield text[midpoint:]
