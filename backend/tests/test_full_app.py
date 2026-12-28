from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.ai.cost import compute_cost_usd, estimate_run_cost
from app.main import app
from app.models.schemas import AppSettings, SpendRecord


def test_sample_novel_loads_and_audits_cleanly(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)

    novels = client.get("/api/novels").json()
    sample = next((n for n in novels if n["id"] == "nvl_sample01"), None)
    assert sample is not None, "Starter sample novel should be auto-discovered"
    assert sample["chapter_count"] == 3

    audit = client.get("/api/novels/nvl_sample01/engines/audit")
    assert audit.status_code == 200
    data = audit.json()
    assert data["total_chapters"] == 3
    assert data["total_words"] > 200
    assert data["health_score"] >= 80
    assert data["timeline_issues"] == []

    # FTS5 Search
    hits = client.get("/api/novels/nvl_sample01/search?q=Saltgate").json()
    assert len(hits) >= 1

    # Context compiler with exclude
    ctx = client.get("/api/novels/nvl_sample01/engines/context/ch_s02?exclude=system:sys_ink").json()
    assert ctx["cacheable_tokens"] > 0
    assert not any(i["source"] == "system:sys_ink" for i in ctx["items"])

    # Timeline validation
    tl = client.get("/api/novels/nvl_sample01/engines/timeline/validate").json()
    assert tl["issues"] == []
    assert len(tl["events"]) == 3

    # All export formats
    for fmt, ctype in [
        ("markdown", "text/markdown"),
        ("txt", "text/plain"),
        ("json", "application/json"),
        ("html", "text/html"),
        ("epub", "application/epub+zip"),
        ("dpo", "application/jsonl"),
    ]:
        resp = client.get(f"/api/novels/nvl_sample01/export/{fmt}")
        assert resp.status_code == 200, f"Export {fmt} failed"
        assert ctype in resp.headers["content-type"]
        if fmt == "epub":
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                assert "mimetype" in zf.namelist()
                assert "OEBPS/content.opf" in zf.namelist()
        elif fmt == "json":
            bundle = json.loads(resp.text)
            assert bundle["metadata"]["title"] == "The Inkward Chronicle"


