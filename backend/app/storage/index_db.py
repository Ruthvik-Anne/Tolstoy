from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.storage.fs_store import NovelFileStore


class IndexStore:
    """Strictly rebuildable SQLite (WAL + FTS5) search index and temporal edge store."""

    def __init__(self, novel_root: Path) -> None:
        self.root = novel_root.expanduser().resolve()
        self.db_dir = self.root / ".tolstoy"
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.db_dir / "index.db"
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS search_docs USING fts5(
                    doc_type,
                    doc_id,
                    title,
                    body,
                    chapter_number UNINDEXED
                );

                CREATE TABLE IF NOT EXISTS temporal_edges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    edge_type TEXT NOT NULL,
                    from_id TEXT NOT NULL,
                    to_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    valid_from_ch INTEGER DEFAULT 1,
                    valid_to_ch INTEGER,
                    metadata TEXT DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_edges_from ON temporal_edges(from_id);
                CREATE INDEX IF NOT EXISTS idx_edges_to ON temporal_edges(to_id);
                """
            )

    def rebuild(self, store: NovelFileStore) -> dict[str, int]:
        with self._connect() as conn:
            conn.execute("DELETE FROM search_docs;")
            conn.execute("DELETE FROM temporal_edges;")

            sb = store.load_storyboard()
            counts = {"chapters": 0, "characters": 0, "world": 0, "notes": 0, "edges": 0}

            for ch in sb.chapters:
                prose = store.load_chapter_prose(ch.id)
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("chapter", ch.id, f"Ch {ch.number}: {ch.title}", f"{ch.brief}\n{prose}", ch.number),
                )
                counts["chapters"] += 1

            for char in store.load_characters():
                body = " ".join(
                    [char.summary, char.ghost, char.wound, char.lie, char.truth, char.want, char.need]
                    + char.aliases
                    + [k.fact for k in char.knowledge]
                )
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("character", char.id, char.name, body, 0),
                )
                counts["characters"] += 1
                for rel in char.relationships:
                    conn.execute(
                        "INSERT INTO temporal_edges (edge_type, from_id, to_id, relation, valid_from_ch, metadata) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        ("relationship", char.id, rel.target_character_id, rel.label, rel.since_chapter, rel.notes),
                    )
                    counts["edges"] += 1

            world = store.load_world()
            for loc in world.locations:
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("location", loc.id, loc.name, f"{loc.region} {loc.climate} {loc.description}", 0),
                )
                counts["world"] += 1
            for fac in world.factions:
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("faction", fac.id, fac.name, f"{fac.agenda} {fac.territory}", 0),
                )
                counts["world"] += 1
            for rule in world.rules:
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("rule", rule.id, rule.title, rule.description, 0),
                )
                counts["world"] += 1
            for edge in world.edges:
                conn.execute(
                    "INSERT INTO temporal_edges (edge_type, from_id, to_id, relation, valid_from_ch, metadata) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    ("travel", edge.from_location_id, edge.to_location_id, edge.travel_mode, 1, str(edge.travel_days)),
                )
                counts["edges"] += 1

            timeline = store.load_timeline()
            for ce in timeline.causal_edges:
                conn.execute(
                    "INSERT INTO temporal_edges (edge_type, from_id, to_id, relation, valid_from_ch, metadata) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    ("causal", ce.from_event_id, ce.to_event_id, ce.relation, 1, ce.notes),
                )
                counts["edges"] += 1

            for note in store.load_notes():
                conn.execute(
                    "INSERT INTO search_docs (doc_type, doc_id, title, body, chapter_number) VALUES (?, ?, ?, ?, ?)",
                    ("note", note.id, note.title, note.content, 0),
                )
                counts["notes"] += 1

        return counts

    def search(self, query: str, limit: int = 25) -> list[dict[str, Any]]:
        cleaned = " ".join(tok for tok in query.replace('"', "").split() if tok)
        if not cleaned:
            return []
        fts_query = " OR ".join(f'"{tok}"*' for tok in cleaned.split())
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT doc_type, doc_id, title, chapter_number,
                       snippet(search_docs, 3, '[[', ']]', '...', 18) AS snippet
                FROM search_docs
                WHERE search_docs MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
            return [dict(r) for r in rows]
