from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.context_compiler import compile_context
from app.engines.plot_health import run_whole_novel_audit
from app.engines.progress_sim import compute_effective_state
from app.engines.regression_tests import run_regression_tests
from app.engines.style_sheet_lint import lint_style_sheet
from app.engines.timeline_engine import shortest_travel_days, validate_timeline
from app.main import app
from app.models.schemas import (
    CausalEdge,
    ChapterCard,
    Character,
    InjuryRecord,
    KnowledgeFact,
    LocationEdge,
    MiceThread,
    NovelMetadata,
    OpenThread,
    PlotData,
    PowerSkill,
    PowerSystem,
    ProgressDelta,
    Storyboard,
    StyleSheet,
    TimelineData,
    TimelineEvent,
    WorldData,
    WorldLocation,
    WorldRule,
)
from app.storage.export import export_dpo_jsonl, export_epub_bytes, export_markdown
from app.storage.fs_store import NovelFileStore
from app.storage.git_repo import NovelGitRepo
from app.storage.index_db import IndexStore
from app.storage.snapshots import SnapshotStore


def _make_novel(tmp_path: Path) -> NovelFileStore:
    store = NovelFileStore(tmp_path / "test_novel")
    store.initialize(NovelMetadata(title="Glass Citadel", author="Tester", genre="Mystery Fantasy"))

    loc_a = WorldLocation(id="loc_a", name="Ash Harbor", trigger_keywords=["harbor"])
    loc_b = WorldLocation(id="loc_b", name="High Spire", trigger_keywords=["spire"])
    store.save_world(
        WorldData(
            locations=[loc_a, loc_b],
            edges=[
                LocationEdge(from_location_id="loc_a", to_location_id="loc_b", distance_km=120, travel_days=4.0)
            ],
            rules=[WorldRule(title="Iron Law", layer="hard_invariant", description="Steel cancels ink magic.")],
        )
    )

    ch = Character(
        id="chr_1",
        name="Mara Voss",
        role="protagonist",
        want="Find the ledger",
        knowledge=[
            KnowledgeFact(
                fact="The warden is a traitor",
                keywords=["warden traitor"],
                truth_status="true",
                learned_in_chapter=3,
            )
        ],
    )
    store.save_characters([ch])
    store.save_power_systems(
        [PowerSystem(name="Inkcraft", ranks=["Novice", "Scribe"], skills=[PowerSkill(name="Ash Veil")])]
    )
    store.save_progress_deltas(
        [
            ProgressDelta(
                character_id="chr_1",
                chapter_number=1,
                story_day=0.0,
                rank_change="Novice",
                rank_numeric_delta=1,
                resource_deltas={"gold": 10},
                injury_added=InjuryRecord(description="Sprained wrist", severity="minor", incurred_chapter=1, incurred_day=0.0, recovery_days=2.0),
            ),
            ProgressDelta(
                character_id="chr_1",
                chapter_number=2,
                story_day=1.0,
                rank_numeric_delta=-1,  # Silent regression without reason!
                skills_unlocked=["Ash Veil"],
                resource_deltas={"gold": -15},  # Overdraft!
            ),
        ]
    )

    ch1 = ChapterCard(
        id="ch_1",
        number=1,
        title="Salt and Ledger",
        brief="Mara reaches Ash Harbor and searches for clues.",
        pov_character_id="chr_1",
        present_character_ids=["chr_1"],
        location_id="loc_a",
        story_day=0.0,
    )
    ch2 = ChapterCard(
        id="ch_2",
        number=2,
        title="Impossible Climb",
        brief="Mara suddenly arrives at High Spire one day later.",
        pov_character_id="chr_1",
        present_character_ids=["chr_1"],
        location_id="loc_b",
        story_day=1.0,  # Only 1 day gap for a 4-day trip!
    )
    store.save_storyboard(Storyboard(chapters=[ch1, ch2]))
    store.save_chapter_prose(
        "ch_1",
        "Mara stepped off the boat in Ash Harbor. She muttered that the warden traitor left a mark. "
        "It wasn't fear, it was calculation. She couldn't help but notice Ash Veil shimmer.",
        ch1,
    )
    store.save_chapter_prose("ch_2", "Wind tore at the stone ledges of High Spire.", ch2)

    store.save_plot(
        PlotData(
            mice_threads=[
                MiceThread(id="m1", type="milieu", title="Outer", opened_chapter=1, closed_chapter=2),
                MiceThread(id="m2", type="inquiry", title="Inner", opened_chapter=1, closed_chapter=3),
            ],
            open_threads=[OpenThread(title="Missing captain", opened_chapter=1, last_touched_chapter=1, urgency=7)],
        )
    )
    return store


