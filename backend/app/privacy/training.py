"""Opt-in collection of the writer's own prose for training a writing model.

Rules this module enforces:
- Off by default. Consent is given per novel and needs an adult to confirm it.
- Only paragraphs saved by hand after consent are considered.
- Every model output is fingerprinted when it is produced. A paragraph that contains model
  text is left out. A rewrite of a draft keeps the draft only if it came from a local model
  whose license allows training on its output (ALLOWED_LOCAL_FAMILIES). Rewrites of any
  other model's draft are left out entirely, both halves.
- Text that already existed when consent was given is never collected.
- Nothing is uploaded. Records stay in the Tolstoy home folder until the user exports them.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.config import get_tolstoy_home

CONSENT_VERSION = 1
CONSENT_TEXT = (
    "I am 18 or older. I want to contribute my writing to train a writing model. I own 100% of "
    "my stories. My stories as written are never sold or published. Models trained on your "
    "writing may be sold. For each novel I include, Tolstoy saves copies of paragraphs I write "
    "or rewrite from then on to a file on this computer. Nothing is uploaded: I choose whether "
    "to export that file and send it. If I send it, I give the maintainer a non-exclusive "
    "licence to use that text to train and evaluate writing models. A trained model can "
    "sometimes repeat passages it learned from. I only contribute text that is my own, not "
    "copied from other people or pasted from other AI tools. I can see, delete and stop at any "
    "time, and can ask for data not yet used in training to be deleted. Text already trained "
    "into a model cannot be pulled back out of it. I accept the Terms of Use and the privacy "
    "notice (draft, version 1)."
)
# What contributors are offered. No money, no dates.
PERKS = [
    "Priority access to new features",
    "The model weights free when a model exists, if the base model's license allows sharing them. "
    "Use them for your own writing, including work you sell. Do not sell or pass on the weights",
    "Named credit in the model card, only if you ask for it",
    "A say in which features get built first",
]
# Ollama model families whose licenses (Apache 2.0) allow training on their output.
ALLOWED_LOCAL_FAMILIES = {"gemma4", "qwen3"}
SHINGLE_WORDS = 6
MIN_PARAGRAPH_WORDS = 8
SIMILAR_ENOUGH = 0.5

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"}

_lock = threading.RLock()
_log = logging.getLogger(__name__)
_paused_in_memory = False  # covers the case where not even the marker file can be written

_SECRETS = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|hf_[A-Za-z]{30,}"
    r"|[\w.+-]+@[\w-]+\.[\w.-]+"
    r"|(?<!\w)(?:/home/|/Users/|~/)[^\s\"']+|[A-Za-z]:\\[^\s\"']+"
    r"|(?<!\w)\+?\d[\d ()-]{8,}\d)"
)


def _dir() -> Path:
    d = get_tolstoy_home() / "training"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(novel_id: str) -> str:
    return "".join(c for c in novel_id if c.isalnum() or c in "_-") or "novel"


def _consent_path(novel_id: str) -> Path:
    return _dir() / f"{_safe(novel_id)}.consent.json"


def _records_path(novel_id: str) -> Path:
    return _dir() / f"{_safe(novel_id)}.records.json"


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(_dir() / "ai_fingerprints.db", timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS g (h INTEGER, source TEXT, PRIMARY KEY (h, source))")
    return con


def _words(text: str) -> list[str]:
    return re.findall(r"[\w']+", text.lower().replace("\u2019", "'"))


def _fingerprints(text: str) -> set[int]:
    out: set[int] = set()
    sentences = re.split(r"(?<=[.!?\u2026])[\"'\u201d\u2019)]*\s+|\n+", text)
    # Whole lines too, so a paragraph of very short sentences is still recognised.
    for sentence in sentences + text.split("\n"):
        words = _words(sentence)
        if not words:
            continue
        if len(words) < SHINGLE_WORDS:
            # Very short sentences ("He ran.") are common to everyone; skip the tiny ones.
            grams = [words] if len(words) >= 4 else []
        else:
            grams = [words[i : i + SHINGLE_WORDS] for i in range(len(words) - SHINGLE_WORDS + 1)]
        for gram in grams:
            digest = hashlib.blake2b(" ".join(gram).encode(), digest_size=8).digest()
            out.add(int.from_bytes(digest, "big", signed=True))
    return out


def source_label(provider_id: str, model: str, base_url: str, kind: str) -> str:
    """'allowed:<model>' for a local open-license model, otherwise 'barred:<provider>'."""
    name, _, tag = model.lower().partition(":")
    try:
        local = urlsplit(base_url.strip()).hostname in LOCAL_HOSTS
    except ValueError:
        local = False
    if provider_id == "ollama" and kind == "ollama" and local and name in ALLOWED_LOCAL_FAMILIES and "cloud" not in tag:
        return f"allowed:{model}"
    return f"barred:{provider_id}"


def _remember(text: str, source: str) -> None:
    rows = [(h, source) for h in _fingerprints(text)]
    if not rows:
        return
    with _lock, closing(_db()) as con, con:
        con.executemany("INSERT OR IGNORE INTO g VALUES (?, ?)", rows)


def remember_ai_output(text: str, provider_id: str, model: str, base_url: str, kind: str) -> None:
    """Always on (hashes only, never sent): without it, old drafts would look hand written.

    Never raises: a reply that has been paid for must reach the writer.
    """
    global _paused_in_memory
    try:
        _remember(text, source_label(provider_id, model, base_url, kind))
    except (sqlite3.Error, OSError):
        # If a draft cannot be fingerprinted, stop collecting rather than risk mislabelling it.
        _log.exception("Could not fingerprint a model reply. Writing contribution is paused.")
        _paused_in_memory = True
        try:
            (_dir() / "fingerprints_incomplete").touch()
        except OSError:
            _log.exception("Could not write the pause marker.")


def paused() -> bool:
    return _paused_in_memory or (_dir() / "fingerprints_incomplete").exists()


def _sources(text: str) -> set[str]:
    hashes = list(_fingerprints(text))
    found: set[str] = set()
    with _lock, closing(_db()) as con:
        for i in range(0, len(hashes), 500):
            chunk = hashes[i : i + 500]
            marks = ",".join("?" * len(chunk))
            found.update(r[0] for r in con.execute(f"SELECT DISTINCT source FROM g WHERE h IN ({marks})", chunk))
    return found


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def scrub(text: str) -> str:
    return _SECRETS.sub("[removed]", text)


def _program_path() -> Path:
    return _dir() / "program.json"


def program() -> dict[str, Any]:
    """The app-wide answer to "do you want to contribute writing?". Empty until answered."""
    try:
        return json.loads(_program_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def joined() -> bool:
    state = program()
    return bool(state.get("joined")) and state.get("version") == CONSENT_VERSION


def answer_program(join: bool, credit_name: str = "") -> dict[str, Any]:
    with _lock:
        previous = program()
        state: dict[str, Any] = {"version": CONSENT_VERSION, "joined": join}
        if join:
            state["joined_on"] = previous.get("joined_on") or date.today().isoformat()
            # Quoted when claiming perks. Random, so it identifies nobody by itself.
            state["contributor_code"] = previous.get("contributor_code") or uuid.uuid4().hex[:12]
            state["credit_name"] = credit_name.strip()[:80]
            state["statement"] = CONSENT_TEXT
        else:
            for path in _dir().glob("*.consent.json"):
                path.unlink()
        _program_path().write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def consent(novel_id: str) -> dict[str, Any] | None:
    try:
        data = json.loads(_consent_path(novel_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if data.get("version") == CONSENT_VERSION else None


def records(novel_id: str) -> list[dict[str, Any]]:
    try:
        return json.loads(_records_path(novel_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _write_records(novel_id: str, items: list[dict[str, Any]]) -> None:
    tmp = _records_path(novel_id).with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _records_path(novel_id))


def grant(novel_id: str, existing_prose: list[str]) -> dict[str, Any]:
    """Store consent and mark everything already written as off limits."""
    global _paused_in_memory
    with _lock:
        if paused():
            # A draft was missed, and it could be in any novel. Every novel has to be included
            # again, which bars the text it holds by then.
            for path in _dir().glob("*.consent.json"):
                path.unlink()
        for prose in existing_prose:
            _remember(prose, "barred:before-consent")
        (_dir() / "fingerprints_incomplete").unlink(missing_ok=True)
        _paused_in_memory = False
        data = {
            "version": CONSENT_VERSION,
            "id": uuid.uuid4().hex,
            "granted_on": date.today().isoformat(),
            "statement": CONSENT_TEXT,
        }
        _consent_path(novel_id).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def revoke(novel_id: str, erase: bool = False) -> None:
    with _lock:
        _consent_path(novel_id).unlink(missing_ok=True)
        if erase:
            _records_path(novel_id).unlink(missing_ok=True)


def delete_record(novel_id: str, record_id: str) -> bool:
    with _lock:
        items = records(novel_id)
        kept = [r for r in items if r["id"] != record_id]
        _write_records(novel_id, kept)
    return len(kept) != len(items)


def _classify(paragraph: str, previous: str) -> dict[str, Any] | None:
    """Return the record for one newly saved paragraph, or None if it must not be kept."""
    if len(_words(paragraph)) < MIN_PARAGRAPH_WORDS:
        return None
    mine = _sources(paragraph)
    before = _sources(previous) if previous else set()
    if any(s.startswith("barred:") for s in mine | before):
        return None
    if before:  # a rewrite of an allowed local model's draft
        return {
            "type": "edit",
            "before": scrub(previous),
            "before_model": sorted(before)[0].removeprefix("allowed:"),
            "after": scrub(paragraph),
        }
    if mine:  # untouched text from an allowed model is not the writer's work
        return None
    return {"type": "written", "text": scrub(paragraph)}


def _revised_from(paragraph: str, removed: list[str]) -> str:
    """The paragraph this one replaced in the same save, or "" if it is new."""
    words = _words(paragraph)
    best, score = "", SIMILAR_ENOUGH
    for old in removed:
        old_words = _words(old)
        if old_words and words[: len(old_words)] == old_words:  # the writer carried on typing
            return old
        matcher = difflib.SequenceMatcher(None, old_words, words, autojunk=False)
        # The two quick ratios are cheap upper bounds on the real one.
        if matcher.real_quick_ratio() < score or matcher.quick_ratio() < score:
            continue
        ratio = matcher.ratio()
        if ratio >= score:
            best, score = old, ratio
    return best


def capture_save(novel_id: str, chapter_id: str, previous: str, current: str) -> int:
    """Called on a manual save. Returns how many records were added or updated. Never raises."""
    try:
        granted = consent(novel_id)
        if not joined() or granted is None or paused():
            return 0
        old, new = _paragraphs(previous), _paragraphs(current)
        seen, kept = set(old), set(new)
        removed = [p for p in old if p not in kept]
        changed = 0
        with _lock:
            items = records(novel_id)
            for paragraph in new:
                if paragraph in seen:
                    continue
                revised = _revised_from(paragraph, removed)
                if revised:
                    removed.remove(revised)
                record = _classify(paragraph, revised)
                if record is None:
                    continue
                # A later save of the same paragraph replaces its earlier record.
                if revised:
                    for item in items:
                        earlier = item.get("after") or item.get("text", "")
                        same_grant = item.get("consent") == granted.get("id")
                        if same_grant and item["chapter"] == chapter_id and earlier == scrub(revised):
                            if item["type"] == "edit":
                                record = {**item, "after": scrub(paragraph)}
                            items.remove(item)
                            break
                items.append(
                    {
                        **record,
                        "id": uuid.uuid4().hex,
                        "consent": granted.get("id"),
                        "chapter": chapter_id,
                        "saved_on": date.today().isoformat(),
                    }
                )
                changed += 1
            if changed:
                _write_records(novel_id, items)
        return changed
    except Exception:  # collection must never break saving a chapter
        _log.exception("Writing contribution could not record this save.")
        return 0


def export_jsonl(novel_id: str) -> str:
    granted = consent(novel_id)
    if granted is None or not joined():
        return ""
    member = program()
    header = {
        "type": "consent",
        "version": granted["version"],
        "granted_on": granted["granted_on"],
        "statement": granted["statement"],
        "contributor_code": member.get("contributor_code", ""),
        "credit_name": member.get("credit_name", ""),
    }
    # Records saved under a consent that was later withdrawn stay out of the file.
    current = [r for r in records(novel_id) if r.get("consent") == granted.get("id")]
    lines = [header] + [{k: v for k, v in r.items() if k not in ("chapter", "consent")} for r in current]
    return "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines)
