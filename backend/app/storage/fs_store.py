from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from app.models.schemas import (
    ChapterCard,
    Character,
    DpoPair,
    NoteItem,
    NovelMetadata,
    NpcGroup,
    PlotData,
    PowerSystem,
    ProgressDelta,
    RegressionTest,
    ReleaseConfig,
    ReviewPin,
    Storyboard,
    StyleSheet,
    TimelineData,
    WorldData,
    utc_now_iso,
)

T = TypeVar("T", bound=BaseModel)

NOVEL_SUBDIRS = [
    "storyboard",
    "chapters",
    "chapters/snapshots",
    "branches",
    "reviews",
    "characters",
    "progress",
    "world",
    "systems",
    "plot",
    "timeline",
    "tests",
    "style",
    "release",
    "notes",
]


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    atomic_write_text(path, payload)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def count_words(text: str) -> int:
    return len(text.split()) if text.strip() else 0


class NovelFileStore:
    """Atomic plain-file storage for a single portable Tolstoy novel folder."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()

    def exists(self) -> bool:
        return (self.root / "novel.json").exists()

    def initialize(self, metadata: NovelMetadata) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for sub in NOVEL_SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)

        self.save_metadata(metadata)
        if not (self.root / "storyboard" / "storyboard.json").exists():
            self.save_storyboard(Storyboard())
        if not (self.root / "characters" / "characters.json").exists():
            self.save_characters([])
        if not (self.root / "progress" / "deltas.json").exists():
            self.save_progress_deltas([])
        if not (self.root / "systems" / "systems.json").exists():
            self.save_power_systems([])
        if not (self.root / "world" / "world.json").exists():
            self.save_world(WorldData())
        if not (self.root / "plot" / "plot.json").exists():
            self.save_plot(PlotData())
        if not (self.root / "timeline" / "timeline.json").exists():
            self.save_timeline(TimelineData())
        if not (self.root / "tests" / "tests.json").exists():
            self.save_regression_tests(self._default_regression_tests())
        if not (self.root / "style" / "style_sheet.json").exists():
            self.save_style_sheet(StyleSheet())
        if not (self.root / "release" / "release.json").exists():
            self.save_release_config(ReleaseConfig())
        if not (self.root / "notes" / "notes.json").exists():
            self.save_notes([])
        if not (self.root / "reviews" / "pins.json").exists():
            self.save_review_pins([])
        if not (self.root / "reviews" / "dpo_pairs.json").exists():
            self.save_dpo_pairs([])

    @staticmethod
    def _default_regression_tests() -> list[RegressionTest]:
        return [
            RegressionTest(
                id="builtin_life",
                name="Dead/Absent Character Continuity",
                category="life",
                description="Flags characters marked dead, unconscious, or missing who appear active in a later chapter.",
                rule_type="builtin",
                severity="error",
            ),
            RegressionTest(
                id="builtin_knowledge",
                name="Knowledge Leak Check",
                category="knowledge",
                description="Flags characters referencing secrets learned in a later chapter.",
                rule_type="builtin",
                severity="error",
            ),
            RegressionTest(
                id="builtin_unlock",
                name="Skill Unlock Continuity",
                category="unlock",
                description="Flags skills used before their recorded unlock chapter.",
                rule_type="builtin",
                severity="error",
            ),
            RegressionTest(
                id="builtin_rank",
                name="Rank Regression Check",
                category="rank",
                description="Flags silent rank drops without an explicit reason or sealing event.",
                rule_type="builtin",
                severity="warning",
            ),
            RegressionTest(
                id="builtin_travel",
                name="Travel Time Feasibility",
                category="travel",
                description="Checks travel between locations against timeline day gaps and location graph distances.",
                rule_type="builtin",
                severity="error",
            ),
            RegressionTest(
                id="builtin_inventory",
                name="Resource / Inventory Overdraft",
                category="inventory",
                description="Flags negative resource balances across progress deltas.",
                rule_type="builtin",
                severity="warning",
            ),
            RegressionTest(
                id="builtin_mice",
                name="MICE Nesting Order",
                category="mice",
                description="Checks that Milieu/Inquiry/Character/Event threads close in proper LIFO nesting order.",
                rule_type="builtin",
                severity="warning",
            ),
            RegressionTest(
                id="builtin_trait",
                name="Physical Trait Drift",
                category="trait",
                description="Flags conflicting eye/hair color descriptions near a character's name.",
                rule_type="builtin",
                severity="warning",
            ),
        ]

    # --- Metadata ---
    def load_metadata(self) -> NovelMetadata:
        return NovelMetadata.model_validate(read_json(self.root / "novel.json", {}))

    def save_metadata(self, meta: NovelMetadata) -> NovelMetadata:
        meta.updated_at = utc_now_iso()
        atomic_write_json(self.root / "novel.json", meta.model_dump(mode="json"))
        return meta

    # --- Storyboard ---
    def load_storyboard(self) -> Storyboard:
        raw = read_json(self.root / "storyboard" / "storyboard.json", {})
        return Storyboard.model_validate(raw)

    def save_storyboard(self, sb: Storyboard) -> Storyboard:
        atomic_write_json(self.root / "storyboard" / "storyboard.json", sb.model_dump(mode="json"))
        return sb

    # --- Chapter Prose ---
    def chapter_path(self, chapter_id: str) -> Path:
        safe = "".join(c for c in chapter_id if c.isalnum() or c in ("_", "-"))
        return self.root / "chapters" / f"{safe}.md"

    def load_chapter_prose(self, chapter_id: str) -> str:
        path = self.chapter_path(chapter_id)
        if not path.exists():
            return ""
        raw = path.read_text(encoding="utf-8")
        # Strip optional YAML-like frontmatter delimited by ---
        if raw.startswith("---\n"):
            parts = raw.split("\n---\n", 1)
            if len(parts) == 2:
                return parts[1]
        return raw

    def save_chapter_prose(self, chapter_id: str, prose: str, chapter: ChapterCard | None = None) -> int:
        path = self.chapter_path(chapter_id)
        # Keep a single rolling backup if file exists
        if path.exists():
            bak = path.with_suffix(".md.bak")
            shutil.copy2(path, bak)
        header = ""
        if chapter is not None:
            header = (
                "---\n"
                f"id: {chapter.id}\n"
                f"number: {chapter.number}\n"
                f"title: {chapter.title}\n"
                f"status: {chapter.status.value}\n"
                f"updated_at: {utc_now_iso()}\n"
                "---\n"
            )
        atomic_write_text(path, header + prose)
        return count_words(prose)

    # --- Modules ---
    def _load_list(self, rel: str, model: type[T]) -> list[T]:
        raw = read_json(self.root / rel, [])
        return [model.model_validate(item) for item in raw]

    def _save_list(self, rel: str, items: list[T]) -> list[T]:
        atomic_write_json(self.root / rel, [item.model_dump(mode="json") for item in items])
        return items

    def load_characters(self) -> list[Character]:
        return self._load_list("characters/characters.json", Character)

    def save_characters(self, chars: list[Character]) -> list[Character]:
        return self._save_list("characters/characters.json", chars)

    def load_npc_groups(self) -> list[NpcGroup]:
        return self._load_list("characters/npc_groups.json", NpcGroup)

    def save_npc_groups(self, groups: list[NpcGroup]) -> list[NpcGroup]:
        return self._save_list("characters/npc_groups.json", groups)

    def load_progress_deltas(self) -> list[ProgressDelta]:
        return self._load_list("progress/deltas.json", ProgressDelta)

    def save_progress_deltas(self, deltas: list[ProgressDelta]) -> list[ProgressDelta]:
        return self._save_list("progress/deltas.json", deltas)

    def load_power_systems(self) -> list[PowerSystem]:
        return self._load_list("systems/systems.json", PowerSystem)

    def save_power_systems(self, systems: list[PowerSystem]) -> list[PowerSystem]:
        return self._save_list("systems/systems.json", systems)

    def load_world(self) -> WorldData:
        return WorldData.model_validate(read_json(self.root / "world" / "world.json", {}))

    def save_world(self, world: WorldData) -> WorldData:
        atomic_write_json(self.root / "world" / "world.json", world.model_dump(mode="json"))
        return world

    def load_plot(self) -> PlotData:
        return PlotData.model_validate(read_json(self.root / "plot" / "plot.json", {}))

    def save_plot(self, plot: PlotData) -> PlotData:
        atomic_write_json(self.root / "plot" / "plot.json", plot.model_dump(mode="json"))
        return plot

    def load_timeline(self) -> TimelineData:
        return TimelineData.model_validate(read_json(self.root / "timeline" / "timeline.json", {}))

    def save_timeline(self, timeline: TimelineData) -> TimelineData:
        atomic_write_json(self.root / "timeline" / "timeline.json", timeline.model_dump(mode="json"))
        return timeline

    def load_regression_tests(self) -> list[RegressionTest]:
        return self._load_list("tests/tests.json", RegressionTest)

    def save_regression_tests(self, tests: list[RegressionTest]) -> list[RegressionTest]:
        return self._save_list("tests/tests.json", tests)

    def load_style_sheet(self) -> StyleSheet:
        return StyleSheet.model_validate(read_json(self.root / "style" / "style_sheet.json", {}))

    def save_style_sheet(self, style: StyleSheet) -> StyleSheet:
        atomic_write_json(self.root / "style" / "style_sheet.json", style.model_dump(mode="json"))
        return style

    def load_release_config(self) -> ReleaseConfig:
        return ReleaseConfig.model_validate(read_json(self.root / "release" / "release.json", {}))

    def save_release_config(self, cfg: ReleaseConfig) -> ReleaseConfig:
        atomic_write_json(self.root / "release" / "release.json", cfg.model_dump(mode="json"))
        return cfg

    def load_notes(self) -> list[NoteItem]:
        return self._load_list("notes/notes.json", NoteItem)

    def save_notes(self, notes: list[NoteItem]) -> list[NoteItem]:
        return self._save_list("notes/notes.json", notes)

    def load_review_pins(self) -> list[ReviewPin]:
        return self._load_list("reviews/pins.json", ReviewPin)

    def save_review_pins(self, pins: list[ReviewPin]) -> list[ReviewPin]:
        return self._save_list("reviews/pins.json", pins)

    def load_dpo_pairs(self) -> list[DpoPair]:
        return self._load_list("reviews/dpo_pairs.json", DpoPair)

    def save_dpo_pairs(self, pairs: list[DpoPair]) -> list[DpoPair]:
        return self._save_list("reviews/dpo_pairs.json", pairs)

    def load_all_chapters_prose(self) -> dict[str, str]:
        sb = self.load_storyboard()
        return {ch.id: self.load_chapter_prose(ch.id) for ch in sb.chapters}
