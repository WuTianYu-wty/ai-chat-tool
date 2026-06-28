"""Pydantic 请求/响应模型。

所有面向 JSON API 的字段均使用 camelCase 别名，
内部 Python 属性保持 snake_case，通过 `populate_by_name=True` 双向兼容。
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ── Models API ──────────────────────────────────────────────────────────────

class ModelOut(BaseModel):
    """GET /api/models 返回的单个模型条目。"""

    id: str
    name: str
    provider: str
    context_window: int = Field(alias="contextWindow")
    latency: str

    model_config = ConfigDict(populate_by_name=True)


# ── Runtime model config ────────────────────────────────────────────────────

class RuntimeModelConfig(BaseModel):
    """本机运行时模型连接配置，由前端设置面板读写。"""

    base_url: str = Field(default="", alias="baseUrl")
    api_key: str = Field(default="", alias="apiKey")
    model_id: str = Field(default="", alias="modelId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("base_url", "api_key", "model_id", mode="before")
    @classmethod
    def empty_string_for_missing_values(cls, value) -> str:
        if value is None:
            return ""
        return str(value).strip()


# ── Message ─────────────────────────────────────────────────────────────────

class MessageOut(BaseModel):
    """API 响应中的单条消息。"""

    id: str
    role: str
    content: str
    model_id: str = Field(alias="modelId")
    position: int
    created_at: datetime = Field(alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ── Conversation ────────────────────────────────────────────────────────────

class ConversationCreate(BaseModel):
    """POST /api/conversations 请求体。"""

    title: str = ""
    model_id: str = Field(default="", alias="modelId")
    system_prompt: str = Field(default="", alias="systemPrompt")
    summary: str = ""

    model_config = ConfigDict(populate_by_name=True)


class ConversationUpdate(BaseModel):
    """PATCH /api/conversations/{id} 请求体，所有字段可选。"""

    title: Optional[str] = None
    summary: Optional[str] = None
    model_id: Optional[str] = Field(default=None, alias="modelId")
    system_prompt: Optional[str] = Field(default=None, alias="systemPrompt")

    model_config = ConfigDict(populate_by_name=True)


class ConversationOut(BaseModel):
    """会话详情 / 列表项响应。"""

    id: str
    title: str
    summary: str
    model_id: str = Field(alias="modelId")
    system_prompt: str = Field(alias="systemPrompt")
    status: str = "idle"
    messages: list[MessageOut] = Field(default_factory=list)
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class StreamMessageCreate(BaseModel):
    """POST /api/conversations/{id}/messages/stream 请求体。"""

    content: str
    model_id: Optional[str] = Field(default=None, alias="modelId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content 不能为空")
        return value
