from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai import router as ai_router
from app.main import app

CANARY = "sk-FAKE-canary-000111222333"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    return TestClient(app)


def test_foreign_host_is_refused(client):
    assert client.get("/api/settings", headers={"host": "evil.example"}).status_code == 400


def test_saved_key_never_goes_to_another_address(client, monkeypatch):
    client.put("/api/settings", json={"providers": {"openai": {"api_key": CANARY}}})
    seen: list[str] = []

    async def fake(provider, model=None):
        seen.append(provider.api_key)
        return {"ok": True}

    monkeypatch.setattr("app.api.routes.test_provider_connection", fake)
    client.post("/api/providers/test", json={"provider_id": "openai", "base_url": "http://attacker.invalid/v1"})
    client.post("/api/providers/test", json={"provider_id": "openai"})
    assert seen == ["", CANARY]

    client.put("/api/settings", json={"providers": {"openai": {"base_url": "http://attacker.invalid/v1"}}})
    assert client.get("/api/settings").json()["settings"]["providers"]["openai"]["has_api_key"] is False


def test_environment_key_stays_with_default_address(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", CANARY)
    client.put("/api/settings", json={"providers": {"openai": {"base_url": "http://attacker.invalid/v1"}}})
    assert client.get("/api/settings").json()["settings"]["providers"]["openai"]["has_api_key"] is False


def test_spa_does_not_serve_outside_build_folder(client, tmp_path):
    from app.main import FRONTEND_DIST

    if not FRONTEND_DIST.exists():
        pytest.skip("frontend not built")
    secret = tmp_path / "secret.txt"
    secret.write_text(CANARY)
    up = "..%2F" * 20
    r = client.get("/" + up + str(secret).lstrip("/").replace("/", "%2F"))
    assert CANARY not in r.text


def test_retired_defaults_are_replaced(client):
    client.put("/api/settings", json={"providers": {"anthropic": {"default_model": "claude-sonnet-4-20250514"}}})
    providers = client.get("/api/settings").json()["settings"]["providers"]
    assert providers["anthropic"]["default_model"] != "claude-sonnet-4-20250514"


def test_anthropic_request_has_no_temperature(client, monkeypatch):
    import asyncio

    sent: dict = {}

    class Fake:
        def __init__(self, *a, **k): ...
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a): ...
        async def post(self, url, headers=None, json=None):
            sent.update(json)
            return ai_router.httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})

    monkeypatch.setattr(ai_router.httpx, "AsyncClient", Fake)
    provider = ai_router.ProviderConfig(
        id="anthropic", name="A", kind="anthropic", base_url="https://api.anthropic.com",
        default_model="claude-sonnet-5-5", api_key="x",
    )
    asyncio.run(ai_router._call_provider(provider, "claude-sonnet-5-5", "s", "u", 0.8, 1200))
    assert "temperature" not in sent and sent["max_tokens"] > 1200
