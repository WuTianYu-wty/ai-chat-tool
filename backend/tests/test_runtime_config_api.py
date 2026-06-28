from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_runtime_model_config_can_be_read_and_updated_from_frontend_contract():
    app = create_app(settings=Settings(database_url="", model_api_key="sk-env-ignored"))
    client = TestClient(app)

    default_response = client.get("/api/runtime-config/model")
    assert default_response.status_code == 200
    assert default_response.json() == {
        "baseUrl": "",
        "apiKey": "",
        "modelId": "",
    }

    payload = {
        "baseUrl": "http://127.0.0.1:11434/v1",
        "apiKey": "sk-local-visible",
        "modelId": "qwen3-local",
    }
    save_response = client.put("/api/runtime-config/model", json=payload)

    assert save_response.status_code == 200
    assert save_response.json() == payload
    assert client.get("/api/runtime-config/model").json() == payload
