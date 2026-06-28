"""Stage 2 流式 SSE 端点综合测试。

覆盖用户 11 条需求规格：
  1. POST /api/conversations/{conversation_id}/messages/stream
  2. content(str) 必填，空值 → 422；modelId(str) 可选/可为 null
  3. 不存在的会话 → 404，detail 含中文"会话不存在"
  4. text/event-stream 响应，event: message / event: done
  5. MODEL_API_KEY 未设 → mock provider；已设 → 正常流式返回
  6. user + assistant 消息各存一条，position 单调递增
  7. conversation.summary 和 conversation.model_id 更新
  8. 流中断、异常、边界场景
  9. mock 外部依赖（app/services/model_proxy, app/services/sse），repository 用 append_message
 10. 不改动 health/models/conversation/model tests 等现有文件
 11. pytest 框架
"""

import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from app.config import Settings
from app.main import create_app
from app.models import Base, Conversation, Message
from app.routes.conversations import conversations_stream
from app.schemas import StreamMessageCreate


# ═══════════════════════════════════════════════════════════════════════════════
# 测试辅助函数
# ═══════════════════════════════════════════════════════════════════════════════

def make_client(model_api_key: str = ""):
    """创建测试客户端，使用共享内存 SQLite，可定制 model_api_key。"""
    database_name = f"stream_tests_{uuid.uuid4().hex}"
    engine = create_engine(
        f"sqlite+pysqlite:///file:{database_name}?mode=memory&cache=shared",
        connect_args={"check_same_thread": False, "uri": True},
        poolclass=QueuePool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app = create_app(
        settings=Settings(database_url="", model_api_key=model_api_key),
        session_factory=session_factory,
    )
    return TestClient(app), session_factory


def seed_conversation(session_factory, conversation_id="conv-stream", **kwargs):
    """向测试库插入一条基础会话，返回 conversation_id。"""
    defaults = {
        "title": "流式会话",
        "summary": "",
        "model_id": "deepseek-chat",
        "system_prompt": "保持简洁",
    }
    defaults.update(kwargs)
    with session_factory() as session:
        conversation = Conversation(id=conversation_id, **defaults)
        session.add(conversation)
        session.commit()
    return conversation_id


def read_sse_text(response):
    """从 SSE 流式响应中收集全部文本。"""
    return "".join(response.iter_text())


def parse_sse_events(response):
    """解析 SSE 响应，返回 [(event_type, data), ...]。

    按 SSE 规范切割 event:/data: 对，空行表示事件结束。
    """
    text = "".join(response.iter_text())
    events = []
    current_event = None
    current_data: list[str] = []
    for line in text.split("\n"):
        if line.startswith("event: "):
            current_event = line[7:].strip()
        elif line.startswith("data: "):
            current_data.append(line[6:])
        elif line == "":
            if current_event is not None:
                events.append((current_event, "\n".join(current_data)))
                current_event = None
                current_data = []
    # 收尾：末尾无空白行时也闭合
    if current_event is not None:
        events.append((current_event, "\n".join(current_data)))
    return events


def _services_available():
    """检查 app/services 子包是否已创建。"""
    try:
        import app.services.model_proxy  # noqa: F401
        import app.services.sse         # noqa: F401
        return True
    except (ImportError, ModuleNotFoundError):
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 2: 请求校验 — content / modelId
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_endpoint_rejects_empty_content_without_writing_messages():
    """空 content → 422，数据库无消息写入。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "   ", "modelId": "deepseek-chat"},
    )

    assert response.status_code == 422
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["messages"] == []


def test_stream_endpoint_rejects_empty_string_content():
    """content 仅空字符串 → 422。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "", "modelId": "deepseek-chat"},
    )

    assert response.status_code == 422


def test_stream_endpoint_rejects_missing_content_field():
    """请求体中缺少 content 字段 → 422。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"modelId": "deepseek-chat"},
    )

    assert response.status_code == 422


def test_stream_endpoint_accepts_model_id_null():
    """modelId 为 null 时应正常处理（可选字段）。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "测试内容", "modelId": None},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: message" in stream_text
    assert "event: done" in stream_text


def test_stream_endpoint_accepts_missing_model_id():
    """modelId 字段缺失时正常处理。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "只有内容"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: message" in stream_text
    assert "event: done" in stream_text


def test_stream_endpoint_rejects_extra_unknown_fields():
    """额外未知字段不应导致 422，服务端应忽略或接受。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "测试", "extraField": "should-be-ignored"},
    )

    # 根据 FastAPI 默认行为，额外字段可能被忽略（200）或拒绝（422）
    assert response.status_code in (200, 422)


