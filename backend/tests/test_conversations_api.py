from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.main import create_app
from app.models import Base, Conversation, Message


def make_client():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app = create_app(settings=Settings(database_url=""), session_factory=session_factory)
    return TestClient(app), session_factory


def seed_conversation(session_factory, conversation_id="conv-seeded"):
    with session_factory() as session:
        conversation = Conversation(
            id=conversation_id,
            title="已保存会话",
            summary="最后一个问题",
            model_id="deepseek-chat",
            system_prompt="保持清晰",
        )
        conversation.messages = [
            Message(id="msg-2", role="assistant", content="第二条", model_id="deepseek-chat", position=2),
            Message(id="msg-1", role="user", content="第一条", model_id="deepseek-chat", position=1),
        ]
        session.add(conversation)
        session.commit()
    return conversation_id


def test_models_endpoint_returns_aliases_without_secrets():
    client, _ = make_client()

    response = client.get("/api/models")
    payload = response.json()

    assert response.status_code == 200
    assert payload[0]["id"] == "deepseek-chat"
    assert {"id", "name", "provider", "contextWindow", "latency"}.issubset(payload[0])
    assert "api" not in str(payload).lower()
    assert "key" not in str(payload).lower()


def test_conversation_crud_round_trip():
    client, _ = make_client()

    create_response = client.post(
        "/api/conversations",
        json={
            "title": "接口测试会话",
            "modelId": "deepseek-chat",
            "systemPrompt": "只回答重点",
        },
    )
    created = create_response.json()

    assert create_response.status_code == 201
    assert created["title"] == "接口测试会话"
    assert created["modelId"] == "deepseek-chat"
    assert created["systemPrompt"] == "只回答重点"
    assert created["messages"] == []
    assert created["status"] == "idle"

    list_response = client.get("/api/conversations")
    assert list_response.status_code == 200
    assert list_response.json()[0]["id"] == created["id"]

    patch_response = client.patch(
        f"/api/conversations/{created['id']}",
        json={"title": "更新标题", "summary": "更新摘要"},
    )
    patched = patch_response.json()
    assert patch_response.status_code == 200
    assert patched["title"] == "更新标题"
    assert patched["summary"] == "更新摘要"

    delete_response = client.delete(f"/api/conversations/{created['id']}")
    assert delete_response.status_code == 204
    assert client.get(f"/api/conversations/{created['id']}").status_code == 404


def test_conversation_detail_returns_messages_ordered_by_position():
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.get(f"/api/conversations/{conversation_id}")
    payload = response.json()

    assert response.status_code == 200
    assert payload["id"] == conversation_id
    assert payload["modelId"] == "deepseek-chat"
    assert payload["systemPrompt"] == "保持清晰"
    assert [message["id"] for message in payload["messages"]] == ["msg-1", "msg-2"]
    assert payload["messages"][0]["role"] == "user"
    assert payload["messages"][1]["role"] == "assistant"
    assert payload["messages"][0]["createdAt"].endswith("Z")


def test_export_conversation_as_markdown():
    client, session_factory = make_client()
    conversation_id = seed_conversation(session_factory)

    response = client.get(f"/api/conversations/{conversation_id}/export")
    text = response.text

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "# 已保存会话" in text
    assert "## 系统提示词" in text
    assert "保持清晰" in text
    assert "### 你" in text
    assert "第一条" in text
    assert "### AI 助手" in text
    assert "第二条" in text


def test_unknown_conversation_returns_404():
    client, _ = make_client()

    response = client.get("/api/conversations/missing")

    assert response.status_code == 404
    assert response.json()["detail"] == "会话不存在"


def test_create_app_builds_session_factory_from_database_url():
    app = create_app(settings=Settings(database_url="sqlite+pysqlite:///:memory:"))

    assert app.state.session_factory is not None


def test_conversation_api_returns_503_when_database_is_not_configured():
    client = TestClient(create_app(settings=Settings(database_url="")))

    response = client.get("/api/conversations")

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "database_not_configured",
            "message": "DATABASE_URL 未配置，无法访问会话数据",
        },
    }
    assert "sqlite" not in str(response.json()).lower()
    assert "mysql" not in str(response.json()).lower()
