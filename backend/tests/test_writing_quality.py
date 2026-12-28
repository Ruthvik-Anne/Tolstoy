"""Long-form drafting: context window, memory, planning and protection of the manuscript."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.ai import router as ai_router
from app.ai.agents.prompts import draft_chapter
from app.ai.cost import compute_cost_usd
from app.ai.prose import clean_reply, rewrite_problem
from app.api.routes import _parse_chat_reply
from app.config import load_settings, save_settings
from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.context_compiler import _matches_keywords, compile_context
from app.main import app
from app.models.schemas import ChapterCard, NovelMetadata, SceneCard, Storyboard
from app.storage.fs_store import NovelFileStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    return TestClient(app)


class FakeModel:
    """Stands in for generate_with_role and records every request."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    async def __call__(self, role, system_prompt, user_prompt, **kwargs):
        self.calls.append({"role": role, "system": system_prompt, "user": user_prompt, **kwargs})
        out = self.reply(role, system_prompt, user_prompt)
        out = out if isinstance(out, dict) else {"text": out}
        return {"provider_id": "ollama", "model": "m", "cost_usd": 0.0, "truncated": False, **out}


def _novel(client, **chapter_fields):
    nid = client.post("/api/novels", json={"title": "Long Form"}).json()["id"]
    sb = client.get(f"/api/novels/{nid}/storyboard").json()
    sb["chapters"][0].update(chapter_fields)
    client.put(f"/api/novels/{nid}/storyboard", json=sb)
    return nid, sb["chapters"][0]["id"]


def test_ollama_window_grows_with_the_request(monkeypatch):
    monkeypatch.delenv("TOLSTOY_OLLAMA_MAX_CTX", raising=False)
    num_ctx, num_predict = ai_router._ollama_window("word " * 5000, 2800)
    assert num_ctx >= 8192 and num_predict == 2800
    with pytest.raises(ai_router.AIProviderError, match="TOLSTOY_OLLAMA_MAX_CTX"):
        ai_router._ollama_window("word " * 20000, 2800)


def test_reasoning_is_never_returned_as_prose():
    assert clean_reply("<think>plan the scene</think>\nHere is the chapter:\nRain fell.") == "Rain fell."
    assert clean_reply('"Here is the key," she said.\nHe took it.').startswith('"Here is')


def test_rewrite_guard():
    old = "keep this line " + "word " * 200
    assert rewrite_problem(old, "word " * 40, []) is not None
    assert rewrite_problem(old, old, [], truncated=True) is not None
    assert rewrite_problem(old, "word " * 203, ["keep this line"]) is not None
    assert rewrite_problem(old, old, ["keep this line"]) is None


def test_chat_never_overwrites_prose_with_an_unstructured_reply():
    answer = "You could raise the stakes. " * 60
    assert _parse_chat_reply(answer, has_manuscript=True)[1] is None
    assert _parse_chat_reply('{"reply": "ok", "draft": "line one\nline two"}', True)[1] == "line one\nline two"
    assert _parse_chat_reply('{"reply": "cut", "draft": "half a chap', False)[1] is None


def test_triggers_match_whole_words():
    assert _matches_keywords("she also left", ["Al"]) is None
    assert _matches_keywords("the Warden's keys", ["warden"]) == "warden"


def test_default_cliches_survive_a_custom_list_and_repetition_is_flagged():
    text = "A palpable tension filled the hall. " + "The iron gate groaned open slowly. " * 3
    rules = {f["rule"] for f in detect_ai_tells(text, ["zzz"])["findings"]}
    assert {"buzzword", "repeated_phrase"} <= rules


def test_context_carries_story_memory_and_plan(tmp_path):
    store = NovelFileStore(tmp_path / "n")
    store.initialize(NovelMetadata(title="Memory"))
    chapters = [
        ChapterCard(id="c1", number=1, title="One", summary="Mara stole the ledger.", word_count=900),
        ChapterCard(id="c2", number=2, title="Two", brief="Mara is followed."),
        ChapterCard(id="c3", number=3, title="Three", brief="The ledger burns."),
    ]
    store.save_storyboard(Storyboard(chapters=chapters))
    packet = compile_context(store, chapters[1])
    assert "Mara stole the ledger." in packet.dynamic_context
    assert "DO NOT WRITE OR RESOLVE IT YET: The ledger burns." in packet.dynamic_context


def test_pipeline_plans_scenes_and_drafts_each(client):
    nid, cid = _novel(client, brief="Mara breaks into the vault.")

    def reply(role, system, user):
        if role == "planner":
            beats = [{"title": f"B{i}", "goal": "g", "conflict": "c", "outcome": "o"} for i in range(3)]
            return json.dumps({"beats": beats})
        return f"Scene text number {len(model.calls)}. " + "word " * 100

    model = FakeModel(reply)
    with patch("app.ai.agents.prompts.generate_with_role", new=model):
        res = client.post(
            f"/api/novels/{nid}/ai/pipeline/{cid}",
            json={"include_subtext": False, "run_critic": False, "max_repair_passes": 0, "target_words": 2100},
        )
    assert res.status_code == 200
    writes = [c for c in model.calls if c["role"] == "writer"]
    assert len(writes) == 3
    assert "Write ONLY scene 2 of 3" in writes[1]["user"] and "THE CHAPTER SO FAR ENDS" in writes[1]["user"]
    saved = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]
    assert len(saved["scenes"]) == 3


def test_cut_off_draft_is_continued(client):
    nid, cid = _novel(client, brief="A quiet night.")
    replies = iter([{"text": "The door opened and", "truncated": True}, {"text": "nobody came in."}])
    model = FakeModel(lambda *a: next(replies))
    with patch("app.ai.agents.prompts.generate_with_role", new=model):
        res = client.post(f"/api/novels/{nid}/ai/draft/{cid}", json={}).json()
    assert res["prose"] == "The door opened and nobody came in."
    assert res["truncated"] is False


