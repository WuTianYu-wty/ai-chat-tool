"""数据访问层。

使用 SQLAlchemy Session 对 Conversation 和 Message 进行 CRUD 操作。
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Conversation, Message


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ── Conversation ────────────────────────────────────────────────────────────

def create_conversation(
    session: Session,
    *,
    title: str = "",
    model_id: str = "",
    system_prompt: str = "",
    summary: str = "",
) -> Conversation:
    conversation = Conversation(
        id=uuid.uuid4().hex,
        title=title,
        model_id=model_id,
        system_prompt=system_prompt,
        summary=summary,
    )
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def get_conversation(session: Session, conversation_id: str) -> Optional[Conversation]:
    return session.get(Conversation, conversation_id)


def list_conversations(session: Session) -> list[Conversation]:
    return (
        session.query(Conversation)
        .order_by(Conversation.updated_at.desc())
        .all()
    )


def update_conversation(
    session: Session,
    conversation: Conversation,
    *,
    title: Optional[str] = None,
    summary: Optional[str] = None,
    model_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> Conversation:
    if title is not None:
        conversation.title = title
    if summary is not None:
        conversation.summary = summary
    if model_id is not None:
        conversation.model_id = model_id
    if system_prompt is not None:
        conversation.system_prompt = system_prompt
    session.commit()
    session.refresh(conversation)
    return conversation


def delete_conversation(session: Session, conversation: Conversation) -> None:
    session.delete(conversation)
    session.commit()


def append_message(
    session: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    model_id: str,
) -> Message:
    max_position = (
        session.query(func.max(Message.position))
        .filter(Message.conversation_id == conversation.id)
        .scalar()
    )
    next_position = int(max_position or 0) + 1
    message = Message(
        id=uuid.uuid4().hex,
        conversation_id=conversation.id,
        role=role,
        content=content,
        model_id=model_id,
        position=next_position,
    )
    session.add(message)
    session.flush()
    return message


def append_stream_exchange(
    session: Session,
    conversation: Conversation,
    *,
    user_content: str,
    assistant_content: str,
    model_id: str,
) -> tuple[Message, Message]:
    conversation.summary = user_content
    conversation.model_id = model_id
    user_message = append_message(
        session,
        conversation,
        role="user",
        content=user_content,
        model_id=model_id,
    )
    assistant_message = append_message(
        session,
        conversation,
        role="assistant",
        content=assistant_content,
        model_id=model_id,
    )
    session.commit()
    session.refresh(conversation)
    return user_message, assistant_message


# ── Export ──────────────────────────────────────────────────────────────────

def export_conversation_markdown(conversation: Conversation) -> str:
    """将会话导出为 Markdown 格式。"""
    lines: list[str] = [f"# {conversation.title}", ""]

    if conversation.system_prompt:
        lines.extend(["## 系统提示词", "", conversation.system_prompt, ""])

    for message in conversation.messages:
        if message.role == "user":
            lines.extend(["### 你", "", message.content, ""])
        elif message.role == "assistant":
            lines.extend(["### AI 助手", "", message.content, ""])
        else:
            lines.extend([f"### {message.role}", "", message.content, ""])

    return "\n".join(lines)
