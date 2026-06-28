"""Conversation CRUD + 导出 API。"""

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

import app.services.model_proxy as model_proxy
import app.services.sse as sse
from app.repositories import (
    append_stream_exchange,
    create_conversation,
    delete_conversation,
    export_conversation_markdown,
    get_conversation,
    list_conversations,
    update_conversation,
)
from app.schemas import ConversationCreate, ConversationOut, ConversationUpdate, StreamMessageCreate

router = APIRouter()


def get_db(request: Request):
    """FastAPI 依赖：从 session_factory 创建 Session，请求结束后关闭。"""
    session_factory = request.app.state.session_factory
    if session_factory is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_not_configured",
                "message": "DATABASE_URL 未配置，无法访问会话数据",
            },
        )

    with session_factory() as session:
        yield session


@router.get("/api/conversations", response_model=list[ConversationOut])
def conversations_list(db: Session = Depends(get_db)):
    return list_conversations(db)


@router.post("/api/conversations", status_code=201, response_model=ConversationOut)
def conversations_create(body: ConversationCreate, db: Session = Depends(get_db)):
    conversation = create_conversation(
        db,
        title=body.title,
        model_id=body.model_id,
        system_prompt=body.system_prompt,
        summary=body.summary,
    )
    return conversation


@router.get("/api/conversations/{conversation_id}", response_model=ConversationOut)
def conversations_detail(conversation_id: str, db: Session = Depends(get_db)):
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


@router.patch("/api/conversations/{conversation_id}", response_model=ConversationOut)
def conversations_update(
    conversation_id: str,
    body: ConversationUpdate,
    db: Session = Depends(get_db),
):
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return update_conversation(
        db,
        conversation,
        title=body.title,
        summary=body.summary,
        model_id=body.model_id,
        system_prompt=body.system_prompt,
    )


@router.delete("/api/conversations/{conversation_id}", status_code=204)
def conversations_delete(conversation_id: str, db: Session = Depends(get_db)):
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    delete_conversation(db, conversation)
    return Response(status_code=204)


@router.get("/api/conversations/{conversation_id}/export")
def conversations_export(conversation_id: str, db: Session = Depends(get_db)):
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    markdown = export_conversation_markdown(conversation)
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
    )


def _extract_text_chunk(chunk: str) -> str:
    try:
        payload = json.loads(chunk)
    except json.JSONDecodeError:
        return chunk

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        delta = choices[0].get("delta") if isinstance(choices[0], dict) else None
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str):
                return content

    if isinstance(payload.get("content"), str):
        return payload["content"]
    if isinstance(payload.get("text"), str):
        return payload["text"]
    return chunk


@router.post("/api/conversations/{conversation_id}/messages/stream")
async def conversations_stream(
    conversation_id: str,
    body: StreamMessageCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    conversation = get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    content = body.content
    requested_model_id = body.model_id or conversation.model_id or "deepseek-chat"
    runtime_config = getattr(request.app.state, "runtime_model_config", None)
    model_id = model_proxy.effective_model_id(requested_model_id, runtime_config)
    prompt_messages = [
        {"role": message.role, "content": message.content}
        for message in conversation.messages
    ]
    prompt_messages.append({"role": "user", "content": content})

    async def event_stream():
        chunks: list[str] = []

        try:
            async for chunk in model_proxy.stream_response(
                settings=request.app.state.settings,
                model_id=model_id,
                messages=prompt_messages,
                runtime_config=runtime_config,
            ):
                text = _extract_text_chunk(str(chunk))
                if text:
                    chunks.append(text)
                    yield sse.format_event("message", text)
        except Exception:
            db.rollback()
            error_content = "模型流式生成失败，请稍后重试。"
            chunks = [error_content]
            yield sse.format_event("message", error_content)

        assistant_content = "".join(chunks).strip()
        if not assistant_content:
            assistant_content = f"已收到：{content}"
            yield sse.format_event("message", assistant_content)

        append_stream_exchange(
            db,
            conversation,
            user_content=content,
            assistant_content=assistant_content,
            model_id=model_id,
        )
        yield sse.format_event("done", "[DONE]")

    return StreamingResponse(event_stream(), media_type="text/event-stream")