def test_next_draft_remembers_the_previous_chapter(client):
    nid, cid = _novel(client, brief="Opening.")
    client.put(f"/api/novels/{nid}/chapters/{cid}/prose", json={"prose": "Mara ran along the quay. " * 40})
    sb = client.get(f"/api/novels/{nid}/storyboard").json()
    sb["chapters"].append(ChapterCard(id="c2", number=2, title="Next", brief="Aftermath.").model_dump(mode="json"))
    client.put(f"/api/novels/{nid}/storyboard", json=sb)
    model = FakeModel(lambda role, *a: "Mara escaped the quay." if role == "state_updater" else "Dawn came.")
    with patch("app.ai.agents.prompts.generate_with_role", new=model):
        assert client.post(f"/api/novels/{nid}/ai/draft/c2", json={}).status_code == 200
        assert client.post(f"/api/novels/{nid}/ai/draft/c2", json={}).status_code == 200
    # Summarized once, then reused; and it reaches the writer.
    assert [c["role"] for c in model.calls] == ["state_updater", "writer", "writer"]
    assert "Mara escaped the quay." in model.calls[1]["user"]


def test_truncated_repair_keeps_the_original(client):
    nid, cid = _novel(client)
    original = "It wasn't fear, it was a tapestry. It wasn't cold, it was a beacon. " * 30
    client.put(f"/api/novels/{nid}/chapters/{cid}/prose", json={"prose": original})
    model = FakeModel(lambda *a: {"text": "Rain fell.", "truncated": True})
    with patch("app.ai.agents.prompts.generate_with_role", new=model):
        res = client.post(f"/api/novels/{nid}/ai/auto-repair/{cid}").json()
    assert res["repaired"] is False and "output tokens" in res["reason"]
    assert client.get(f"/api/novels/{nid}/chapters/{cid}").json()["prose"].strip() == original.strip()
    assert model.calls[0]["max_tokens"] > 600


def test_ollama_request_sets_num_ctx(client, monkeypatch):
    sent = {}

    class Fake:
        def __init__(self, *a, **k): ...
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a): ...
        async def post(self, url, headers=None, json=None):
            sent.update(json)
            body = {"message": {"content": "ok"}, "done_reason": "length"}
            return ai_router.httpx.Response(200, json=body)

    monkeypatch.setattr(ai_router.httpx, "AsyncClient", Fake)
    res = asyncio.run(ai_router.generate_with_role("writer", "s", "u"))
    assert sent["options"]["num_ctx"] >= 8192 and res["truncated"] is True


def test_scene_cards_reach_the_writer(client):
    scene = SceneCard(title="Vault", goal="take the seal", conflict="a sleeping guard").model_dump(mode="json")
    nid, cid = _novel(client, brief="Heist.", scenes=[scene])
    model = FakeModel(lambda *a: "Done.")
    with patch("app.ai.agents.prompts.generate_with_role", new=model):
        client.post(f"/api/novels/{nid}/ai/draft/{cid}", json={})
    assert "take the seal" in model.calls[0]["user"] and "a sleeping guard" in model.calls[0]["user"]


def test_first_cloud_key_moves_untouched_routing_only(client):
    res = client.put("/api/settings", json={"providers": {"openrouter": {"api_key": "sk-or-test"}}}).json()
    assert res["auto_routed"] == "openrouter"
    routing = res["settings"]["routing"]
    assert {r["provider_id"] for r in routing.values()} == {"openrouter"}
    assert routing["writer"]["model"] == "deepseek/deepseek-v4.1-flash"
    # A second key must not override a choice that has already been made.
    res = client.put("/api/settings", json={"providers": {"anthropic": {"api_key": "sk-ant-test"}}}).json()
    assert res["auto_routed"] is None
    assert res["settings"]["routing"]["writer"]["provider_id"] == "openrouter"


def test_cached_and_written_tokens_are_priced_separately():
    plain, _ = compute_cost_usd("anthropic", "claude-sonnet-5-6", 10_000, 0)
    cached, _ = compute_cost_usd("anthropic", "claude-sonnet-5-6", 10_000, 0, cached_tokens=10_000)
    written, _ = compute_cost_usd("anthropic", "claude-sonnet-5-6", 10_000, 0, cache_write_tokens=10_000)
    assert (plain, cached, written) == (0.02, 0.001, 0.025)


@pytest.mark.parametrize(("provider", "writer_calls"), [("ollama", 3), ("openrouter", 1)])
def test_cloud_writers_draft_a_normal_chapter_in_one_call(client, tmp_path, provider, writer_calls):
    cfg = load_settings()
    cfg.providers[provider].api_key = "k"
    cfg.routing["writer"].provider_id = provider
    save_settings(cfg)
    store = NovelFileStore(tmp_path / "novel")
    store.initialize(NovelMetadata(id="n", title="N"))
    chapter = ChapterCard(
        id="c1", number=1, title="One", brief="A heist.",
        scenes=[SceneCard(id=f"s{i}", order=i, title=f"S{i}") for i in range(3)],
    )
    store.save_storyboard(Storyboard(chapters=[chapter]))
    calls = []

    async def fake(**kwargs):
        calls.append(kwargs)
        return ai_router.Reply("word " * 900 if writer_calls == 3 else "word " * 2400, 10, 10, False)

    with patch.object(ai_router, "_call_provider", fake):
        result = asyncio.run(draft_chapter(store, chapter, target_words=2400))
    assert len(calls) == writer_calls
    assert result["segments"] == writer_calls
