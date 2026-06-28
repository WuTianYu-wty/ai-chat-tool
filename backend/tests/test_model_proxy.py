"""Direct tests for the OpenAI-compatible model proxy boundary."""

import asyncio
import json

import httpx

import app.services.model_proxy as model_proxy
from app.schemas import RuntimeModelConfig


def _collect_stream(stream):
    async def collect():
        chunks = []
        async for chunk in stream:
            chunks.append(chunk)
        return chunks

    return asyncio.run(collect())


def test_stream_response_uses_openai_compatible_runtime_config(monkeypatch):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            content=(
                'data: {"choices":[{"delta":{"content":"第一段"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"第二段"}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    transport = httpx.MockTransport(handler)

    def create_client(*, timeout):
        return httpx.AsyncClient(transport=transport, timeout=timeout)

    monkeypatch.setattr(model_proxy, "_create_async_client", create_client)

    chunks = _collect_stream(
        model_proxy.stream_response(
            settings=object(),
            model_id="deepseek-chat",
            messages=[{"role": "user", "content": "你好"}],
            runtime_config=RuntimeModelConfig(
                baseUrl="http://127.0.0.1:11434/v1",
                apiKey="sk-local",
                modelId="qwen3-local",
            ),
        )
    )

    assert chunks == [
        '{"choices":[{"delta":{"content":"第一段"}}]}',
        '{"choices":[{"delta":{"content":"第二段"}}]}',
    ]
    assert captured["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert captured["authorization"] == "Bearer sk-local"
    assert captured["payload"] == {
        "model": "qwen3-local",
        "messages": [{"role": "user", "content": "你好"}],
        "stream": True,
    }


def test_effective_model_id_prefers_complete_runtime_config():
    config = RuntimeModelConfig(
        baseUrl="http://127.0.0.1:11434/v1",
        apiKey="sk-local",
        modelId="qwen3-local",
    )

    assert model_proxy.effective_model_id("deepseek-chat", config) == "qwen3-local"
    assert model_proxy.effective_model_id("deepseek-chat", RuntimeModelConfig()) == "deepseek-chat"