def test_full_end_to_end_workflow(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)

    # 1. Create novel
    r = client.post(
        "/api/novels",
        json={"title": "Full Flow Test", "genre": "Fantasy", "premise": "A clockmaker steals hours."},
    )
    assert r.status_code == 200
    nid = r.json()["id"]

    # 2. Fetch storyboard & chapter 1
    sb = client.get(f"/api/novels/{nid}/storyboard").json()
    ch_id = sb["chapters"][0]["id"]

    # 3. Edit prose + snapshot
    save1 = client.put(
        f"/api/novels/{nid}/chapters/{ch_id}/prose",
        json={
            "prose": "The bronze bell rang twice. Rain hammered the alley slate.",
            "create_snapshot": True,
            "snapshot_label": "v1",
            "commit_message": "draft: v1",
        },
    ).json()
    assert save1["word_count"] == 10
    snap_id = save1["snapshot"]["id"]

    # 4. Update prose + diff snapshot + restore
    client.put(
        f"/api/novels/{nid}/chapters/{ch_id}/prose",
        json={"prose": "The silver bell rang three times."},
    )
    diff = client.get(f"/api/novels/{nid}/chapters/{ch_id}/snapshots/{snap_id}/diff").json()["diff"]
    assert "bronze bell" in diff and "silver bell" in diff
    restored = client.post(f"/api/novels/{nid}/chapters/{ch_id}/snapshots/{snap_id}/restore").json()
    assert "bronze bell" in restored["prose"]

    # 5. Review Pin + Accept -> DPO pair + Feedback memory
    pin = client.post(
        f"/api/novels/{nid}/chapters/{ch_id}/pins",
        json={"selected_text": "bronze bell rang twice", "instruction": "Make the chime more ominous"},
    ).json()
    acc = client.post(f"/api/novels/{nid}/chapters/{ch_id}/pins/{pin['id']}/accept").json()
    assert acc["ok"] is True
    dpo = client.get(f"/api/novels/{nid}/export/dpo").text.strip()
    assert dpo
    parsed_dpo = json.loads(dpo)
    assert parsed_dpo["prompt"] == "Make the chime more ominous"

    # 6. Git branches: fork, edit, switch, merge, remote
    br = client.post(f"/api/novels/{nid}/git/branches", json={"name": "alt-opening", "switch": True}).json()
    assert br["ok"] is True
    client.put(
        f"/api/novels/{nid}/chapters/{ch_id}/prose",
        json={"prose": "Alternative opening branch prose.", "commit_message": "alt: opening"},
    )
    sw = client.post(f"/api/novels/{nid}/git/switch", json={"name": "main"}).json()
    assert sw["ok"] is True
    mg = client.post(f"/api/novels/{nid}/git/merge", json={"name": "alt-opening"}).json()
    assert mg["ok"] is True
    rem = client.post(f"/api/novels/{nid}/git/remote", json={"url": "https://example.com/repo.git"}).json()
    assert rem["ok"] is True

    # 7. Modules round-trip CRUD
    chars = client.put(
        f"/api/novels/{nid}/modules/characters",
        json=[{"id": "chr_t1", "name": "Tessa", "role": "protagonist", "status": "alive"}],
    )
    assert chars.status_code == 200
    assert client.get(f"/api/novels/{nid}/modules/characters").json()[0]["name"] == "Tessa"

    notes = client.put(
        f"/api/novels/{nid}/modules/notes",
        json=[{"id": "not_t1", "title": "Idea", "content": "Check clock gear lore."}],
    )
    assert notes.status_code == 200
    assert client.get(f"/api/novels/{nid}/modules/notes").json()[0]["title"] == "Idea"

    # 8. State-apply updates deltas + knowledge + re-runs regression tests
    sa = client.post(
        f"/api/novels/{nid}/ai/state-apply/{ch_id}",
        json={
            "deltas": [{"character_id": "chr_t1", "summary": "Learned chime lock", "skills_unlocked": ["Chime Lock"]}],
            "new_facts": [{"character_id": "chr_t1", "fact": "Clock stops at midnight", "keywords": ["midnight"]}],
        },
    ).json()
    assert sa["ok"] is True
    assert sa["added_deltas"] == 1
    assert sa["added_facts"] == 1

    eff = client.get(f"/api/novels/{nid}/engines/progress/chr_t1?at_chapter=1").json()
    assert "Chime Lock" in eff["skills_unlocked"]

    # 9. Unregister novel (safe, does not delete folder)
    del_res = client.delete(f"/api/novels/{nid}").json()
    assert del_res["ok"] is True


def test_settings_masking_and_spend_caps(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)

    # Save an API key
    r = client.put(
        "/api/settings",
        json={"providers": {"openai": {"api_key": "sk-test-secret-12345678", "enabled": True}}},
    )
    assert r.status_code == 200
    openai_p = r.json()["settings"]["providers"]["openai"]
    assert openai_p["api_key"] == ""
    assert openai_p["has_api_key"] is True
    assert "sk-t" in openai_p["api_key_masked"]

    # Updating other field with empty key preserves existing key
    r2 = client.put(
        "/api/settings",
        json={"providers": {"openai": {"api_key": "", "default_model": "gpt-4o"}}},
    )
    assert r2.json()["settings"]["providers"]["openai"]["has_api_key"] is True
    assert r2.json()["settings"]["providers"]["openai"]["default_model"] == "gpt-4o"

    # OpenCode Go endpoint is registered and OpenAI-compatible
    oc = r2.json()["settings"]["providers"]["opencode_go"]
    assert oc["name"] == "OpenCode Go"
    assert oc["kind"] == "openai_compatible"
    assert oc["base_url"] == "https://opencode.ai/inference/go/v1"

    # Cost math & cap enforcement
    cost, savings = compute_cost_usd("openai", "gpt-4o", input_tokens=10000, output_tokens=1000, cached_tokens=8000)
    assert cost > 0 and savings > 0

    cfg = AppSettings(daily_spend_cap_usd=0.01, per_chapter_spend_cap_usd=0.01)
    cfg.routing["writer"].provider_id = "openai"
    cfg.routing["writer"].model = "gpt-4o"
    cfg.spend_log.append(SpendRecord(cost_usd=0.02))
    est = estimate_run_cost(cfg, role="writer", prompt_text="hello world")
    assert est.within_caps is False
    assert "Daily spend cap" in est.cap_warning


