from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.privacy import telemetry, training

CANARY = "sk-FAKE-canary-000111222333"
MINE = "The lighthouse keeper folded every unsent letter into a paper boat and set it on the tide."
DRAFT = "Rain hammered the tin roof while the old clerk counted the forged seals one more time."


@pytest.fixture()
def client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("TOLSTOY_TELEMETRY_URL", raising=False)
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    monkeypatch.delenv("TOLSTOY_TELEMETRY", raising=False)
    return TestClient(app)


def _novel(client: TestClient) -> tuple[str, str]:
    nid = client.post("/api/novels", json={"title": "T", "create_sample_chapter": True}).json()["id"]
    cid = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]["id"]
    return nid, cid


def _save(client: TestClient, nid: str, cid: str, prose: str) -> None:
    r = client.put(f"/api/novels/{nid}/chapters/{cid}/prose", json={"prose": prose})
    assert r.status_code == 200


def _join(client: TestClient, nid: str) -> None:
    assert client.put("/api/privacy/program", json={"join": True, "adult": True}).status_code == 200
    assert client.post(f"/api/privacy/training/{nid}", json={"agree": True}).status_code == 200


def _records(client: TestClient, nid: str) -> list[dict]:
    return client.get(f"/api/privacy/training/{nid}").json()["records"]


def test_nothing_is_recorded_before_opt_in(client):
    _novel(client)
    assert client.get("/api/privacy/telemetry").json()["asked"] is False
    assert not telemetry.log_path().exists()


def test_telemetry_records_only_allowed_fields(client):
    client.put("/api/privacy/telemetry", json={"enabled": True})
    _novel(client)
    telemetry.record("novel_created", title=CANARY)
    telemetry.record("ai_call", role="writer", provider="/home/me/model", ok=True)
    log = telemetry.log_path().read_text()
    assert "novel_created" in log
    assert CANARY not in log
    assert "/home/me" not in log


def test_telemetry_sends_nothing_to_a_receiver_added_after_consent(client, monkeypatch):
    client.put("/api/privacy/telemetry", json={"enabled": True})
    posted: list = []
    monkeypatch.setattr(telemetry.httpx, "post", lambda *a, **k: posted.append(a))
    monkeypatch.setenv("TOLSTOY_TELEMETRY_URL", "https://receiver.invalid/events")
    assert telemetry.flush() == 0 and posted == []
    assert client.get("/api/privacy/telemetry").json()["needs_reconsent"] is True


def test_do_not_track_wins(client, monkeypatch):
    client.put("/api/privacy/telemetry", json={"enabled": True})
    monkeypatch.setenv("DO_NOT_TRACK", "1")
    assert client.get("/api/privacy/telemetry").json()["enabled"] is False


def test_training_is_off_by_default_and_needs_an_adult(client):
    nid, cid = _novel(client)
    _save(client, nid, cid, MINE)
    assert _records(client, nid) == []
    assert client.put("/api/privacy/program", json={"join": True}).status_code == 400
    assert client.post(f"/api/privacy/training/{nid}", json={"agree": True}).status_code == 400


def test_only_new_hand_written_text_is_collected(client):
    nid, cid = _novel(client)
    _save(client, nid, cid, "This paragraph was here well before the writer agreed to anything at all.")
    _join(client, nid)
    training.remember_ai_output(DRAFT, "anthropic", "claude-sonnet-5-5", "https://api.anthropic.com", "anthropic")
    before = "This paragraph was here well before the writer agreed to anything at all."
    _save(client, nid, cid, f"{before}\n\n{DRAFT}\n\n{MINE}")
    records = _records(client, nid)
    assert [r.get("text") for r in records] == [MINE]


def test_edit_of_a_barred_draft_is_dropped_and_of_a_local_draft_is_paired(client):
    nid, cid = _novel(client)
    _join(client, nid)
    training.remember_ai_output(DRAFT, "openai", "gpt-4o", "https://api.openai.com/v1", "openai")
    _save(client, nid, cid, DRAFT)
    _save(client, nid, cid, DRAFT.replace("Rain hammered", "Sleet rattled"))
    assert _records(client, nid) == []

    local = "The ferryman weighed her coin in his palm and shook his head without saying a word."
    training.remember_ai_output(local, "ollama", "qwen3:8b", "http://localhost:11434", "ollama")
    _save(client, nid, cid, local)
    _save(client, nid, cid, local.replace("shook his head", "gave it straight back"))
    [record] = _records(client, nid)
    assert record["type"] == "edit" and record["before_model"] == "qwen3:8b"