def test_progress_sim_and_recovery(tmp_path: Path):
    store = _make_novel(tmp_path)
    char = store.load_characters()[0]
    deltas = store.load_progress_deltas()

    st1 = compute_effective_state(char, deltas, at_chapter=1, at_story_day=0.5)
    assert st1.rank == "Novice"
    assert len(st1.active_injuries) == 1
    assert st1.skills_unlocked == []

    st2 = compute_effective_state(char, deltas, at_chapter=2, at_story_day=5.0)
    assert "Ash Veil" in st2.skills_unlocked
    assert len(st2.active_injuries) == 0  # healed after 2 days


def test_context_compiler_cacheable_prefix(tmp_path: Path):
    store = _make_novel(tmp_path)
    sb = store.load_storyboard()
    pkt1 = compile_context(store, sb.chapters[0], token_budget=4000)
    pkt2 = compile_context(store, sb.chapters[1], token_budget=4000)
    assert pkt1.cacheable_prefix_hash == pkt2.cacheable_prefix_hash
    assert pkt1.cacheable_tokens > 0
    assert any(i.title == "Rule: Iron Law" for i in pkt1.items)
    assert any(i.title == "Location: Ash Harbor" for i in pkt1.items)


def test_regression_tests_detect_all_violations(tmp_path: Path):
    store = _make_novel(tmp_path)
    issues = run_regression_tests(store)
    cats = {i.category for i in issues}
    assert "knowledge" in cats
    assert "unlock" in cats
    assert "travel" in cats
    assert "rank" in cats
    assert "inventory" in cats
    assert "mice" in cats


def test_ai_tell_and_style_linters():
    prose = (
        "It wasn't a sword, it was a promise. It wasn't winter, it was grief. "
        "It wasn't silence, it was a warning. She felt angry and let out a breath she didn't know "
        "she was holding. The tapestry of the hall was a testament to the king's colour."
    )
    res = detect_ai_tells(prose)
    assert res["score"] > 30
    rules = {f["rule"] for f in res["findings"]}
    assert "contrast_template" in rules
    assert "buzzword" in rules
    assert "emotion_telling" in rules

    style_warns = lint_style_sheet(prose, StyleSheet(dictionary="US"))
    assert any("color" in w["message"] for w in style_warns)


def test_timeline_math_and_cycle_detection(tmp_path: Path):
    store = _make_novel(tmp_path)
    world = store.load_world()
    assert shortest_travel_days(world, "loc_a", "loc_b") == 4.0

    tl = TimelineData(
        events=[
            TimelineEvent(id="e1", title="Start", story_day=0.0, location_id="loc_a", character_ids=["chr_1"]),
            TimelineEvent(id="e2", title="Jump", story_day=1.0, location_id="loc_b", character_ids=["chr_1"]),
        ],
        causal_edges=[
            CausalEdge(from_event_id="e1", to_event_id="e2", relation="causes"),
            CausalEdge(from_event_id="e2", to_event_id="e1", relation="causes"),
        ],
    )
    issues = validate_timeline(tl, world)
    assert any("cycle" in s.lower() for s in issues)
    assert any("travel" in s.lower() for s in issues)


def test_git_snapshots_index_and_exports(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "tolstoy_home"))
    store = _make_novel(tmp_path)
    git = NovelGitRepo(store.root)
    git.ensure_initialized()
    assert git.status()["initialized"] is True

    br = git.create_branch("what-if-twist")
    assert br["ok"] is True
    assert git.status()["branch"] == "what-if-twist"

    snaps = SnapshotStore(store.root)
    s1 = snaps.create("ch_1", "Draft v1", label="First")
    assert snaps.load_prose("ch_1", s1.id) == "Draft v1"
    diff = snaps.unified_diff("Draft v1", "Draft v2")
    assert "-Draft v1" in diff and "+Draft v2" in diff

    idx = IndexStore(store.root)
    counts = idx.rebuild(store)
    assert counts["chapters"] == 2
    hits = idx.search("Ash Harbor")
    assert len(hits) >= 1

    md = export_markdown(store)
    assert "# Glass Citadel" in md
    epub = export_epub_bytes(store)
    with zipfile.ZipFile(io.BytesIO(epub)) as zf:
        assert "mimetype" in zf.namelist()
        assert "OEBPS/content.opf" in zf.namelist()
    assert export_dpo_jsonl(store) == ""

    audit = run_whole_novel_audit(store)
    assert audit.total_chapters == 2
    assert 0 <= audit.health_score <= 100


def test_api_smoke(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TOLSTOY_HOME", str(tmp_path / "tolstoy_home"))
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["app"] == "Tolstoy"

    created = client.post(
        "/api/novels",
        json={"title": "API Smoke Novel", "genre": "Sci-Fi", "premise": "A courier in orbit."},
    )
    assert created.status_code == 200
    nid = created.json()["id"]

    listed = client.get("/api/novels")
    assert any(n["id"] == nid for n in listed.json())

    audit = client.get(f"/api/novels/{nid}/engines/audit")
    assert audit.status_code == 200
    assert audit.json()["total_chapters"] == 1
