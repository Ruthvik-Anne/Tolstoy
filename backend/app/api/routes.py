from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.ai.agents.prompts import (
    auto_repair_chapter,
    delta_patch_pin,
    draft_chapter,
    ensure_summaries,
    extract_state_deltas,
    generate_setup_questions,
    generate_story_bible,
    plan_beats,
    revise_chapter,
    run_critic_pass,
    run_editorial_pass,
    run_rehearsal,
    run_spark_action,
    run_subtext_primer,
)
from app.ai.cost import estimate_run_cost, summarize_spend
from app.ai.presets import PRESETS, apply_preset, routing_is_untouched
from app.ai.prose import tokens_for_words
from app.ai.router import (
    AIProviderError,
    _normalize_base_url,
    detect_ollama,
    list_provider_models,
    test_provider_connection,
)
from app.config import get_default_novels_dir, load_settings, mask_settings, save_settings
from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.context_compiler import compile_context
from app.engines.plot_health import run_whole_novel_audit
from app.engines.progress_sim import compute_effective_state
from app.engines.regression_tests import run_regression_tests
from app.engines.style_sheet_lint import lint_style_sheet
from app.engines.timeline_engine import format_story_date, validate_timeline
from app.models.schemas import (
    ChapterCard,
    Character,
    DpoPair,
    NarrativeShape,
    NoteItem,
    NovelMetadata,
    NpcGroup,
    PlotData,
    PowerSystem,
    ProgressDelta,
    ProviderConfig,
    RegressionTest,
    ReleaseConfig,
    ReviewPin,
    RoleRouting,
    SceneCard,
    Storyboard,
    StyleSheet,
    TimelineData,
    WorldData,
    WorldLocation,
    WorldRule,
    utc_now_iso,
)
from app.plugins.manager import (
    PluginManifest,
    get_plugin_spark_actions,
    install_plugin,
    list_plugins,
    run_plugin_linters,
    set_plugin_enabled,
    uninstall_plugin,
)
from app.privacy import telemetry, training
from app.storage.export import (
    export_dpo_jsonl,
    export_epub_bytes,
    export_html,
    export_json_bundle,
    export_markdown,
    export_txt,
)
from app.storage.fs_store import NovelFileStore
from app.storage.git_repo import NovelGitRepo
from app.storage.index_db import IndexStore
from app.storage.snapshots import SnapshotStore

router = APIRouter(prefix="/api")


def _slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s[:48] or "novel"


def _resolve_novel_store(novel_id: str) -> NovelFileStore:
    settings = load_settings()
    for p_str in settings.registered_novels:
        p = Path(p_str)
        store = NovelFileStore(p)
        if store.exists():
            try:
                if store.load_metadata().id == novel_id:
                    return store
            except Exception:
                continue
    # Also scan default novels dir and repo sample-novel for newly added/sample novels
    scan_dirs: list[Path] = []
    default_dir = get_default_novels_dir()
    if default_dir.exists():
        scan_dirs.extend(child for child in default_dir.iterdir() if child.is_dir())
    sample_dir = Path(__file__).resolve().parents[3] / "sample-novel"
    if sample_dir.is_dir():
        scan_dirs.append(sample_dir)
    for child in scan_dirs:
        store = NovelFileStore(child)
        if store.exists():
            try:
                if store.load_metadata().id == novel_id:
                    return store
            except Exception:
                continue
    raise HTTPException(status_code=404, detail=f"Novel '{novel_id}' not found")


def _commit_chapter(store: NovelFileStore, chapter: ChapterCard) -> None:
    """Writes one chapter card onto a fresh storyboard.

    Model calls take minutes; saving the board loaded before them would undo edits made meanwhile.
    """
    sb = store.load_storyboard()
    sb.chapters = [chapter if c.id == chapter.id else c for c in sb.chapters]
    store.save_storyboard(sb)


def _get_chapter(store: NovelFileStore, chapter_id: str) -> tuple[Storyboard, ChapterCard]:
    sb = store.load_storyboard()
    ch = next((c for c in sb.chapters if c.id == chapter_id), None)
    if not ch:
        raise HTTPException(status_code=404, detail=f"Chapter '{chapter_id}' not found")
    return sb, ch


# ---------------------------------------------------------------------------
# Health, Settings & Providers
# ---------------------------------------------------------------------------


@router.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "app": "Tolstoy", "version": "0.1.0"}


@router.get("/settings")
async def get_settings() -> dict[str, Any]:
    cfg = load_settings()
    return {
        "settings": mask_settings(cfg),
        "spend": summarize_spend(cfg),
    }


class SettingsPatch(BaseModel):
    providers: dict[str, dict[str, Any]] | None = None
    routing: dict[str, RoleRouting] | None = None
    economy_mode: bool | None = None
    daily_spend_cap_usd: float | None = None
    per_chapter_spend_cap_usd: float | None = None
    active_novel_id: str | None = None


@router.put("/settings")
async def update_settings(payload: SettingsPatch) -> dict[str, Any]:
    cfg = load_settings()
    added_keys: list[str] = []
    if payload.providers:
        for pid, pdata in payload.providers.items():
            existing = cfg.providers.get(pid)
            new_key = pdata.get("api_key")
            if existing:
                new_url = pdata.get("base_url")
                if new_url is not None and not same_base_url(new_url, existing.base_url, existing.kind):
                    # A saved key belongs to the address it was saved for.
                    existing.api_key = ""
                if new_key:
                    if new_key != existing.api_key:
                        added_keys.append(pid)
                    existing.api_key = new_key
                for k in ("name", "kind", "base_url", "default_model", "enabled"):
                    if k in pdata and pdata[k] is not None:
                        setattr(existing, k, pdata[k])
            else:
                cfg.providers[pid] = ProviderConfig.model_validate(pdata)
    if payload.routing:
        cfg.routing.update(payload.routing)
    if payload.economy_mode is not None:
        cfg.economy_mode = payload.economy_mode
    if payload.daily_spend_cap_usd is not None:
        cfg.daily_spend_cap_usd = max(0.0, payload.daily_spend_cap_usd)
    if payload.per_chapter_spend_cap_usd is not None:
        cfg.per_chapter_spend_cap_usd = max(0.0, payload.per_chapter_spend_cap_usd)
    if payload.active_novel_id is not None:
        cfg.active_novel_id = payload.active_novel_id
    # A writer who pastes one cloud key should not also have to route five roles.
    auto_routed = next((pid for pid in added_keys if pid in PRESETS), None)
    if auto_routed and routing_is_untouched(cfg):
        apply_preset(cfg, auto_routed)
    else:
        auto_routed = None
    save_settings(cfg)
    return {"settings": mask_settings(cfg), "spend": summarize_spend(cfg), "auto_routed": auto_routed}


@router.get("/providers/ollama/detect")
async def ollama_detect(base_url: str = "http://localhost:11434") -> dict[str, Any]:
    return await detect_ollama(base_url)


class TestProviderBody(BaseModel):
    provider_id: str
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None


def same_base_url(a: str, b: str, kind: str) -> bool:
    """True when both spellings send requests to the same place."""
    return _normalize_base_url(a, kind) == _normalize_base_url(b, kind)


