from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.plot_health import run_whole_novel_audit
from app.engines.regression_tests import run_regression_tests
from app.engines.timeline_engine import shortest_travel_days
from app.main import app
from app.models.schemas import (
    ChapterCard,
    Character,
    NovelMetadata,
    RegressionTest,
    Storyboard,
    WorldData,
    WorldLocation,
)
from app.plugins.manager import uninstall_plugin
from app.storage.fs_store import NovelFileStore
from app.storage.snapshots import SnapshotStore


def test_path_traversal_blocked(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    assert uninstall_plugin("../outside") is False
    assert uninstall_plugin("a/b") is False
    assert uninstall_plugin("") is False

    snaps = SnapshotStore(tmp_path / "novel")
    with pytest.raises(FileNotFoundError):
        snaps.load_prose("ch_1", "../../secret")
    with pytest.raises(FileNotFoundError):
        snaps.load_prose("ch_1", "sub/snap_0001")


def test_legacy_config_migration_and_corrupt_recovery(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir(parents=True)
    monkeypatch.setenv("TOLSTOY_HOME", str(home))
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-env-key-123456")

    # Legacy config lacking opencode_go and routing
    legacy = {
        "providers": {
            "openai": {
                "id": "openai",
                "name": "OpenAI",
                "kind": "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-existing-9999",
                "default_model": "gpt-4o-mini",
                "enabled": True,
            }
        }
    }
    (home / "config.json").write_text(json.dumps(legacy), encoding="utf-8")

    cfg = load_settings()
    assert cfg.providers["openai"].api_key == "sk-existing-9999"
    assert "opencode_go" in cfg.providers
    assert cfg.providers["opencode_go"].api_key == "oc-env-key-123456"
    assert "writer" in cfg.routing

    # Corrupt config recovers cleanly
    (home / "config.json").write_text("{not valid json", encoding="utf-8")
    recovered = load_settings()
    assert "ollama" in recovered.providers
    assert "opencode_go" in recovered.providers


def test_plugin_linters_wired_into_audit(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    store = NovelFileStore(tmp_path / "nvl")
    store.initialize(NovelMetadata(title="Plugin Audit Test"))
    ch = ChapterCard(id="ch_1", number=1, title="Test")
    store.save_storyboard(Storyboard(chapters=[ch]))
    store.save_chapter_prose("ch_1", "She suddenly noticed the rusted gate.", ch)

    report = run_whole_novel_audit(store)
    plugin_warns = [w for w in report.style_warnings if str(w.get("rule", "")).startswith("plugin:")]
    assert len(plugin_warns) >= 1


def test_edge_cases_and_error_codes(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    # Empty prose AI-tell check
    assert detect_ai_tells("")["score"] == 0

    # Disconnected location graph returns None
    world = WorldData(locations=[WorldLocation(id="a", name="A"), WorldLocation(id="b", name="B")])
    assert shortest_travel_days(world, "a", "b") is None
    assert shortest_travel_days(world, "a", "a") == 0.0

    # Invalid regex in custom regression test doesn't crash
    store = NovelFileStore(tmp_path / "empty_nvl")
    store.initialize(NovelMetadata(title="Empty"))
    store.save_storyboard(Storyboard(chapters=[ChapterCard(id="c1", number=1, title="One")]))
    store.save_chapter_prose("c1", "Some text.")
    store.save_regression_tests(
        [RegressionTest(name="Bad Regex", rule_type="regex_forbidden", pattern="[unclosed")]
    )
    assert run_regression_tests(store) == []

    # API 400 / 404 checks
    client = TestClient(app)
    assert client.get("/api/novels/does_not_exist").status_code == 404
    assert client.get("/api/novels/nvl_sample01/export/docx").status_code == 400
    assert client.get("/api/novels/nvl_sample01/chapters/missing_ch").status_code == 404
    assert client.get("/api/novels/nvl_sample01/engines/progress/missing_char").status_code == 404


def test_50_chapter_stress_regression(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "tolstoy_home"))
    store = NovelFileStore(tmp_path / "stress50")
    store.initialize(NovelMetadata(title="Fifty Chapters"))
    store.save_characters([Character(id="chr_p", name="Hero", role="protagonist")])
    chapters = [ChapterCard(id=f"ch_{i}", number=i, title=f"Ch {i}", pov_character_id="chr_p", story_day=float(i)) for i in range(1, 51)]
    store.save_storyboard(Storyboard(chapters=chapters))
    for ch in chapters:
        store.save_chapter_prose(ch.id, f"Chapter {ch.number} prose unfolds with crisp momentum and steady stakes.", ch)

    t0 = time.monotonic()
    report = run_whole_novel_audit(store)
    elapsed = time.monotonic() - t0
    assert report.total_chapters == 50
    assert report.health_score == 100
    assert elapsed < 3.0, f"50-chapter audit took too long: {elapsed:.2f}s"


def test_trait_drift_and_full_harness_pipeline(tmp_path: Path, monkeypatch):
    from unittest.mock import AsyncMock, patch

    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    store = NovelFileStore(tmp_path / "trait_nvl")
    store.initialize(NovelMetadata(title="Trait Drift Novel"))
    ch_obj = Character(id="chr_m", name="Mara", role="protagonist")
    ch_obj.physical.eye_color = "gray"
    store.save_characters([ch_obj])
    c1 = ChapterCard(id="ch_1", number=1, title="Eyes", pov_character_id="chr_m", present_character_ids=["chr_m"])
    store.save_storyboard(Storyboard(chapters=[c1]))
    store.save_chapter_prose("ch_1", "Mara blinked her bright green eyes against the glare.", c1)

    issues = run_regression_tests(store)
    assert any(i.category == "trait" for i in issues)

    # Full multi-agent harness pipeline via API (triggers auto-repair on AI-tell prose)
    client = TestClient(app)
    nid = client.post("/api/novels", json={"title": "Pipeline Test"}).json()["id"]
    ch_id = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]["id"]

    call_responses = [
        {"text": "Wants: survival\nHiding: forged pass\nLeak: taps ring", "provider_id": "ollama", "model": "m", "input_tokens": 10, "output_tokens": 10, "cost_usd": 0.0},
        {"text": "It wasn't fear, it was a tapestry. It wasn't cold, it was a testament. It wasn't dark, it was a beacon.", "provider_id": "ollama", "model": "m", "input_tokens": 20, "output_tokens": 20, "cost_usd": 0.0},
        {"text": "Rain hissed off the iron eaves. She gripped her coat and slipped past the watchman.", "provider_id": "ollama", "model": "m", "input_tokens": 20, "output_tokens": 20, "cost_usd": 0.0},
        {"text": "Sharp opening beat; watchman tension works well.", "provider_id": "ollama", "model": "m", "input_tokens": 20, "output_tokens": 10, "cost_usd": 0.0},
    ]
    with patch("app.ai.agents.prompts.generate_with_role", new=AsyncMock(side_effect=call_responses)):
        resp = client.post(
            f"/api/novels/{nid}/ai/pipeline/{ch_id}",
            json={"include_subtext": True, "max_repair_passes": 2, "run_critic": True, "plan_beats": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["repair_passes_run"] == 1
        assert "Rain hissed off the iron eaves" in data["prose"]
        assert "watchman tension" in data["critique"]
        assert len(data["trace"]) >= 4

    # Plugin spark action resolution works
    with patch("app.ai.agents.prompts.generate_with_role", new=AsyncMock(return_value=call_responses[2])):
        sp = client.post(
            f"/api/novels/{nid}/ai/spark/{ch_id}",
            json={"selected_text": "She noticed the gate.", "action": "pacing-tightener:cut_filters"},
        )
        assert sp.status_code == 200


def test_relationships_and_npc_groups_in_context(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))
    client = TestClient(app)
    nid = client.post("/api/novels", json={"title": "Academy Arc"}).json()["id"]
    ch_id = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]["id"]

    # Create two important characters with a relationship link
    r = client.put(
        f"/api/novels/{nid}/modules/characters",
        json=[
            {
                "id": "c_a",
                "name": "Rin",
                "role": "protagonist",
                "persona": "Dry and observant",
                "backstory": "Former courier",
                "capabilities": "Stealth and locks",
                "always_include": True,
                "relationships": [{"target_character_id": "c_b", "label": "rival", "notes": "grudging respect"}],
            },
            {"id": "c_b", "name": "Kael", "role": "deuteragonist", "persona": "Blunt duelist"},
        ],
    )
    assert r.status_code == 200

    # Create an NPC group tracked by class
    g = client.put(
        f"/api/novels/{nid}/modules/npc_groups",
        json=[
            {
                "id": "npc_1",
                "name": "Academy Co-students",
                "description": "Gossipy cadets who bet on duel outcomes.",
                "trigger_keywords": ["academy", "hook"],
            }
        ],
    )
    assert g.status_code == 200
    assert client.get(f"/api/novels/{nid}/modules/npc_groups").json()[0]["name"] == "Academy Co-students"

    # Update chapter brief to mention academy so NPC group triggers into context
    sb = client.get(f"/api/novels/{nid}/storyboard").json()
    sb["chapters"][0]["brief"] = "Rin meets Kael in the academy courtyard."
    client.put(f"/api/novels/{nid}/storyboard", json=sb)

    ctx = client.get(f"/api/novels/{nid}/engines/context/{ch_id}").json()
    joined = "\n".join(i["content"] for i in ctx["items"] if i["included"])
    assert "Kael: rival" in joined
    assert "Academy Co-students" in joined
    assert "Stealth and locks" in joined


def test_spend_cap_enforced_and_context_depth_and_hair_drift_and_pin_reject(tmp_path: Path, monkeypatch):
    import asyncio

    from app.ai.router import AIProviderError, generate_with_role
    from app.engines.context_compiler import compile_context
    from app.models.schemas import AppSettings, SpendRecord
    from app.storage.export import export_json_bundle

    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "home"))

    # 1. Spend cap is enforced before making a cloud provider call
    cfg = AppSettings(daily_spend_cap_usd=0.01, per_chapter_spend_cap_usd=0.01)
    cfg.routing["writer"].provider_id = "openai"
    cfg.routing["writer"].model = "gpt-4o"
    cfg.spend_log.append(SpendRecord(cost_usd=0.05))
    with pytest.raises(AIProviderError, match="Daily spend cap"):
        asyncio.run(generate_with_role("writer", "sys", "usr", settings=cfg))

    # 2. Context compiler includes ghost/wound/lie/truth/want/need/subtext_rules/physical
    store = NovelFileStore(tmp_path / "depth_nvl")
    store.initialize(NovelMetadata(title="Depth Novel"))
    hero = Character(
        id="chr_d",
        name="Sera",
        role="protagonist",
        ghost="Lost her ship",
        wound="Fears open water",
        lie="Alone is safer",
        truth="Crew matters",
        want="Pay the debt",
        need="Trust allies",
        subtext_rules=["Checks compass when lying"],
        always_include=True,
    )
    hero.physical.eye_color = "gray"
    hero.physical.hair = "short dark"
    hero.physical.scars = ["palm burn"]
    store.save_characters([hero])
    c1 = ChapterCard(id="ch_1", number=1, title="Harbor", pov_character_id="chr_d", present_character_ids=["chr_d"])
    store.save_storyboard(Storyboard(chapters=[c1]))
    store.save_chapter_prose("ch_1", "Sera brushed her bright blonde hair from her face.", c1)

    pkt = compile_context(store, c1)
    ctx_text = pkt.dynamic_context
    assert "ghost=Lost her ship" in ctx_text
    assert "lie=Alone is safer" in ctx_text
    assert "Checks compass when lying" in ctx_text
    assert "eyes: gray" in ctx_text
    assert "scars: palm burn" in ctx_text

    # 3. Hair color drift caught by regression tests
    issues = run_regression_tests(store)
    assert any(i.category == "trait" and "hair" in i.message.lower() for i in issues)

    # 4. JSON export includes npc_groups, review_pins, dpo_pairs
    bundle = json.loads(export_json_bundle(store))
    assert "npc_groups" in bundle
    assert "review_pins" in bundle
    assert "dpo_pairs" in bundle

    # 5. Pin reject endpoint works
    client = TestClient(app)
    nid = client.post("/api/novels", json={"title": "Pin Reject Novel"}).json()["id"]
    ch_id = client.get(f"/api/novels/{nid}/storyboard").json()["chapters"][0]["id"]
    pin = client.post(
        f"/api/novels/{nid}/chapters/{ch_id}/pins",
        json={"selected_text": "Some line", "instruction": "Tighten"},
    ).json()
    rej = client.post(f"/api/novels/{nid}/chapters/{ch_id}/pins/{pin['id']}/reject").json()
    assert rej["ok"] is True
    assert rej["pin"]["status"] == "rejected"
