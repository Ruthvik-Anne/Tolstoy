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


def _capture_anthropic_request(monkeypatch, model):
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
        default_model=model, api_key="x",
    )
    asyncio.run(ai_router._call_provider(provider, model, "s", "u", 0.8, 1200))
    return sent


def test_new_claude_models_get_headroom_and_no_temperature(client, monkeypatch):
    sent = _capture_anthropic_request(monkeypatch, "claude-sonnet-5-5")
    assert "temperature" not in sent and sent["max_tokens"] > 1200


def test_older_claude_models_keep_the_configured_temperature(client, monkeypatch):
    sent = _capture_anthropic_request(monkeypatch, "claude-haiku-4-5")
    assert sent["temperature"] == 0.8 and sent["max_tokens"] == 1200


def test_spend_cap_counts_reasoning_headroom(client):
    import asyncio

    client.put(
        "/api/settings",
        json={
            "providers": {"anthropic": {"api_key": CANARY}},
            "routing": {"writer": {"provider_id": "anthropic", "model": "claude-sonnet-5-5", "max_tokens": 2800}},
            "daily_spend_cap_usd": 0.05,
        },
    )
    # 1,200 tokens would fit under the cap; 10,800 billable tokens do not.
    with pytest.raises(ai_router.AIProviderError, match="cap"):
        asyncio.run(ai_router.generate_with_role("writer", "s", "u"))


def test_equivalent_address_keeps_the_saved_key(client):
    client.put("/api/settings", json={"providers": {"openai": {"api_key": CANARY}}})
    client.put("/api/settings", json={"providers": {"openai": {"base_url": "https://api.openai.com"}}})
    assert client.get("/api/settings").json()["settings"]["providers"]["openai"]["has_api_key"] is True


def test_environment_ollama_address_is_not_saved(client, monkeypatch):
    from app.config import load_settings, save_settings

    monkeypatch.setenv("TOLSTOY_OLLAMA_URL", "http://host.docker.internal:11434")
    save_settings(load_settings())
    monkeypatch.setenv("TOLSTOY_OLLAMA_URL", "http://ollama:11434")
    assert load_settings().providers["ollama"].base_url == "http://ollama:11434"