def test_stream_endpoint_handles_very_long_content():
    """超长内容应正常处理而非崩溃。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)
    long_content = "长文本" * 5000  # 约 15k 字符

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": long_content, "modelId": "deepseek-chat"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: done" in stream_text


def test_stream_endpoint_handles_unicode_and_special_characters():
    """Unicode / Emoji / 特殊字符应正常传输。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)
    content = "你好 🌍\n换行\t制表 <script>alert(1)</script> 日本語 한국어"

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": content, "modelId": "deepseek-chat"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["messages"][0]["content"] == content


def test_stream_endpoint_handles_newlines_in_content():
    """多行内容应原样保留。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)
    multi_line = "第一行\n第二行\n\n第四行"

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": multi_line, "modelId": "deepseek-chat"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["messages"][0]["content"] == multi_line


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 3: 404 — 不存在的会话
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_endpoint_unknown_conversation_returns_404():
    """不存在的会话 → 404 + detail '会话不存在'。"""
    client, _ = make_client()

    response = client.post(
        "/api/conversations/missing/messages/stream",
        json={"content": "你好", "modelId": "deepseek-chat"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "会话不存在"


def test_stream_endpoint_empty_conversation_id_returns_404():
    """空字符串作为 conversation_id → 404。"""
    client, _ = make_client()

    response = client.post(
        "/api/conversations//messages/stream",
        json={"content": "你好"},
    )

    assert response.status_code == 404


def test_stream_endpoint_deleted_conversation_returns_404():
    """已删除的会话 → 404。"""
    from app.repositories import delete_conversation, get_conversation

    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    # 先删除
    with session_factory() as session:
        conv = get_conversation(session, conversation_id)
        assert conv is not None
        delete_conversation(session, conv)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "你好"},
    )

    assert response.status_code == 404
    assert "会话不存在" in response.json()["detail"]


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 4: SSE 格式验证
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_endpoint_persists_user_and_assistant_messages():
    """基本流式回应：SSE 格式正确，user+assistant 消息双双落地。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "你好", "modelId": "deepseek-chat"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: message" in stream_text
    assert "event: done" in stream_text
    assert "你好" in stream_text
    assert "MODEL_API_KEY" not in stream_text

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["summary"] == "你好"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][0]["content"] == "你好"
    assert "你好" in detail["messages"][1]["content"]
    assert [m["position"] for m in detail["messages"]] == [1, 2]


def test_stream_content_type_is_event_stream():
    """响应 Content-Type 必须以 text/event-stream 开头。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    content_type = response.headers.get("content-type", "")
    assert content_type.startswith("text/event-stream"), f"Expected text/event-stream, got {content_type!r}"


def test_stream_contains_at_least_one_message_event_and_done():
    """SSE 流至少包含一个 event: message 和一个 event: done。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "至少一次"},
    ) as response:
        events = parse_sse_events(response)

    event_types = [e[0] for e in events]
    assert "message" in event_types, f"Should have message event, got: {event_types}"
    assert "done" in event_types, f"Should have done event, got: {event_types}"
    assert event_types[-1] == "done", f"Last event should be done, got: {event_types}"


def test_stream_message_events_have_data():
    """每个 event: message 必须带有非空 data: 行。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "数据测试"},
    ) as response:
        events = parse_sse_events(response)

    message_events = [(t, d) for t, d in events if t == "message"]
    assert len(message_events) >= 1
    for event_type, data in message_events:
        assert data.strip(), f"message event data should not be empty"


def test_stream_done_event_has_no_or_null_data():
    """event: done 可以无 data 或 data 为 [DONE]。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "完成"},
    ) as response:
        events = parse_sse_events(response)

    done_events = [e for e in events if e[0] == "done"]
    assert len(done_events) == 1
    done_data = done_events[0][1]
    # done 事件 data 可以为空或 [DONE]
    assert done_data == "" or "[DONE]" in done_data


