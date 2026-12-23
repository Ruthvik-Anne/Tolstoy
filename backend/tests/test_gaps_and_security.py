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


def test_50_chapter_stress_regression(tmp_path: Path):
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
