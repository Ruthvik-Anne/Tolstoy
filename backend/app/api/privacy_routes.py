"""Endpoints for the two opt-ins. Each one is off until the user turns it on."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from app.api.routes import _resolve_novel_store
from app.privacy import telemetry, training

router = APIRouter(prefix="/api/privacy")

SAMPLE_NOVEL_ID = "nvl_sample01"
REPO_ROOT = Path(__file__).resolve().parents[3]


@router.get("/terms")
async def terms() -> dict[str, str]:
    """The documents a contributor is asked to accept, readable inside the app."""
    out = {}
    for key, name in (("terms", "TERMS.md"), ("privacy", "PRIVACY.md")):
        path = REPO_ROOT / name
        out[key] = path.read_text(encoding="utf-8") if path.is_file() else ""
    return out


class TelemetryChoice(BaseModel):
    enabled: bool


@router.get("/telemetry")
async def telemetry_status() -> dict[str, Any]:
    return telemetry.status()


@router.put("/telemetry")
async def telemetry_choose(body: TelemetryChoice) -> dict[str, Any]:
    result = telemetry.set_enabled(body.enabled)
    if body.enabled:
        telemetry.record_app_start()
    return result


@router.get("/telemetry/log")
async def telemetry_events() -> list[dict[str, Any]]:
    return telemetry.read_log()


@router.delete("/telemetry/log")
async def telemetry_forget() -> dict[str, bool]:
    telemetry.clear_log()
    return {"ok": True}


class ProgramChoice(BaseModel):
    join: bool
    adult: bool = False
    credit_name: str = ""


class NovelConsent(BaseModel):
    agree: bool = False


def _program_status() -> dict[str, Any]:
    state = training.program()
    return {
        "answered": "joined" in state,
        "joined": training.joined(),
        "contributor_code": state.get("contributor_code", ""),
        "credit_name": state.get("credit_name", ""),
        "statement": training.CONSENT_TEXT,
        "perks": training.PERKS,
    }


@router.get("/program")
async def program_status() -> dict[str, Any]:
    return _program_status()


@router.put("/program")
async def program_choose(body: ProgramChoice) -> dict[str, Any]:
    if body.join and not body.adult:
        raise HTTPException(status_code=400, detail="Contributors need to be 18 or older.")
    training.answer_program(body.join, body.credit_name)
    return _program_status()


def _training_status(novel_id: str) -> dict[str, Any]:
    granted = training.consent(novel_id)
    current = granted.get("id") if granted else None
    return {
        "novel_id": novel_id,
        "paused": training.paused(),
        "enabled": granted is not None and training.joined(),
        "granted_on": granted["granted_on"] if granted else None,
        "statement": training.CONSENT_TEXT,
        "records": [
            {**r, "exported": current is not None and r.get("consent") == current}
            for r in training.records(novel_id)
        ],
    }


@router.get("/training/{novel_id}")
async def training_status(novel_id: str) -> dict[str, Any]:
    _resolve_novel_store(novel_id)
    return _training_status(novel_id)


@router.post("/training/{novel_id}")
async def training_grant(novel_id: str, body: NovelConsent) -> dict[str, Any]:
    store = _resolve_novel_store(novel_id)
    if not (body.agree and training.joined()):
        raise HTTPException(status_code=400, detail="Join as a contributor and confirm first.")
    if novel_id == SAMPLE_NOVEL_ID:
        raise HTTPException(status_code=400, detail="The sample novel is not your writing.")
    prose = [store.load_chapter_prose(c.id) for c in store.load_storyboard().chapters]
    # Snapshots can be restored later, so their text is "already existing" too.
    snapshots = (store.root / "chapters" / "snapshots").rglob("*.md")
    prose += [p.read_text(encoding="utf-8", errors="replace") for p in snapshots]
    training.grant(novel_id, prose)
    return _training_status(novel_id)


@router.delete("/training/{novel_id}")
async def training_revoke(novel_id: str, erase: bool = False) -> dict[str, Any]:
    _resolve_novel_store(novel_id)
    training.revoke(novel_id, erase=erase)
    return _training_status(novel_id)


@router.delete("/training/{novel_id}/records/{record_id}")
async def training_delete_record(novel_id: str, record_id: str) -> dict[str, Any]:
    _resolve_novel_store(novel_id)
    training.delete_record(novel_id, record_id)
    return _training_status(novel_id)


@router.get("/training/{novel_id}/export")
async def training_export(novel_id: str) -> Response:
    _resolve_novel_store(novel_id)
    data = training.export_jsonl(novel_id)
    if not data:
        raise HTTPException(status_code=400, detail="Turn training data on for this novel first.")
    return Response(
        content=data,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="tolstoy-training.jsonl"'},
    )