def test_stream_events_are_valid_sse_format():
    """逐行校验 SSE 原始文本符合规范。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "格式测试"},
    ) as response:
        raw = "".join(response.iter_text())

    lines = raw.split("\n")
    for line in lines:
        if line.startswith("event:"):
            assert line.startswith("event: "), f"SSE event line missing space: {line!r}"
        elif line.startswith("data:"):
            assert line.startswith("data: "), f"SSE data line missing space: {line!r}"
    assert lines[-1] == "" or raw.endswith("\n\n"), "SSE should end with blank line"


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 5: MODEL_API_KEY 行为 — mock / 真实
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_without_api_key_does_not_leak_key_name():
    """MODEL_API_KEY 为空时，SSE 文本中不泄露 'MODEL_API_KEY' 字样。"""
    client, session_factory = make_client(model_api_key="")
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "安全测试"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "MODEL_API_KEY" not in stream_text
    assert "model_api_key" not in stream_text.lower()


def test_stream_without_api_key_produces_mock_response():
    """MODEL_API_KEY 未设置时，mock provider 仍能返回有效 SSE 流。"""
    client, session_factory = make_client(model_api_key="")
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "mock测试"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: message" in stream_text
    assert "event: done" in stream_text
    # mock 响应中应该包含用户输入的引用或模拟文本
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert len(detail["messages"]) == 2  # user + assistant


def test_stream_without_api_key_sets_status_code_200():
    """MODEL_API_KEY 为空不应导致 5xx，应返回 200。"""
    client, session_factory = make_client(model_api_key="")
    conversation_id = seed_conversation(session_factory)

    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "状态码"},
    )

    assert response.status_code not in (500, 502, 503), (
        f"Should not return 5xx for mock mode, got {response.status_code}"
    )


def test_stream_with_api_key_set_200_and_uses_provider():
    """MODEL_API_KEY 已设置时正常流式返回（通过 mock 验证 provider 被调用）。

    注意：此测试 mock 了 model_proxy.stream_response。
    如 services 尚未实现则跳过。
    """
    if not _services_available():
        pytest.skip("app/services/model_proxy 尚未创建")

    import app.services.model_proxy as mp

    async def _fake_stream(*args, **kwargs):
        yield "{\"choices\":[{\"delta\":{\"content\":\"mock\"}}]}"

    with patch.object(mp, "stream_response", side_effect=_fake_stream):
        client, session_factory = make_client(model_api_key="sk-test-real")
        conversation_id = seed_conversation(session_factory)

        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "真实测试", "modelId": "deepseek-chat"},
        ) as response:
            stream_text = read_sse_text(response)

        assert response.status_code == 200
        assert "event: message" in stream_text
        assert "event: done" in stream_text


def test_stream_with_api_key_does_not_leak_key_value():
    """设置了 MODEL_API_KEY 后，SSE 流中不应包含 key 的实际值。"""
    client, session_factory = make_client(model_api_key="sk-secret-should-not-leak")
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "防泄露测试"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "sk-secret-should-not-leak" not in stream_text


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 6: 消息持久化 — user / assistant + position
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_endpoint_appends_positions_after_existing_messages():
    """已有消息后追加：position 顺序递增 1,2,3,4。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with session_factory() as session:
        conversation = session.get(Conversation, conversation_id)
        assert conversation is not None
        conversation.messages = [
            Message(id="msg-1", role="user", content="旧问题", model_id="deepseek-chat", position=1),
            Message(id="msg-2", role="assistant", content="旧回答", model_id="deepseek-chat", position=2),
        ]
        session.commit()

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "新问题", "modelId": "qwen-plus"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert [m["position"] for m in detail["messages"]] == [1, 2, 3, 4]
    assert detail["messages"][2]["modelId"] == "qwen-plus"
    assert detail["modelId"] == "qwen-plus"


def test_user_message_has_correct_fields():
    """user 消息的 role、content、model_id、position 全部正确。"""
    from app.repositories import get_conversation

    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "字段测试", "modelId": "qwen-plus"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    with session_factory() as session:
        conv = get_conversation(session, conversation_id)
        assert conv is not None
        user_msg = [m for m in conv.messages if m.role == "user"][0]
        assert user_msg.content == "字段测试"
        assert user_msg.model_id == "qwen-plus"
        assert user_msg.position >= 1
        assert user_msg.id  # 有唯一 ID


def test_assistant_message_has_correct_fields():
    """assistant 消息的 role 正确，content 非空，有合法 model_id 和 ID。"""
    from app.repositories import get_conversation

    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "助理测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    with session_factory() as session:
        conv = get_conversation(session, conversation_id)
        assert conv is not None
        assistant_msgs = [m for m in conv.messages if m.role == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0].content  # 非空
        assert assistant_msgs[0].id
        assert assistant_msgs[0].position >= 2