def test_secrets_are_scrubbed_and_leaving_stops_collection(client):
    nid, cid = _novel(client)
    _join(client, nid)
    _save(client, nid, cid, f"{MINE} Write to me at someone@example.com with {CANARY} today.")
    export = client.get(f"/api/privacy/training/{nid}/export").text
    assert "someone@example.com" not in export and CANARY not in export and "[removed]" in export
    client.put("/api/privacy/program", json={"join": False})
    assert client.get(f"/api/privacy/training/{nid}/export").status_code == 400
    _save(client, nid, cid, "A brand new paragraph written after leaving the programme for good.")
    assert len(_records(client, nid)) == 1


def test_cloud_and_unlisted_models_are_barred():
    assert training.source_label("ollama", "qwen3:8b", "http://localhost:11434", "ollama").startswith("allowed:")
    for args in [
        ("ollama", "llama3.1:8b", "http://localhost:11434", "ollama"),
        ("ollama", "qwen3:480b-cloud", "http://localhost:11434", "ollama"),
        ("ollama", "qwen3:8b", "https://ollama.example.com", "ollama"),
        ("ollama", "qwen3:8b", "https://localhost.example.com", "ollama"),
        ("ollama", "qwen3:8b", "https://example.com/?u=//localhost", "ollama"),
        ("ollama", "qwen3:8b", "http://localhost:1234/v1", "openai"),
        ("anthropic", "claude-sonnet-5-5", "https://api.anthropic.com", "anthropic"),
    ]:
        assert training.source_label(*args).startswith("barred:")


def test_rejoining_does_not_export_writing_from_the_withdrawn_consent(client):
    nid, cid = _novel(client)
    _join(client, nid)
    _save(client, nid, cid, MINE)
    client.put("/api/privacy/program", json={"join": False})
    _join(client, nid)
    assert MINE not in client.get(f"/api/privacy/training/{nid}/export").text
    assert [r["exported"] for r in _records(client, nid)] == [False]


def test_two_similar_paragraphs_are_both_kept_and_a_revision_replaces_one(client):
    nid, cid = _novel(client)
    _join(client, nid)
    twin = MINE.replace("paper boat", "paper bird")
    _save(client, nid, cid, MINE)
    _save(client, nid, cid, f"{MINE}\n\n{twin}")
    assert [r["text"] for r in _records(client, nid)] == [MINE, twin]
    revised = twin.replace("on the tide", "on the morning tide")
    _save(client, nid, cid, f"{MINE}\n\n{revised}")
    assert [r["text"] for r in _records(client, nid)] == [MINE, revised]


def test_a_missed_fingerprint_pauses_collection_until_the_novel_is_included_again(client, monkeypatch):
    nid, cid = _novel(client)
    _join(client, nid)

    def broken(*a, **k):
        raise OSError("disk full")

    with monkeypatch.context() as m:
        m.setattr(training, "_remember", broken)
        training.remember_ai_output(DRAFT, "ollama", "qwen3:8b", "http://localhost:11434", "ollama")
    assert client.get(f"/api/privacy/training/{nid}").json()["paused"] is True
    _save(client, nid, cid, MINE)
    assert _records(client, nid) == []
    client.post(f"/api/privacy/training/{nid}", json={"agree": True})
    assert client.get(f"/api/privacy/training/{nid}").json()["paused"] is False


def test_overlapping_sends_post_each_event_once(client, monkeypatch):
    monkeypatch.setenv("TOLSTOY_TELEMETRY_URL", "https://receiver.invalid/events")
    monkeypatch.setattr(telemetry, "_flush_in_background", lambda: None)
    client.put("/api/privacy/telemetry", json={"enabled": True})
    posted: list = []

    class Ok:
        def raise_for_status(self):
            return self

    def slow_post(*a, **k):
        posted.append(k["json"]["events"])
        assert telemetry.flush() == 0  # a second sender arriving mid-post backs off
        return Ok()

    monkeypatch.setattr(telemetry.httpx, "post", slow_post)
    assert telemetry.flush() > 0 and len(posted) == 1


def test_opting_out_removes_the_id_from_the_log(client):
    client.put("/api/privacy/telemetry", json={"enabled": True})
    assert "install_id" in telemetry.log_path().read_text()
    client.put("/api/privacy/telemetry", json={"enabled": False})
    assert "install_id" not in telemetry.log_path().read_text()
