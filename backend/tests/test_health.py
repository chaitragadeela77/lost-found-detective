"""Tests for health endpoint and safe configuration defaults."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "lost-and-found-detective-api"
    assert "version" in payload
    assert "environment" in payload
    assert "timestamp" in payload

    # Ensure no sensitive fields are ever returned by /health
    serialized = str(payload).lower()
    assert "secret" not in serialized
    assert "api_key" not in serialized
    assert "gemini" not in serialized


def test_settings_default_model_names() -> None:
    settings = Settings()
    assert settings.gemini_model == "gemini-3.8-flash"
    assert settings.embed_model == "gemini-embedding-2"