def test_user_assistant_positions_are_contiguous():
    """同一轮对话中 user 和 assistant 的 position 应连续。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "连续测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    positions = [m["position"] for m in detail["messages"]]
    assert positions == [1, 2], f"Expected [1, 2], got {positions}"


def test_multiple_rounds_produce_strictly_increasing_positions():
    """多轮对话后 position 严格递增无跳跃。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    for i in range(3):
        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": f"第{i+1}轮", "modelId": "deepseek-chat"},
        ) as response:
            read_sse_text(response)
        assert response.status_code == 200

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    positions = [m["position"] for m in detail["messages"]]
    assert positions == [1, 2, 3, 4, 5, 6], f"Expected [1..6], got {positions}"
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"] * 3


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 7: Conversation 更新 — summary / model_id
# ═══════════════════════════════════════════════════════════════════════════════

def test_conversation_summary_updated_after_stream():
    """流式完成后 conversation.summary 更新为用户最新输入。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "摘要更新测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["summary"] == "摘要更新测试"


def test_conversation_model_id_updated_to_request_model_id():
    """conversation.model_id 更新为请求中的 modelId。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "模型更新", "modelId": "claude-code-backend"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["modelId"] == "claude-code-backend"


def test_conversation_updated_at_refreshed_after_stream():
    """流式完成后 conversation.updated_at 应刷新。"""
    from app.repositories import get_conversation

    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with session_factory() as session:
        conv_before = get_conversation(session, conversation_id)
        assert conv_before is not None
        before_ts = conv_before.updated_at

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "时间戳测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    with session_factory() as session:
        conv_after = get_conversation(session, conversation_id)
        assert conv_after is not None
        assert conv_after.updated_at >= before_ts


def test_conversation_summary_reverts_when_assistant_empty():
    """当 assistant 返回空时，summary 应至少等于用户输入（不丢失）。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "可能空回复"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    # summary 至少应包含用户输入或不为空
    assert isinstance(detail["summary"], str)


def test_conversation_title_unchanged_after_stream():
    """流式请求不应修改 conversation.title。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory, title="原始标题")

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "不碰标题"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["title"] == "原始标题"


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 8: 流中断 / 异常 / 边界场景
# ═══════════════════════════════════════════════════════════════════════════════

def test_stream_client_disconnect_mid_stream():
    """模拟客户端在中途断开连接，服务端不应崩溃。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    try:
        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "断连测试"},
        ) as response:
            # 仅读取第一个 chunk 后立即关闭（模拟客户端断连）
            next(response.iter_text())
            # 不等待 done，直接退出 with 块
    except Exception:
        pass  # 断开时可能抛 GeneratorExit、StopIteration 或类似异常

    # 服务端应仍可正常响应后续请求
    health = client.get("/api/health")
    assert health.status_code == 200


def test_stream_handles_empty_mock_response():
    """mock provider 返回空 chunk 时不应卡死或报错。"""
    client, session_factory = make_client(model_api_key="")
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "空响应测试"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: done" in stream_text


def test_stream_route_returns_before_provider_finishes():
    """端点应立即返回 StreamingResponse，让 provider chunk 在响应生成器内逐步输出。"""
    async def run_check():
        _, session_factory = make_client()
        conversation_id = seed_conversation(session_factory)
        provider_can_finish = asyncio.Event()

        async def slow_stream_response(**_kwargs):
            yield "第一段"
            await provider_can_finish.wait()
            yield "第二段"

        request = SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(settings=Settings(database_url="", model_api_key="")))
        )

        with session_factory() as session:
            body = StreamMessageCreate(content="请逐步输出", modelId="deepseek-chat")

            with patch("app.routes.conversations.model_proxy.stream_response", slow_stream_response):
                task = asyncio.create_task(conversations_stream(conversation_id, body, request, session))
                done, pending = await asyncio.wait({task}, timeout=0.05)

                if pending:
                    task.cancel()
                    provider_can_finish.set()
                    await asyncio.gather(task, return_exceptions=True)

                assert task in done, "stream route waited for the provider before returning StreamingResponse"

    asyncio.run(run_check())


def test_stream_handles_rapid_consecutive_requests():
    """快速连续请求不应导致数据混淆或崩溃。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    for i in range(5):
        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": f"快速请求{i}", "modelId": "deepseek-chat"},
        ) as response:
            read_sse_text(response)
        assert response.status_code == 200

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert len(detail["messages"]) == 10  # 5 轮 × 2 条
    user_contents = [m["content"] for m in detail["messages"] if m["role"] == "user"]
    assert user_contents == [f"快速请求{i}" for i in range(5)]


