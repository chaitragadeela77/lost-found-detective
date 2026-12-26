"""Tests for the protected /internal/cron endpoint."""

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
import app.routes.internal as internal_module


def test_cron_rejects_missing_or_invalid_secret() -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(cron_secret="super-secret-cron-token")
    try:
        client = TestClient(app)
        assert client.post("/internal/cron").status_code == 401
        assert (
            client.post("/internal/cron", headers={"Authorization": "Bearer wrong-token"}).status_code
            == 401
        )
    finally:
        app.dependency_overrides.clear()


def test_cron_executes_jobs_and_db_ping_with_valid_secret(monkeypatch) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        cron_secret="super-secret-cron-token",
        supabase_url=None,
        supabase_secret_key=None,
    )

    async def fake_jobs(_settings):
        return 2

    async def fake_ping(_settings):
        return True

    monkeypatch.setattr(internal_module, "process_pending_jobs_once", fake_jobs)
    monkeypatch.setattr(internal_module, "run_light_db_ping", fake_ping)

    try:
        client = TestClient(app)
        resp = client.post(
            "/internal/cron",
            headers={"Authorization": "Bearer super-secret-cron-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["jobs_processed"] == 2
        assert data["db_ok"] is True
    finally:
        app.dependency_overrides.clear()