def test_mocked_ai_draft_and_sse_stream(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)

    nid = client.post("/api/novels", json={"title": "AI Mock Novel"}).json()["id"]
    ch_id = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]["id"]

    fake_res = {
        "text": "The clock tower groaned. Below it, wet cobbles mirrored every amber lamp.",
        "provider_id": "ollama",
        "model": "mock-model",
        "input_tokens": 120,
        "output_tokens": 40,
        "cost_usd": 0.0,
    }
    with patch("app.ai.agents.prompts.generate_with_role", new=AsyncMock(return_value=fake_res)):
        draft = client.post(f"/api/novels/{nid}/ai/draft/{ch_id}", json={"extra_direction": "Tense"})
        assert draft.status_code == 200
        assert "clock tower groaned" in draft.json()["prose"]

        # SSE stream endpoint
        with client.stream("POST", f"/api/novels/{nid}/ai/draft-stream/{ch_id}", json={}) as resp:
            assert resp.status_code == 200
            body = "".join(resp.iter_text())
            assert "event: context" in body
            assert "event: done" in body


def test_frontend_spa_served():
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert "Tolstoy" in r.text


def test_plugin_ecosystem_lifecycle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)

    # Built-in plugins discovered
    listed = client.get("/api/plugins").json()
    ids = {p["manifest"]["id"] for p in listed}
    assert "pacing-tightener" in ids
    assert "litrpg-stat-guard" in ids

    # Lint hook fires enabled built-in plugin rules
    hits = client.post("/api/plugins/lint", json={"text": "She suddenly noticed the door."}).json()
    assert any(h["plugin_id"] == "pacing-tightener" for h in hits)

    # Enable litrpg-stat-guard and verify it now catches [LVL: 4]
    t = client.put("/api/plugins/litrpg-stat-guard/toggle", json={"enabled": True})
    assert t.status_code == 200
    assert t.json()["manifest"]["enabled"] is True
    hits2 = client.post("/api/plugins/lint", json={"text": "Status: [LVL: 4]"}).json()
    assert any(h["plugin_id"] == "litrpg-stat-guard" for h in hits2)

    # Spark actions contributed by enabled plugins
    sparks = client.get("/api/plugins/spark-actions").json()
    assert any(s["plugin_id"] == "pacing-tightener" for s in sparks)
    assert any(s["plugin_id"] == "litrpg-stat-guard" for s in sparks)

    # Install custom user plugin, test, uninstall
    inst = client.post(
        "/api/plugins",
        json={
            "id": "my-test-plugin",
            "name": "My Test Plugin",
            "version": "0.1.0",
            "capabilities": ["linter"],
            "enabled": True,
            "banned_phrases": ["plot armor"],
        },
    )
    assert inst.status_code == 200
    assert inst.json()["source"] == "user"
    hits3 = client.post("/api/plugins/lint", json={"text": "Thick plot armor saved him."}).json()
    assert any(h["plugin_id"] == "my-test-plugin" for h in hits3)

    d = client.delete("/api/plugins/my-test-plugin")
    assert d.status_code == 200
    assert d.json()["ok"] is True