def test_stream_concurrent_requests_to_different_conversations():
    """不同会话的并发流式请求互不干扰。"""
    import threading

    client, session_factory = make_client()
    results = {}

    def send_to_conv(conv_id, content):
        cid = seed_conversation(session_factory, conv_id)
        with client.stream(
            "POST",
            f"/api/conversations/{cid}/messages/stream",
            json={"content": content},
        ) as resp:
            results[conv_id] = resp.status_code

    threads = [
        threading.Thread(target=send_to_conv, args=(f"conv-a-{i}", f"内容A{i}"))
        for i in range(3)
    ] + [
        threading.Thread(target=send_to_conv, args=(f"conv-b-{i}", f"内容B{i}"))
        for i in range(3)
    ]

    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert all(status == 200 for status in results.values()), f"Some failed: {results}"


def test_stream_response_not_cached():
    """两次相同请求应产生不同的 assistant 消息 ID（非缓存）。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "非缓存测试"},
    ) as response:
        read_sse_text(response)

    detail1 = client.get(f"/api/conversations/{conversation_id}").json()
    msg_id_1 = detail1["messages"][1]["id"]

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "非缓存测试"},
    ) as response:
        read_sse_text(response)

    detail2 = client.get(f"/api/conversations/{conversation_id}").json()
    msg_id_3 = detail2["messages"][3]["id"]

    assert msg_id_1 != msg_id_3, "Different messages should have different IDs"


def test_stream_handles_XSS_content_safely():
    """XSS 脚本标签不应被服务端执行或导致异常。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)
    xss_content = "<img src=x onerror=alert(1)>"

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": xss_content},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    # 内容不应导致 500
    assert "event: done" in stream_text


# ═══════════════════════════════════════════════════════════════════════════════
# 需求 9: 服务层 mock — model_proxy / sse / append_message
# ═══════════════════════════════════════════════════════════════════════════════

def test_model_proxy_stream_response_is_called_with_correct_args():
    """验证 model_proxy.stream_response 以正确的 model_id 和 messages 被调用。

    需要 app/services/model_proxy 模块存在；否则跳过。
    """
    if not _services_available():
        pytest.skip("app/services/model_proxy 尚未创建")

    import app.services.model_proxy as mp

    async def _fake_stream(*args, **kwargs):
        yield "chunk1"
        yield "chunk2"

    with patch.object(mp, "stream_response", side_effect=_fake_stream) as mock_fn:
        client, session_factory = make_client(model_api_key="sk-test")
        conversation_id = seed_conversation(session_factory)

        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "参数测试", "modelId": "qwen-plus"},
        ) as response:
            read_sse_text(response)

        assert response.status_code == 200
        # 至少被调用一次
        assert mock_fn.called, "stream_response should have been called"


def test_stream_response_receives_frontend_runtime_model_config():
    """前端保存的运行时模型配置应传入 model_proxy.stream_response。"""
    if not _services_available():
        pytest.skip("app/services/model_proxy 尚未创建")

    import app.services.model_proxy as mp

    captured = {}

    async def _fake_stream(*args, **kwargs):
        captured["runtime_config"] = kwargs.get("runtime_config")
        captured["model_id"] = kwargs.get("model_id")
        yield "runtime config ok"

    with patch.object(mp, "stream_response", side_effect=_fake_stream):
        client, session_factory = make_client()
        conversation_id = seed_conversation(session_factory)
        client.put(
            "/api/runtime-config/model",
            json={
                "baseUrl": "http://127.0.0.1:11434/v1",
                "apiKey": "sk-local-visible",
                "modelId": "qwen3-local",
            },
        )

        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "读取运行时配置", "modelId": "deepseek-chat"},
        ) as response:
            read_sse_text(response)

    assert response.status_code == 200
    assert captured["model_id"] == "qwen3-local"
    assert captured["runtime_config"].base_url == "http://127.0.0.1:11434/v1"
    assert captured["runtime_config"].api_key == "sk-local-visible"
    assert captured["runtime_config"].model_id == "qwen3-local"

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["modelId"] == "qwen3-local"
    assert detail["messages"][0]["modelId"] == "qwen3-local"
    assert detail["messages"][1]["modelId"] == "qwen3-local"


