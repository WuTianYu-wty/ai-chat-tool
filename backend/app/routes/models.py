"""GET /api/models — 返回可用模型列表，不含 API key 等敏感信息。"""

from fastapi import APIRouter

from app.schemas import ModelOut

router = APIRouter()

BUILTIN_MODELS: list[dict] = [
    {
        "id": "deepseek-chat",
        "name": "DeepSeek Chat",
        "provider": "DeepSeek",
        "context_window": 128000,
        "latency": "medium",
    },
    {
        "id": "qwen-plus",
        "name": "Qwen Plus",
        "provider": "Alibaba Cloud",
        "context_window": 128000,
        "latency": "medium",
    },
    {
        "id": "claude-code-backend",
        "name": "Claude Code Backend",
        "provider": "Anthropic",
        "context_window": 200000,
        "latency": "medium",
    },
]


@router.get("/api/models", response_model=list[ModelOut])
def list_models():
    """返回可用模型列表，不含 API key 等敏感字段。"""
    return [ModelOut(**m) for m in BUILTIN_MODELS]
