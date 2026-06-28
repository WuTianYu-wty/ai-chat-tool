from datetime import timezone

from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import create_all_tables
from app.models import Base, Conversation, Message


def test_schema_contains_conversations_and_messages_tables():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    create_all_tables(engine)

    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == {"conversations", "messages"}

    conversation_columns = {column["name"] for column in inspector.get_columns("conversations")}
    assert {
        "id",
        "title",
        "summary",
        "model_id",
        "system_prompt",
        "created_at",
        "updated_at",
    }.issubset(conversation_columns)

    message_columns = {column["name"] for column in inspector.get_columns("messages")}
    assert {
        "id",
        "conversation_id",
        "role",
        "content",
        "model_id",
        "created_at",
        "position",
    }.issubset(message_columns)

    conversation_nullable = {
        column["name"]: column["nullable"] for column in inspector.get_columns("conversations")
    }
    message_nullable = {column["name"]: column["nullable"] for column in inspector.get_columns("messages")}

    assert conversation_nullable["title"] is False
    assert conversation_nullable["model_id"] is False
    assert conversation_nullable["created_at"] is False
    assert message_nullable["conversation_id"] is False
    assert message_nullable["role"] is False
    assert message_nullable["position"] is False


def test_schema_indexes_message_lookup_by_conversation_and_position():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    create_all_tables(engine)

    indexes = inspect(engine).get_indexes("messages")
    indexed_columns = {tuple(index["column_names"]) for index in indexes}

    assert ("conversation_id", "position") in indexed_columns


def test_schema_declares_foreign_key_and_named_unique_position_constraint():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    create_all_tables(engine)

    inspector = inspect(engine)
    foreign_keys = inspector.get_foreign_keys("messages")
    unique_constraints = inspector.get_unique_constraints("messages")

    assert foreign_keys[0]["referred_table"] == "conversations"
    assert foreign_keys[0]["constrained_columns"] == ["conversation_id"]
    assert foreign_keys[0]["options"].get("ondelete") == "CASCADE"
    assert {
        "name": "uq_messages_conversation_id_position",
        "column_names": ["conversation_id", "position"],
    } in unique_constraints


def test_conversation_message_relationship_orders_messages_by_position():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        conversation = Conversation(
            id="conv-1",
            title="测试会话",
            summary="摘要",
            model_id="deepseek-chat",
            system_prompt="系统提示词",
        )
        conversation.messages = [
            Message(
                id="msg-2",
                role="assistant",
                content="第二条",
                model_id="deepseek-chat",
                position=2,
            ),
            Message(
                id="msg-1",
                role="user",
                content="第一条",
                model_id="deepseek-chat",
                position=1,
            ),
        ]
        session.add(conversation)
        session.commit()

        saved = session.get(Conversation, "conv-1")

        assert saved is not None
        assert [message.id for message in saved.messages] == ["msg-1", "msg-2"]
        assert saved.messages[0].conversation_id == "conv-1"


def test_duplicate_message_position_in_same_conversation_is_rejected():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        conversation = Conversation(id="conv-1", title="测试会话", model_id="deepseek-chat")
        conversation.messages = [
            Message(id="msg-1", role="user", content="第一条", model_id="deepseek-chat", position=1),
            Message(id="msg-2", role="assistant", content="第二条", model_id="deepseek-chat", position=1),
        ]
        session.add(conversation)

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        else:
            raise AssertionError("Expected duplicate message position to violate the unique constraint.")


def test_deleting_conversation_deletes_orphan_messages():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        conversation = Conversation(id="conv-1", title="测试会话", model_id="deepseek-chat")
        conversation.messages = [
            Message(id="msg-1", role="user", content="第一条", model_id="deepseek-chat", position=1),
        ]
        session.add(conversation)
        session.commit()

        session.delete(conversation)
        session.commit()

        assert session.query(Message).count() == 0


def test_datetime_fields_round_trip_as_utc_and_updated_at_changes():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        conversation = Conversation(id="conv-1", title="测试会话", model_id="deepseek-chat")
        conversation.messages = [
            Message(id="msg-1", role="user", content="第一条", model_id="deepseek-chat", position=1),
        ]
        session.add(conversation)
        session.commit()
        session.expire_all()

        saved = session.get(Conversation, "conv-1")
        assert saved is not None
        first_updated_at = saved.updated_at

        assert saved.created_at.tzinfo == timezone.utc
        assert saved.updated_at.tzinfo == timezone.utc
        assert saved.messages[0].created_at.tzinfo == timezone.utc

        saved.title = "更新后的会话"
        session.commit()
        session.expire_all()

        updated = session.get(Conversation, "conv-1")
        assert updated is not None
        assert updated.updated_at.tzinfo == timezone.utc
        assert updated.updated_at > first_updated_at