def _probe_provider(prov: ProviderConfig, body: TestProviderBody) -> ProviderConfig:
    """A copy of the provider to try. The saved key is never sent to a different address."""
    probe = ProviderConfig(**prov.model_dump())
    if body.base_url and not same_base_url(body.base_url, prov.base_url, prov.kind):
        probe.base_url = body.base_url
        probe.api_key = ""
    if body.api_key:
        probe.api_key = body.api_key
    return probe


@router.post("/providers/test")
async def provider_test(body: TestProviderBody) -> dict[str, Any]:
    cfg = load_settings()
    prov = cfg.providers.get(body.provider_id)
    if not prov:
        raise HTTPException(status_code=404, detail="Unknown provider")
    probe = _probe_provider(prov, body)
    result = await test_provider_connection(probe, model=body.model)
    telemetry.record("provider_test", provider=probe.id, ok=bool(result.get("ok")))
    return result


@router.post("/providers/models")
async def provider_models(body: TestProviderBody) -> dict[str, Any]:
    cfg = load_settings()
    prov = cfg.providers.get(body.provider_id)
    if not prov:
        raise HTTPException(status_code=404, detail="Unknown provider")
    probe = _probe_provider(prov, body)
    return await list_provider_models(probe)


# ---------------------------------------------------------------------------
# Novels CRUD & Search
# ---------------------------------------------------------------------------


@router.get("/novels")
async def list_novels() -> list[dict[str, Any]]:
    cfg = load_settings()
    seen: set[str] = set()
    result: list[dict[str, Any]] = []

    candidates = [Path(p) for p in cfg.registered_novels]
    default_dir = get_default_novels_dir()
    if default_dir.exists():
        for child in sorted(default_dir.iterdir()):
            if child.is_dir():
                candidates.append(child)
    sample_dir = Path(__file__).resolve().parents[3] / "sample-novel"
    if sample_dir.is_dir():
        candidates.append(sample_dir)

    for path in candidates:
        resolved = str(path.expanduser().resolve())
        if resolved in seen:
            continue
        store = NovelFileStore(path)
        if not store.exists():
            continue
        try:
            meta = store.load_metadata()
            sb = store.load_storyboard()
            seen.add(resolved)
            result.append(
                {
                    "id": meta.id,
                    "path": resolved,
                    "metadata": meta.model_dump(mode="json"),
                    "chapter_count": len(sb.chapters),
                    "total_words": sum(c.word_count for c in sb.chapters),
                }
            )
        except Exception:
            continue
    return result


class CreateNovelBody(BaseModel):
    title: str
    author: str = "Director"
    genre: str = "Web Novel"
    premise: str = ""
    tone: str = ""
    narrative_shape: NarrativeShape = NarrativeShape.CUSTOM
    has_power_system: bool = False
    folder_path: str | None = None
    create_sample_chapter: bool = True


@router.post("/novels")
async def create_novel(body: CreateNovelBody) -> dict[str, Any]:
    if body.folder_path:
        root = Path(body.folder_path).expanduser().resolve()
    else:
        base = get_default_novels_dir()
        root = base / _slug(body.title)
        idx = 2
        while (root / "novel.json").exists():
            root = base / f"{_slug(body.title)}-{idx}"
            idx += 1

    meta = NovelMetadata(
        title=body.title,
        author=body.author,
        genre=body.genre,
        premise=body.premise,
        tone=body.tone,
        narrative_shape=body.narrative_shape,
        has_power_system=body.has_power_system,
    )
    store = NovelFileStore(root)
    store.initialize(meta)

    if body.create_sample_chapter:
        ch1 = ChapterCard(
            number=1,
            title="Opening Hook",
            brief="Establish voice, immediate stakes, and end with a sharp cliffhanger.",
            tension=6,
            story_day=0.0,
            release_order=1,
        )
        sb = Storyboard(chapters=[ch1])
        store.save_storyboard(sb)
        store.save_chapter_prose(ch1.id, "", ch1)

    git = NovelGitRepo(root)
    git.ensure_initialized()
    idx_store = IndexStore(root)
    idx_store.rebuild(store)

    cfg = load_settings()
    resolved = str(root)
    if resolved not in cfg.registered_novels:
        cfg.registered_novels.append(resolved)
    cfg.active_novel_id = meta.id
    save_settings(cfg)
    telemetry.record("novel_created")

    return {
        "id": meta.id,
        "path": resolved,
        "metadata": meta.model_dump(mode="json"),
    }


class OpenNovelBody(BaseModel):
    folder_path: str


@router.post("/novels/open")
async def open_novel(body: OpenNovelBody) -> dict[str, Any]:
    root = Path(body.folder_path).expanduser().resolve()
    store = NovelFileStore(root)
    if not store.exists():
        raise HTTPException(status_code=400, detail="No Tolstoy novel.json found in that folder.")
    meta = store.load_metadata()
    NovelGitRepo(root).ensure_initialized()
    IndexStore(root).rebuild(store)
    cfg = load_settings()
    resolved = str(root)
    if resolved not in cfg.registered_novels:
        cfg.registered_novels.append(resolved)
    cfg.active_novel_id = meta.id
    save_settings(cfg)
    return {"id": meta.id, "path": resolved, "metadata": meta.model_dump(mode="json")}


