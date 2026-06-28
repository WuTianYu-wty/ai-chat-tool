from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_returns_ok_when_database_is_not_configured():
    settings = Settings(database_url="")
    client = TestClient(create_app(settings=settings))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": {
            "status": "not_configured",
            "message": "DATABASE_URL 未配置",
        },
    }


def test_health_reports_database_failure_without_leaking_credentials():
    settings = Settings(
        database_url="mysql+pymysql://root:p%40ss@127.0.0.1:3306/ai_chat_tool",
        model_api_key="sk-local-secret",
    )

    def failing_database_check():
        raise RuntimeError(
            "Access denied for mysql+pymysql://root:p%40ss@127.0.0.1:3306/ai_chat_tool "
            "with decoded password p@ss and key sk-local-secret"
        )

    client = TestClient(create_app(settings=settings, database_check=failing_database_check))

    response = client.get("/api/health")
    payload = response.json()

    assert response.status_code == 200
    assert payload["status"] == "degraded"
    assert payload["database"]["status"] == "error"
    assert payload["database"]["message"] == "数据库连接失败"
    assert "detail" not in payload["database"]
    assert "p%40ss" not in str(payload)
    assert "p@ss" not in str(payload)
    assert "sk-local-secret" not in str(payload)


def test_settings_use_localhost_mysql_defaults_without_exposing_api_key():
    settings = Settings()

    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.database_url == ""
    assert settings.model_api_key == ""
    assert "model_api_key" not in settings.public_snapshot()
    assert "database_url" not in settings.public_snapshot()


def test_settings_accept_env_example_fields_without_extra_errors():
    settings = Settings(host="127.0.0.1", port=8000, database_url="", model_api_key="")

    assert settings.port == 8000


def test_health_does_not_call_database_check_when_database_is_not_configured():
    settings = Settings(database_url="")

    def unexpected_database_check():
        raise AssertionError("database check should not run without DATABASE_URL")

    client = TestClient(create_app(settings=settings, database_check=unexpected_database_check))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"]["status"] == "not_configured"