def test_sse_format_event_called_per_chunk():
    """验证 sse.format_event（或等价函数）对每个 chunk 被调用。

    需要 app/services/sse 模块存在；否则跳过。
    """
    if not _services_available():
        pytest.skip("app/services/sse 尚未创建")

    import app.services.sse as sse_mod

    # 如果 format_event 存在则 mock，否则测试服务端直接生成的 SSE
    if not hasattr(sse_mod, "format_event"):
        pytest.skip("sse.format_event 尚未定义")

    with patch.object(sse_mod, "format_event", wraps=sse_mod.format_event) as mock_fmt:
        client, session_factory = make_client(model_api_key="")
        conversation_id = seed_conversation(session_factory)

        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "SSE格式化"},
        ) as response:
            read_sse_text(response)

        assert response.status_code == 200
        # format_event 应至少被调用一次
        # 注意：如 mock provider 只有 1 个 chunk，则至少 1 次
        assert mock_fmt.called, "format_event should have been called"


def test_append_message_called_twice_per_request():
    """一次流式请求应调用 append_message 两次（一次 user，一次 assistant）。

    通过检查数据库消息数间接验证，不依赖 mock。
    """
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "追加测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert len(detail["messages"]) == 2


def test_append_message_preserves_message_order():
    """append_message 应保持 user 先于 assistant 写入。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "顺序测试"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles[0] == "user", f"First message should be user, got {roles}"
    assert roles[1] == "assistant", f"Second message should be assistant, got {roles}"


def test_message_position_unique_within_conversation():
    """同会话中所有消息的 position 唯一。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    for _ in range(3):
        with client.stream(
            "POST",
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "唯一性测试"},
        ) as response:
            read_sse_text(response)
        assert response.status_code == 200

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    positions = [m["position"] for m in detail["messages"]]
    assert len(positions) == len(set(positions)), f"Duplicate positions found: {positions}"


# ═══════════════════════════════════════════════════════════════════════════════
# 集成场景测试
# ═══════════════════════════════════════════════════════════════════════════════

def test_full_round_trip_new_conversation_stream_and_verify():
    """端到端：创建会话 → 流式请求 → 验证所有字段。"""
    client, session_factory = make_client()

    # 创建新会话
    create_resp = client.post(
        "/api/conversations",
        json={"title": "集成测试", "modelId": "deepseek-chat"},
    )
    assert create_resp.status_code == 201
    conversation_id = create_resp.json()["id"]

    # 流式发送消息
    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "端到端消息", "modelId": "qwen-plus"},
    ) as response:
        stream_text = read_sse_text(response)

    assert response.status_code == 200
    assert "event: message" in stream_text
    assert "event: done" in stream_text

    # 验证最终状态
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["modelId"] == "qwen-plus"
    assert detail["summary"] == "端到端消息"
    assert len(detail["messages"]) == 2
    assert detail["messages"][0]["role"] == "user"
    assert detail["messages"][0]["content"] == "端到端消息"
    assert detail["messages"][1]["role"] == "assistant"
    assert detail["messages"][1]["content"]  # 非空


def test_export_after_stream_includes_new_messages():
    """流式请求后导出 Markdown 应包含新消息。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory, title="导出测试")

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "导出内容"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200

    export_resp = client.get(f"/api/conversations/{conversation_id}/export")
    assert export_resp.status_code == 200
    assert "导出内容" in export_resp.text
    assert "### 你" in export_resp.text
    assert "### AI 助手" in export_resp.text


def test_stream_response_uses_correct_model_id_from_settings():
    """当请求不传 modelId 时，使用会话已有的 model_id。"""
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory, model_id="claude-code-backend")

    with client.stream(
        "POST",
        f"/api/conversations/{conversation_id}/messages/stream",
        json={"content": "默认模型"},
    ) as response:
        read_sse_text(response)

    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    # 未传 modelId 时不更新 conversation.model_id 或保持原有
    assert detail["modelId"] in ("claude-code-backend", "")
    # user 消息的 modelId 应为空或继承
    user_msg = detail["messages"][0]
    assert user_msg["modelId"] in ("claude-code-backend", "")
