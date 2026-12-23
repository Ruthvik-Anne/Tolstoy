from __future__ import annotations

import difflib
from pathlib import Path

from app.models.schemas import ChapterSnapshot, utc_now_iso
from app.storage.fs_store import atomic_write_json, atomic_write_text, count_words, read_json


class SnapshotStore:
    """Immutable chapter snapshots with unified diff and restore."""

    def __init__(self, novel_root: Path) -> None:
        self.snap_dir = novel_root.expanduser().resolve() / "chapters" / "snapshots"
        self.snap_dir.mkdir(parents=True, exist_ok=True)

    def _chapter_dir(self, chapter_id: str) -> Path:
        safe = "".join(c for c in chapter_id if c.isalnum() or c in ("_", "-"))
        d = self.snap_dir / safe
        d.mkdir(parents=True, exist_ok=True)
        return d

    def create(self, chapter_id: str, prose: str, label: str = "Snapshot") -> ChapterSnapshot:
        cdir = self._chapter_dir(chapter_id)
        existing = self.list_for_chapter(chapter_id)
        snap_num = len(existing) + 1
        snap_id = f"snap_{snap_num:04d}"
        snap = ChapterSnapshot(
            id=snap_id,
            chapter_id=chapter_id,
            label=label,
            word_count=count_words(prose),
            created_at=utc_now_iso(),
        )
        atomic_write_text(cdir / f"{snap_id}.md", prose)
        atomic_write_json(cdir / f"{snap_id}.json", snap.model_dump(mode="json"))
        return snap

    def list_for_chapter(self, chapter_id: str) -> list[ChapterSnapshot]:
        cdir = self._chapter_dir(chapter_id)
        snaps: list[ChapterSnapshot] = []
        for meta in sorted(cdir.glob("snap_*.json"), reverse=True):
            data = read_json(meta)
            if data:
                snaps.append(ChapterSnapshot.model_validate(data))
        return snaps

    def load_prose(self, chapter_id: str, snap_id: str) -> str:
        safe_snap = "".join(c for c in snap_id if c.isalnum() or c in ("_", "-"))
        if not safe_snap or safe_snap != snap_id:
            raise FileNotFoundError(f"Invalid snapshot id: {snap_id}")
        cdir = self._chapter_dir(chapter_id).resolve()
        path = (cdir / f"{safe_snap}.md").resolve()
        if path.parent != cdir or not path.exists():
            raise FileNotFoundError(f"Snapshot {snap_id} not found")
        return path.read_text(encoding="utf-8")

    @staticmethod
    def unified_diff(before: str, after: str, from_label: str = "before", to_label: str = "after") -> str:
        lines = difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=from_label,
            tofile=to_label,
            lineterm="\n",
        )
        return "".join(lines)