@router.get("/novels/{novel_id}")
async def get_novel(novel_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    meta = store.load_metadata()
    git = NovelGitRepo(store.root)
    return {
        "id": meta.id,
        "path": str(store.root),
        "metadata": meta.model_dump(mode="json"),
        "storyboard": store.load_storyboard().model_dump(mode="json"),
        "git": git.status(),
    }


@router.put("/novels/{novel_id}/metadata")
async def update_metadata(novel_id: str, meta: NovelMetadata) -> NovelMetadata:
    store = _resolve_novel_store(novel_id)
    saved = store.save_metadata(meta)
    NovelGitRepo(store.root).commit(f"chore: update metadata for {saved.title}")
    return saved


@router.post("/novels/{novel_id}/index/rebuild")
async def rebuild_index(novel_id: str) -> dict[str, int]:
    store = _resolve_novel_store(novel_id)
    return IndexStore(store.root).rebuild(store)


@router.get("/novels/{novel_id}/search")
async def search_novel(novel_id: str, q: str) -> list[dict[str, Any]]:
    store = _resolve_novel_store(novel_id)
    idx = IndexStore(store.root)
    hits = idx.search(q)
    if not hits:
        idx.rebuild(store)
        hits = idx.search(q)
    return hits


# ---------------------------------------------------------------------------
# Storyboard & Chapters
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/storyboard")
async def get_storyboard(novel_id: str) -> Storyboard:
    return _resolve_novel_store(novel_id).load_storyboard()


@router.put("/novels/{novel_id}/storyboard")
async def save_storyboard(novel_id: str, sb: Storyboard) -> Storyboard:
    store = _resolve_novel_store(novel_id)
    saved = store.save_storyboard(sb)
    NovelGitRepo(store.root).commit("storyboard: update board layout & chapters")
    return saved


@router.get("/novels/{novel_id}/chapters/{chapter_id}")
async def get_chapter(novel_id: str, chapter_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    snaps = SnapshotStore(store.root).list_for_chapter(chapter_id)
    pins = [p for p in store.load_review_pins() if p.chapter_id == chapter_id]
    style = store.load_style_sheet()
    ai_tells = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
    style_warns = lint_style_sheet(prose, style)
    plugin_findings = run_plugin_linters(prose)
    return {
        "chapter": ch.model_dump(mode="json"),
        "prose": prose,
        "snapshots": [s.model_dump(mode="json") for s in snaps],
        "pins": [p.model_dump(mode="json") for p in pins],
        "ai_tells": ai_tells,
        "style_warnings": style_warns,
        "plugin_findings": plugin_findings,
    }


class SaveProseBody(BaseModel):
    prose: str
    create_snapshot: bool = False
    snapshot_label: str = "Manual save"
    commit_message: str | None = None


@router.put("/novels/{novel_id}/chapters/{chapter_id}/prose")
async def save_chapter_prose(novel_id: str, chapter_id: str, body: SaveProseBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    sb, ch = _get_chapter(store, chapter_id)
    previous = store.load_chapter_prose(chapter_id)
    wc = store.save_chapter_prose(chapter_id, body.prose, ch)
    # Only hand-saved prose is ever considered, and only for novels with training consent.
    await asyncio.to_thread(training.capture_save, novel_id, chapter_id, previous, body.prose)
    ch.word_count = wc
    ch.updated_at = utc_now_iso()

    style = store.load_style_sheet()
    ai_tells = detect_ai_tells(body.prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
    ch.ai_tell_score = ai_tells["score"]

    reg_issues = run_regression_tests(store, only_chapter_id=chapter_id)
    ch.regression_issues = len(reg_issues)
    if any(i.severity == "error" for i in reg_issues):
        ch.regression_status = "fail"
    elif reg_issues:
        ch.regression_status = "warn"
    else:
        ch.regression_status = "pass"

    store.save_storyboard(sb)

    snap = None
    if body.create_snapshot:
        snap = SnapshotStore(store.root).create(chapter_id, body.prose, label=body.snapshot_label)

    git_res = None
    if body.commit_message:
        git_res = NovelGitRepo(store.root).commit(body.commit_message)

    IndexStore(store.root).rebuild(store)
    return {
        "word_count": wc,
        "ai_tells": ai_tells,
        "regression_issues": [i.model_dump(mode="json") for i in reg_issues],
        "regression_status": ch.regression_status,
        "snapshot": snap.model_dump(mode="json") if snap else None,
        "git": git_res,
    }


@router.post("/novels/{novel_id}/chapters/{chapter_id}/snapshots")
async def create_snapshot(novel_id: str, chapter_id: str, label: str = "Snapshot") -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    snap = SnapshotStore(store.root).create(chapter_id, prose, label=label)
    return snap.model_dump(mode="json")


@router.get("/novels/{novel_id}/chapters/{chapter_id}/snapshots/{snap_id}/diff")
async def diff_snapshot(novel_id: str, chapter_id: str, snap_id: str) -> dict[str, str]:
    store = _resolve_novel_store(novel_id)
    _get_chapter(store, chapter_id)
    snaps = SnapshotStore(store.root)
    old_prose = snaps.load_prose(chapter_id, snap_id)
    cur_prose = store.load_chapter_prose(chapter_id)
    return {"diff": snaps.unified_diff(old_prose, cur_prose, from_label=snap_id, to_label="current")}


@router.post("/novels/{novel_id}/chapters/{chapter_id}/snapshots/{snap_id}/restore")
async def restore_snapshot(novel_id: str, chapter_id: str, snap_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    sb, ch = _get_chapter(store, chapter_id)
    snaps = SnapshotStore(store.root)
    cur_prose = store.load_chapter_prose(chapter_id)
    snaps.create(chapter_id, cur_prose, label=f"Before restore ({snap_id})")
    restored = snaps.load_prose(chapter_id, snap_id)
    ch.word_count = store.save_chapter_prose(chapter_id, restored, ch)
    store.save_storyboard(sb)
    NovelGitRepo(store.root).commit(f"restore: Ch {ch.number} from {snap_id}")
    return {"prose": restored, "word_count": ch.word_count}


# Review Pins & DPO Voice Dataset
class PinBody(BaseModel):
    selected_text: str
    instruction: str


@router.post("/novels/{novel_id}/chapters/{chapter_id}/pins")
async def add_pin(novel_id: str, chapter_id: str, body: PinBody) -> ReviewPin:
    store = _resolve_novel_store(novel_id)
    _get_chapter(store, chapter_id)
    pins = store.load_review_pins()
    pin = ReviewPin(chapter_id=chapter_id, selected_text=body.selected_text, instruction=body.instruction)
    pins.append(pin)
    store.save_review_pins(pins)
    return pin


@router.post("/novels/{novel_id}/chapters/{chapter_id}/pins/{pin_id}/accept")
async def accept_pin(novel_id: str, chapter_id: str, pin_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    sb, ch = _get_chapter(store, chapter_id)
    pins = store.load_review_pins()
    pin = next((p for p in pins if p.id == pin_id and p.chapter_id == chapter_id), None)
    if not pin:
        raise HTTPException(status_code=404, detail="Pin not found")

    prose = store.load_chapter_prose(chapter_id)
    if pin.before_patch and pin.after_patch and pin.before_patch in prose:
        prose = prose.replace(pin.before_patch, pin.after_patch, 1)
        ch.word_count = store.save_chapter_prose(chapter_id, prose, ch)
        store.save_storyboard(sb)
    pin.status = "accepted"
    store.save_review_pins(pins)

    # Record DPO voice training pair
    pairs = store.load_dpo_pairs()
    pairs.append(
        DpoPair(
            chapter_id=chapter_id,
            instruction=pin.instruction,
            rejected=pin.before_patch or pin.selected_text,
            chosen=pin.after_patch or pin.selected_text,
        )
    )
    store.save_dpo_pairs(pairs)

    # Update Feedback Memory in Living Style Sheet if learned rule present
    if pin.learned_rule:
        style = store.load_style_sheet()
        if pin.learned_rule not in style.feedback_memory:
            style.feedback_memory.append(pin.learned_rule)
            store.save_style_sheet(style)

    NovelGitRepo(store.root).commit(f"review: accept fix pin in Ch {ch.number}")
    return {"ok": True, "prose": prose, "word_count": ch.word_count}


@router.post("/novels/{novel_id}/chapters/{chapter_id}/pins/{pin_id}/reject")
async def reject_pin(novel_id: str, chapter_id: str, pin_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _get_chapter(store, chapter_id)
    pins = store.load_review_pins()
    pin = next((p for p in pins if p.id == pin_id and p.chapter_id == chapter_id), None)
    if not pin:
        raise HTTPException(status_code=404, detail="Pin not found")
    pin.status = "rejected"
    store.save_review_pins(pins)
    return {"ok": True, "pin": pin.model_dump(mode="json")}


# ---------------------------------------------------------------------------
# Internal Per-Novel Git Version Control & What-If Branches
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/git/status")
async def git_status(novel_id: str) -> dict[str, Any]:
    git = NovelGitRepo(_resolve_novel_store(novel_id).root)
    return {
        "status": git.status(),
        "branches": git.list_branches(),
        "log": git.log(limit=30),
    }


@router.get("/novels/{novel_id}/git/diff")
async def git_diff(novel_id: str, commit: str | None = None) -> dict[str, str]:
    git = NovelGitRepo(_resolve_novel_store(novel_id).root)
    return {"diff": git.diff(commit_hash=commit)}


class GitCommitBody(BaseModel):
    message: str


@router.post("/novels/{novel_id}/git/commit")
async def git_commit(novel_id: str, body: GitCommitBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).commit(body.message)


class GitBranchBody(BaseModel):
    name: str
    switch: bool = True


@router.post("/novels/{novel_id}/git/branches")
async def git_create_branch(novel_id: str, body: GitBranchBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).create_branch(body.name, switch=body.switch)


@router.post("/novels/{novel_id}/git/switch")
async def git_switch_branch(novel_id: str, body: GitBranchBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).switch_branch(body.name)


@router.post("/novels/{novel_id}/git/merge")
async def git_merge_branch(novel_id: str, body: GitBranchBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).merge_branch(body.name)


class GitRollbackBody(BaseModel):
    commit_hash: str


@router.delete("/novels/{novel_id}")
async def unregister_novel(novel_id: str) -> dict[str, Any]:
    """Removes a novel from Tolstoy's registry without deleting the user's folder on disk."""
    store = _resolve_novel_store(novel_id)
    resolved = str(store.root)
    cfg = load_settings()
    cfg.registered_novels = [p for p in cfg.registered_novels if str(Path(p).expanduser().resolve()) != resolved]
    if cfg.active_novel_id == novel_id:
        cfg.active_novel_id = None
    save_settings(cfg)
    return {"ok": True, "unregistered": resolved}


@router.post("/novels/{novel_id}/git/rollback")
async def git_rollback(novel_id: str, body: GitRollbackBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).rollback_to(body.commit_hash)


class GitRemoteBody(BaseModel):
    url: str
    name: str = "origin"


@router.post("/novels/{novel_id}/git/remote")
async def git_add_remote(novel_id: str, body: GitRemoteBody) -> dict[str, Any]:
    return NovelGitRepo(_resolve_novel_store(novel_id).root).add_remote(body.url, name=body.name)


# ---------------------------------------------------------------------------
# Dynamic Story Systems Modules
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/modules/characters")
async def get_characters(novel_id: str) -> list[Character]:
    return _resolve_novel_store(novel_id).load_characters()


@router.put("/novels/{novel_id}/modules/characters")
async def put_characters(novel_id: str, chars: list[Character]) -> list[Character]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_characters(chars)
    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit("characters: update character DB")
    return saved


@router.get("/novels/{novel_id}/modules/npc_groups")
async def get_npc_groups(novel_id: str) -> list[NpcGroup]:
    return _resolve_novel_store(novel_id).load_npc_groups()


@router.put("/novels/{novel_id}/modules/npc_groups")
async def put_npc_groups(novel_id: str, groups: list[NpcGroup]) -> list[NpcGroup]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_npc_groups(groups)
    NovelGitRepo(store.root).commit("characters: update NPC groups")
    return saved


@router.get("/novels/{novel_id}/modules/progress")
async def get_progress(novel_id: str) -> list[ProgressDelta]:
    return _resolve_novel_store(novel_id).load_progress_deltas()


@router.put("/novels/{novel_id}/modules/progress")
async def put_progress(novel_id: str, deltas: list[ProgressDelta]) -> list[ProgressDelta]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_progress_deltas(deltas)
    NovelGitRepo(store.root).commit("progress: update state deltas")
    return saved


@router.get("/novels/{novel_id}/modules/systems")
async def get_systems(novel_id: str) -> list[PowerSystem]:
    return _resolve_novel_store(novel_id).load_power_systems()


@router.put("/novels/{novel_id}/modules/systems")
async def put_systems(novel_id: str, systems: list[PowerSystem]) -> list[PowerSystem]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_power_systems(systems)
    NovelGitRepo(store.root).commit("systems: update power systems")
    return saved


@router.get("/novels/{novel_id}/modules/world")
async def get_world(novel_id: str) -> WorldData:
    return _resolve_novel_store(novel_id).load_world()


@router.put("/novels/{novel_id}/modules/world")
async def put_world(novel_id: str, world: WorldData) -> WorldData:
    store = _resolve_novel_store(novel_id)
    saved = store.save_world(world)
    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit("world: update world data")
    return saved


@router.get("/novels/{novel_id}/modules/plot")
async def get_plot(novel_id: str) -> PlotData:
    return _resolve_novel_store(novel_id).load_plot()


@router.put("/novels/{novel_id}/modules/plot")
async def put_plot(novel_id: str, plot: PlotData) -> PlotData:
    store = _resolve_novel_store(novel_id)
    saved = store.save_plot(plot)
    NovelGitRepo(store.root).commit("plot: update plot arcs & threads")
    return saved


@router.get("/novels/{novel_id}/modules/timeline")
async def get_timeline(novel_id: str) -> TimelineData:
    return _resolve_novel_store(novel_id).load_timeline()


@router.put("/novels/{novel_id}/modules/timeline")
async def put_timeline(novel_id: str, timeline: TimelineData) -> TimelineData:
    store = _resolve_novel_store(novel_id)
    saved = store.save_timeline(timeline)
    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit("timeline: update timeline & causal DAG")
    return saved


@router.get("/novels/{novel_id}/modules/tests")
async def get_tests(novel_id: str) -> list[RegressionTest]:
    return _resolve_novel_store(novel_id).load_regression_tests()


@router.put("/novels/{novel_id}/modules/tests")
async def put_tests(novel_id: str, tests: list[RegressionTest]) -> list[RegressionTest]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_regression_tests(tests)
    NovelGitRepo(store.root).commit("tests: update regression test suite")
    return saved


@router.get("/novels/{novel_id}/modules/style")
async def get_style(novel_id: str) -> StyleSheet:
    return _resolve_novel_store(novel_id).load_style_sheet()


@router.put("/novels/{novel_id}/modules/style")
async def put_style(novel_id: str, style: StyleSheet) -> StyleSheet:
    store = _resolve_novel_store(novel_id)
    saved = store.save_style_sheet(style)
    NovelGitRepo(store.root).commit("style: update living style sheet")
    return saved


@router.get("/novels/{novel_id}/modules/release")
async def get_release(novel_id: str) -> ReleaseConfig:
    return _resolve_novel_store(novel_id).load_release_config()


@router.put("/novels/{novel_id}/modules/release")
async def put_release(novel_id: str, cfg: ReleaseConfig) -> ReleaseConfig:
    store = _resolve_novel_store(novel_id)
    saved = store.save_release_config(cfg)
    NovelGitRepo(store.root).commit("release: update release & backlog ops")
    return saved


@router.get("/novels/{novel_id}/modules/notes")
async def get_notes(novel_id: str) -> list[NoteItem]:
    return _resolve_novel_store(novel_id).load_notes()


@router.put("/novels/{novel_id}/modules/notes")
async def put_notes(novel_id: str, notes: list[NoteItem]) -> list[NoteItem]:
    store = _resolve_novel_store(novel_id)
    saved = store.save_notes(notes)
    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit("notes: update scratchpad notes")
    return saved


# ---------------------------------------------------------------------------
# Zero-Token Deterministic Engines
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/engines/context/{chapter_id}")
async def engine_context(
    novel_id: str,
    chapter_id: str,
    budget: int = 6000,
    exclude: str = "",
    pin: str = "",
) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    excluded_ids = {x for x in exclude.split(",") if x}
    pinned_ids = {x for x in pin.split(",") if x}
    packet = compile_context(store, ch, token_budget=budget, pinned_ids=pinned_ids, excluded_ids=excluded_ids)
    return packet.model_dump(mode="json")


@router.post("/novels/{novel_id}/engines/regression")
async def engine_regression(novel_id: str, chapter_id: str | None = None) -> list[dict[str, Any]]:
    store = _resolve_novel_store(novel_id)
    issues = run_regression_tests(store, only_chapter_id=chapter_id)
    return [i.model_dump(mode="json") for i in issues]


class LintBody(BaseModel):
    text: str


@router.post("/novels/{novel_id}/engines/ai-tell-lint")
async def engine_ai_tell_lint(novel_id: str, body: LintBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    style = store.load_style_sheet()
    return detect_ai_tells(body.text, style.banned_cliches, style.max_em_dashes_per_1000_words)


@router.post("/novels/{novel_id}/engines/style-lint")
async def engine_style_lint(novel_id: str, body: LintBody) -> list[dict[str, Any]]:
    store = _resolve_novel_store(novel_id)
    style = store.load_style_sheet()
    return lint_style_sheet(body.text, style)


@router.get("/novels/{novel_id}/engines/audit")
async def engine_audit(novel_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    return run_whole_novel_audit(store).model_dump(mode="json")


@router.get("/novels/{novel_id}/engines/progress/{character_id}")
async def engine_progress_at(novel_id: str, character_id: str, at_chapter: int = 1, at_day: float | None = None) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    char = next((c for c in store.load_characters() if c.id == character_id), None)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    state = compute_effective_state(char, store.load_progress_deltas(), at_chapter, at_day)
    return state.model_dump(mode="json")


@router.get("/novels/{novel_id}/engines/timeline/validate")
async def engine_timeline_validate(novel_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    tl = store.load_timeline()
    world = store.load_world()
    issues = validate_timeline(tl, world)
    formatted_events = [
        {**ev.model_dump(mode="json"), "formatted_date": format_story_date(ev.story_day, tl.calendar)}
        for ev in tl.events
    ]
    return {"issues": issues, "events": formatted_events}


# ---------------------------------------------------------------------------
# Export Endpoints
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/export/{fmt}")
async def export_novel(novel_id: str, fmt: str) -> Response:
    store = _resolve_novel_store(novel_id)
    slug = _slug(store.load_metadata().title)
    if fmt == "markdown" or fmt == "md":
        return Response(
            content=export_markdown(store),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
        )
    if fmt == "txt":
        return Response(
            content=export_txt(store),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.txt"'},
        )
    if fmt == "json":
        return Response(
            content=export_json_bundle(store),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.json"'},
        )
    if fmt == "html":
        return Response(
            content=export_html(store),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.html"'},
        )
    if fmt == "epub":
        return Response(
            content=export_epub_bytes(store),
            media_type="application/epub+zip",
            headers={"Content-Disposition": f'attachment; filename="{slug}.epub"'},
        )
    if fmt in ("dpo", "jsonl"):
        return Response(
            content=export_dpo_jsonl(store),
            media_type="application/jsonl; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}-dpo.jsonl"'},
        )
    raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")


# ---------------------------------------------------------------------------
# AI Agents & Cost Estimator
# ---------------------------------------------------------------------------


@router.get("/novels/{novel_id}/ai/estimate/{chapter_id}")
async def ai_estimate(novel_id: str, chapter_id: str, role: str = "writer", budget: int = 6000) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    packet = compile_context(store, ch, token_budget=budget)
    cfg = load_settings()
    est = estimate_run_cost(
        cfg,
        role=role,
        prompt_text=packet.dynamic_context + "\n" + ch.brief,
        cached_prefix_text=packet.cacheable_prefix,
        chapter_id=ch.id,
        novel_id=novel_id,
    )
    return est.model_dump(mode="json")


class SetupPitchBody(BaseModel):
    pitch: str
    answers: str = ""
    title: str = "Untitled Story"


@router.post("/ai/setup/questions")
async def ai_setup_questions(body: SetupPitchBody) -> dict[str, Any]:
    try:
        return await generate_setup_questions(body.pitch)
    except AIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/novels/{novel_id}/ai/setup/apply")
async def ai_setup_apply(novel_id: str, body: SetupPitchBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    try:
        res = await generate_story_bible(body.pitch, body.answers, body.title)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    bible = res["bible"]
    meta = store.load_metadata()
    meta.genre = bible.get("genre", meta.genre)
    meta.tone = bible.get("tone", meta.tone)
    meta.premise = body.pitch
    meta.has_power_system = bool(bible.get("has_power_system", meta.has_power_system))
    try:
        meta.narrative_shape = NarrativeShape(bible.get("narrative_shape", meta.narrative_shape.value))
    except Exception:
        pass
    store.save_metadata(meta)

    chars = [
        Character(
            name=c.get("name", "Unnamed"),
            role=c.get("role", "supporting"),
            summary=c.get("summary", "") or c.get("persona", ""),
            persona=c.get("persona", ""),
            backstory=c.get("backstory", ""),
            capabilities=c.get("capabilities", ""),
            voice_quirks=c.get("voice_quirks", []),
        )
        for c in bible.get("characters", [])
    ]
    if chars:
        store.save_characters(chars)

    world = store.load_world()
    for loc in bible.get("locations", []):
        world.locations.append(
            WorldLocation(
                name=loc.get("name", "Location"),
                region=loc.get("region", ""),
                climate=loc.get("climate", ""),
                description=loc.get("description", ""),
                sensory_texture=loc.get("sensory_texture", []),
            )
        )
    for r in bible.get("rules", []):
        layer = r.get("layer", "hard_invariant")
        if layer not in ("hard_invariant", "soft_norm", "secret"):
            layer = "hard_invariant"
        world.rules.append(WorldRule(title=r.get("title", "Rule"), layer=layer, description=r.get("description", "")))
    store.save_world(world)

    style = store.load_style_sheet()
    if bible.get("style_anchors"):
        style.voice_anchors = list(bible["style_anchors"])
        store.save_style_sheet(style)

    if bible.get("chapters"):
        sb = Storyboard(
            chapters=[
                ChapterCard(
                    number=int(c.get("number", i)),
                    title=c.get("title", f"Chapter {i}"),
                    brief=c.get("brief", ""),
                    tension=max(1, min(10, int(c.get("tension", 5)))),
                    cliffhanger_tag=c.get("cliffhanger_tag", ""),
                    release_order=i,
                )
                for i, c in enumerate(bible["chapters"], start=1)
            ]
        )
        store.save_storyboard(sb)

    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit("architect: auto-configure story systems from pitch")
    return {"ok": True, "bible": bible, "cost_usd": res["cost_usd"]}


class DraftBody(BaseModel):
    extra_direction: str = ""
    token_budget: int = 6000


@router.post("/novels/{novel_id}/ai/draft/{chapter_id}")
async def ai_draft(novel_id: str, chapter_id: str, body: DraftBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    await ensure_summaries(store, _get_chapter(store, chapter_id)[1])
    _, ch = _get_chapter(store, chapter_id)
    NovelGitRepo(store.root).commit(f"chore: safety save before AI draft Ch {ch.number}")
    try:
        res = await draft_chapter(store, ch, extra_direction=body.extra_direction, token_budget=body.token_budget)
    except AIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    cur = store.load_chapter_prose(chapter_id)
    if cur.strip():
        SnapshotStore(store.root).create(chapter_id, cur, label="Before AI draft")
    ch.word_count = store.save_chapter_prose(chapter_id, res["prose"], ch)
    _commit_chapter(store, ch)
    NovelGitRepo(store.root).commit(f"draft: AI draft Ch {ch.number} ({ch.word_count}w)")
    return res


@router.post("/novels/{novel_id}/ai/auto-repair/{chapter_id}")
async def ai_auto_repair(novel_id: str, chapter_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    SnapshotStore(store.root).create(chapter_id, prose, label="Before auto-repair")
    try:
        res = await auto_repair_chapter(store, ch, prose)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if res["repaired"]:
        ch.word_count = store.save_chapter_prose(chapter_id, res["prose"], ch)
        _commit_chapter(store, ch)
        NovelGitRepo(store.root).commit(f"repair: auto-repair Ch {ch.number}")
    return res


@router.post("/novels/{novel_id}/ai/patch/{chapter_id}/{pin_id}")
async def ai_patch_pin(novel_id: str, chapter_id: str, pin_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    pins = store.load_review_pins()
    pin = next((p for p in pins if p.id == pin_id and p.chapter_id == chapter_id), None)
    if not pin:
        raise HTTPException(status_code=404, detail="Pin not found")
    try:
        res = await delta_patch_pin(store, ch, pin.selected_text, pin.instruction)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    pin.before_patch = pin.selected_text
    pin.after_patch = res["patched"]
    pin.learned_rule = res["learned_rule"]
    pin.status = "patched"
    store.save_review_pins(pins)
    return {"pin": pin.model_dump(mode="json"), "cost_usd": res["cost_usd"]}


class SparkBody(BaseModel):
    selected_text: str
    action: str


@router.post("/novels/{novel_id}/ai/spark/{chapter_id}")
async def ai_spark(novel_id: str, chapter_id: str, body: SparkBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    try:
        return await run_spark_action(store, ch, body.selected_text, body.action)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class RehearsalBody(BaseModel):
    character_ids: list[str]
    prompt: str


@router.post("/novels/{novel_id}/ai/rehearsal/{chapter_id}")
async def ai_rehearsal(novel_id: str, chapter_id: str, body: RehearsalBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    try:
        return await run_rehearsal(store, ch, body.character_ids, body.prompt)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class SubtextBody(BaseModel):
    scene_goal: str


@router.post("/novels/{novel_id}/ai/subtext/{chapter_id}")
async def ai_subtext(novel_id: str, chapter_id: str, body: SubtextBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    try:
        return await run_subtext_primer(store, ch, body.scene_goal)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class CriticBody(BaseModel):
    persona: str = "beta_reader"


@router.post("/novels/{novel_id}/ai/critic/{chapter_id}")
async def ai_critic(novel_id: str, chapter_id: str, body: CriticBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    try:
        return await run_critic_pass(store, ch, prose, persona=body.persona)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class EditorialBody(BaseModel):
    pass_type: str = "line_edit"


@router.post("/novels/{novel_id}/ai/editorial/{chapter_id}")
async def ai_editorial(novel_id: str, chapter_id: str, body: EditorialBody) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    try:
        return await run_editorial_pass(store, ch, prose, pass_type=body.pass_type)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/novels/{novel_id}/ai/state-extract/{chapter_id}")
async def ai_state_extract(novel_id: str, chapter_id: str) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    prose = store.load_chapter_prose(chapter_id)
    try:
        return await extract_state_deltas(store, ch, prose)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class StateApplyBody(BaseModel):
    deltas: list[dict[str, Any]] = []
    new_facts: list[dict[str, Any]] = []


@router.post("/novels/{novel_id}/ai/state-apply/{chapter_id}")
async def ai_state_apply(novel_id: str, chapter_id: str, body: StateApplyBody) -> dict[str, Any]:
    """Applies proposed post-approval state deltas and re-runs deterministic regression tests."""
    from app.models.schemas import KnowledgeFact

    store = _resolve_novel_store(novel_id)
    sb, ch = _get_chapter(store, chapter_id)

    deltas = store.load_progress_deltas()
    added_deltas = 0
    for d in body.deltas:
        cid = d.get("character_id")
        if not cid:
            continue
        deltas.append(
            ProgressDelta(
                character_id=cid,
                chapter_number=ch.number,
                story_day=ch.story_day,
                summary=str(d.get("summary", f"State update from Ch {ch.number}")),
                rank_change=d.get("rank_change"),
                rank_numeric_delta=int(d.get("rank_numeric_delta", 0) or 0),
                rank_reason=str(d.get("rank_reason", "")),
                skills_unlocked=list(d.get("skills_unlocked", []) or []),
                resource_deltas=dict(d.get("resource_deltas", {}) or {}),
                fatigue_delta=float(d.get("fatigue_delta", 0.0) or 0.0),
                status_change=d.get("status_change"),
            )
        )
        added_deltas += 1
    if added_deltas:
        store.save_progress_deltas(deltas)

    chars = store.load_characters()
    added_facts = 0
    char_map = {c.id: c for c in chars}
    for nf in body.new_facts:
        cid = nf.get("character_id")
        fact_text = str(nf.get("fact", "")).strip()
        if cid in char_map and fact_text:
            truth = nf.get("truth_status", "true")
            if truth not in ("true", "rumor", "lie", "belief"):
                truth = "true"
            char_map[cid].knowledge.append(
                KnowledgeFact(
                    fact=fact_text,
                    keywords=list(nf.get("keywords", []) or []),
                    truth_status=truth,
                    learned_in_chapter=ch.number,
                    source=f"Chapter {ch.number}",
                )
            )
            added_facts += 1
    if added_facts:
        store.save_characters(chars)

    issues = run_regression_tests(store, only_chapter_id=chapter_id)
    ch.regression_issues = len(issues)
    ch.regression_status = "fail" if any(i.severity == "error" for i in issues) else ("warn" if issues else "pass")
    store.save_storyboard(sb)
    IndexStore(store.root).rebuild(store)
    NovelGitRepo(store.root).commit(f"state: apply Ch {ch.number} deltas (+{added_deltas}d, +{added_facts}f)")
    return {
        "ok": True,
        "added_deltas": added_deltas,
        "added_facts": added_facts,
        "regression_status": ch.regression_status,
        "regression_issues": [i.model_dump(mode="json") for i in issues],
    }


@router.post("/novels/{novel_id}/ai/draft-stream/{chapter_id}")
async def ai_draft_stream(novel_id: str, chapter_id: str, body: DraftBody) -> StreamingResponse:
    """SSE endpoint emitting progress events for drafting + deterministic checks."""
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)

    async def event_gen():
        def sse(event: str, data: dict[str, Any]) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        yield sse("status", {"stage": "compiling_context", "message": f"Compiling triggered context for Ch {ch.number}..."})
        await ensure_summaries(store, ch)
        pkt = compile_context(store, ch, token_budget=body.token_budget)
        yield sse("context", {"total_tokens": pkt.total_tokens, "cacheable_tokens": pkt.cacheable_tokens, "hash": pkt.cacheable_prefix_hash})
        yield sse("status", {"stage": "drafting", "message": "Drafting prose with Primary Writer..."})
        try:
            res = await draft_chapter(store, ch, extra_direction=body.extra_direction, token_budget=body.token_budget)
        except Exception as exc:
            yield sse("error", {"detail": str(exc)})
            return
        cur = store.load_chapter_prose(chapter_id)
        if cur.strip():
            SnapshotStore(store.root).create(chapter_id, cur, label="Before AI draft")
        _, fresh = _get_chapter(store, chapter_id)
        fresh.word_count = store.save_chapter_prose(chapter_id, res["prose"], fresh)
        _commit_chapter(store, fresh)
        ch.word_count = fresh.word_count
        NovelGitRepo(store.root).commit(f"draft: streamed AI draft Ch {ch.number} ({ch.word_count}w)")
        issues = run_regression_tests(store, only_chapter_id=chapter_id)
        style = store.load_style_sheet()
        ai_tells = detect_ai_tells(res["prose"], style.banned_cliches, style.max_em_dashes_per_1000_words)
        yield sse(
            "done",
            {
                "prose": res["prose"],
                "word_count": ch.word_count,
                "cost_usd": res["cost_usd"],
                "model": res["model"],
                "ai_tell_score": ai_tells["score"],
                "regression_issues": len(issues),
            },
        )

    return StreamingResponse(event_gen(), media_type="text/event-stream")


class PipelineBody(BaseModel):
    extra_direction: str = ""
    token_budget: int = 6000
    include_subtext: bool = True
    max_repair_passes: int = 2
    run_critic: bool = True
    critic_persona: str = "beta_reader"
    target_words: int | None = None
    plan_beats: bool = True
    # Costs one more full-chapter call, so the Director opts in.
    revise: bool = False


@router.post("/novels/{novel_id}/ai/pipeline/{chapter_id}")
async def ai_full_pipeline(novel_id: str, chapter_id: str, body: PipelineBody) -> dict[str, Any]:
    """Full Tolstoy multi-agent harness: Subtext -> Draft -> Deterministic Checks -> Auto-Repair Loop -> Critic."""
    store = _resolve_novel_store(novel_id)
    _, ch = _get_chapter(store, chapter_id)
    memory_cost = await ensure_summaries(store, ch)
    _, ch = _get_chapter(store, chapter_id)
    NovelGitRepo(store.root).commit(f"chore: safety save before harness pipeline Ch {ch.number}")

    trace: list[dict[str, Any]] = []
    total_cost = memory_cost
    subtext_card = ""
    if memory_cost:
        trace.append({"stage": "story_memory", "status": "ok", "cost_usd": memory_cost})

    # 1. Subtext primer
    if body.include_subtext:
        try:
            sp = await run_subtext_primer(store, ch, ch.brief or body.extra_direction or "Advance scene stakes")
            subtext_card = sp["card"]
            total_cost += float(sp.get("cost_usd", 0.0))
            trace.append({"stage": "subtext_primer", "status": "ok", "cost_usd": sp.get("cost_usd", 0.0)})
        except Exception as exc:
            trace.append({"stage": "subtext_primer", "status": "skipped", "detail": str(exc)})

    # 1b. Expand a bare brief into scene cards
    target = body.target_words or store.load_metadata().target_chapter_words
    beats: list[SceneCard] = []
    if body.plan_beats and not ch.scenes and ch.brief.strip():
        try:
            beats, beat_cost = await plan_beats(store, ch, target)
            total_cost += beat_cost
            trace.append({"stage": "beat_plan", "status": "ok" if beats else "unusable reply", "cost_usd": beat_cost})
        except Exception as exc:  # noqa: BLE001
            trace.append({"stage": "beat_plan", "status": "skipped", "detail": str(exc)})

    # 2. Primary Writer draft
    combined_dir = body.extra_direction
    if subtext_card:
        combined_dir = f"SUBTEXT PRIMER:\n{subtext_card}\n\n{combined_dir}".strip()
    try:
        draft_res = await draft_chapter(
            store,
            ch,
            extra_direction=combined_dir,
            token_budget=body.token_budget,
            target_words=target,
            scenes=beats or None,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    prose = draft_res["prose"]
    total_cost += float(draft_res.get("cost_usd", 0.0))
    trace.append(
        {
            "stage": "draft",
            "status": "cut off at token limit" if draft_res.get("truncated") else "ok",
            "model": draft_res.get("model", ""),
            "context_tokens": draft_res.get("context_tokens", 0),
            "cacheable_tokens": draft_res.get("cacheable_tokens", 0),
            "cost_usd": draft_res.get("cost_usd", 0.0),
        }
    )

    # Reload: the Director may have edited the card while the model was writing.
    _, ch = _get_chapter(store, chapter_id)
    if beats and not ch.scenes:
        ch.scenes = beats

    cur = store.load_chapter_prose(chapter_id)
    if cur.strip():
        SnapshotStore(store.root).create(chapter_id, cur, label="Before harness pipeline")
    ch.word_count = store.save_chapter_prose(chapter_id, prose, ch)

    # 3. Deterministic check + Auto-Repair loop
    style = store.load_style_sheet()
    repair_passes_run = 0
    for p_idx in range(max(0, min(body.max_repair_passes, 3))):
        reg_issues = run_regression_tests(store, only_chapter_id=chapter_id)
        ai_res = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
        if not reg_issues and ai_res["score"] < 20:
            trace.append({"stage": f"check_pass_{p_idx + 1}", "status": "pass", "ai_tell_score": ai_res["score"], "regression_issues": 0})
            break
        try:
            rep = await auto_repair_chapter(store, ch, prose)
        except Exception as exc:  # noqa: BLE001
            trace.append({"stage": f"auto_repair_{p_idx + 1}", "status": "skipped", "detail": str(exc)})
            break
        if not rep.get("repaired"):
            total_cost += float(rep.get("cost_usd", 0.0))
            trace.append({"stage": f"auto_repair_{p_idx + 1}", "status": rep.get("reason", "rejected"), "cost_usd": rep.get("cost_usd", 0.0)})
            break
        prose = rep["prose"]
        repair_passes_run += 1
        total_cost += float(rep.get("cost_usd", 0.0))
        ch.word_count = store.save_chapter_prose(chapter_id, prose, ch)
        trace.append({"stage": f"auto_repair_{p_idx + 1}", "status": "repaired", "issues_addressed": rep.get("issues_addressed", 0), "cost_usd": rep.get("cost_usd", 0.0)})

    # 4. Optional critic critique
    critique = ""
    if body.run_critic:
        try:
            cr = await run_critic_pass(store, ch, prose, persona=body.critic_persona)
            critique = cr["critique"]
            total_cost += float(cr.get("cost_usd", 0.0))
            trace.append({"stage": "critic", "persona": body.critic_persona, "status": "ok", "cost_usd": cr.get("cost_usd", 0.0)})
        except Exception as exc:
            trace.append({"stage": "critic", "status": "skipped", "detail": str(exc)})

    # 5. Optional revision against the critique
    if body.revise and critique:
        try:
            rev = await revise_chapter(store, ch, prose, critique)
            total_cost += float(rev.get("cost_usd", 0.0))
            if rev["repaired"]:
                SnapshotStore(store.root).create(chapter_id, prose, label="Before revision")
                prose = rev["prose"]
                ch.word_count = store.save_chapter_prose(chapter_id, prose, ch)
            trace.append({"stage": "revision", "status": "ok" if rev["repaired"] else rev["reason"], "cost_usd": rev.get("cost_usd", 0.0)})
        except Exception as exc:  # noqa: BLE001
            trace.append({"stage": "revision", "status": "skipped", "detail": str(exc)})

    final_reg = run_regression_tests(store, only_chapter_id=chapter_id)
    final_ai = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
    final_plugin = run_plugin_linters(prose)
    ch.ai_tell_score = final_ai["score"]
    ch.regression_issues = len(final_reg)
    ch.regression_status = "fail" if any(i.severity == "error" for i in final_reg) else ("warn" if final_reg else "pass")
    _commit_chapter(store, ch)

    SnapshotStore(store.root).create(chapter_id, prose, label=f"Harness pipeline ({repair_passes_run} repairs)")
    NovelGitRepo(store.root).commit(f"pipeline: Ch {ch.number} ({ch.word_count}w, {repair_passes_run} repairs)")
    IndexStore(store.root).rebuild(store)

    return {
        "prose": prose,
        "word_count": ch.word_count,
        "subtext_card": subtext_card,
        "critique": critique,
        "repair_passes_run": repair_passes_run,
        "ai_tells": final_ai,
        "regression_issues": [i.model_dump(mode="json") for i in final_reg],
        "regression_status": ch.regression_status,
        "plugin_findings": final_plugin,
        "total_cost_usd": round(total_cost, 6),
        "trace": trace,
    }


def _parse_chat_reply(raw: str, has_manuscript: bool) -> tuple[str, str | None]:
    """Splits the co-author's JSON into (note, new manuscript or None).

    A reply that is not the agreed JSON never replaces existing prose: it is as likely
    to be an answer to a question as a chapter.
    """
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            # Small models put real newlines inside JSON strings; strict=False accepts them.
            parsed = json.loads(raw[start : end + 1], strict=False)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and "reply" in parsed:
            reply = str(parsed.get("reply") or "").strip() or "Updated the manuscript."
            draft = parsed.get("draft")
            return reply, draft.strip() if isinstance(draft, str) and draft.strip() else None
    if not has_manuscript and len(raw.split()) > 150 and not raw.startswith(("{", "```")):
        return "I drafted that directly into the manuscript on the right.", raw
    return raw, None


class ChapterChatBody(BaseModel):
    message: str
    history: list[dict[str, str]] = []
    prose: str = ""
    token_budget: int = 6000


@router.post("/novels/{novel_id}/ai/chat/{chapter_id}")
async def ai_chapter_chat(novel_id: str, chapter_id: str, body: ChapterChatBody) -> dict[str, Any]:
    """Conversational Director Chat that collaborates and writes/revises the live chapter prose."""
    from app.ai.router import generate_with_role

    store = _resolve_novel_store(novel_id)
    await ensure_summaries(store, _get_chapter(store, chapter_id)[1])
    _, ch = _get_chapter(store, chapter_id)
    pkt = compile_context(store, ch, token_budget=body.token_budget)
    current_prose = body.prose if body.prose else store.load_chapter_prose(chapter_id)

    sys_prompt = (
        "You are Tolstoy's AI Co-Author collaborating live with the Director on the current chapter.\n"
        "The Director chats with you on the left; the live manuscript is on the right.\n"
        "Whenever the Director asks to write, continue, draft, rewrite, polish, or edit prose, "
        "return strict JSON: {\"reply\": \"brief note to Director\", \"draft\": \"full updated chapter prose\"}.\n"
        "If they are ONLY brainstorming or asking a question (no prose edit requested), "
        "return strict JSON: {\"reply\": \"helpful answer\", \"draft\": null}.\n"
        "Avoid AI clichés ('It wasn't X, it was Y', delve, tapestry, testament, beacon).\n\n"
        f"{pkt.cacheable_prefix}"
    )
    hist_text = "\n".join(
        f"{h.get('role', 'user').upper()}: {h.get('text', '')}" for h in body.history[-6:]
    )
    user_prompt = (
        f"{pkt.dynamic_context}\n\n"
        f"CHAPTER {ch.number}: {ch.title}\nBrief: {ch.brief}\n\n"
        f"CURRENT MANUSCRIPT:\n{current_prose or '[Empty page — ready for first draft]'}\n\n"
        + (f"RECENT CHAT:\n{hist_text}\n\n" if hist_text else "")
        + f"DIRECTOR: {body.message}"
    )
    try:
        res = await generate_with_role(
            "writer",
            sys_prompt,
            user_prompt,
            novel_id=novel_id,
            chapter_id=chapter_id,
            cached_tokens=pkt.cacheable_tokens,
            # The reply carries the whole chapter back, so size it to the chapter.
            max_tokens=tokens_for_words(len(current_prose.split()) + store.load_metadata().target_chapter_words),
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    reply, new_draft = _parse_chat_reply(res["text"].strip(), has_manuscript=bool(current_prose.strip()))
    if res.get("truncated") and new_draft is not None:
        reply = "The model ran out of room, so I left your manuscript unchanged. Ask for one section at a time."
        new_draft = None

    if new_draft is not None:
        if current_prose.strip():
            SnapshotStore(store.root).create(chapter_id, current_prose, label="Before AI chat edit")
        ch.word_count = store.save_chapter_prose(chapter_id, new_draft, ch)
        _commit_chapter(store, ch)
        NovelGitRepo(store.root).commit(f"chat: AI draft Ch {ch.number} ({ch.word_count}w)")

    return {
        "reply": reply,
        "draft": new_draft,
        "word_count": ch.word_count,
        "model": res["model"],
        "cost_usd": res["cost_usd"],
    }


# ---------------------------------------------------------------------------
# Plugin Ecosystem
# ---------------------------------------------------------------------------


@router.get("/plugins")
async def api_list_plugins() -> list[dict[str, Any]]:
    return [p.model_dump(mode="json") for p in list_plugins()]


@router.post("/plugins")
async def api_install_plugin(manifest: PluginManifest) -> dict[str, Any]:
    try:
        return install_plugin(manifest).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class PluginToggleBody(BaseModel):
    enabled: bool


@router.put("/plugins/{plugin_id}/toggle")
async def api_toggle_plugin(plugin_id: str, body: PluginToggleBody) -> dict[str, Any]:
    rec = set_plugin_enabled(plugin_id, body.enabled)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found")
    return rec.model_dump(mode="json")


@router.delete("/plugins/{plugin_id}")
async def api_uninstall_plugin(plugin_id: str) -> dict[str, Any]:
    ok = uninstall_plugin(plugin_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"User plugin '{plugin_id}' not found")
    return {"ok": True, "uninstalled": plugin_id}


@router.post("/plugins/lint")
async def api_plugin_lint(body: LintBody) -> list[dict[str, Any]]:
    return run_plugin_linters(body.text)


@router.get("/plugins/spark-actions")
async def api_plugin_spark_actions() -> list[dict[str, str]]:
    return get_plugin_spark_actions()
