from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import get_tolstoy_home


class PluginLintRule(BaseModel):
    id: str
    name: str
    pattern: str
    severity: Literal["error", "warning", "info"] = "warning"
    message: str


class PluginSparkAction(BaseModel):
    id: str
    label: str
    directive: str


class PluginManifest(BaseModel):
    id: str
    name: str
    version: str = "0.1.0"
    author: str = "Community"
    description: str = ""
    capabilities: list[Literal["linter", "spark_action", "exporter", "regression_rule"]] = Field(
        default_factory=list
    )
    enabled: bool = True
    banned_phrases: list[str] = Field(default_factory=list)
    lint_rules: list[PluginLintRule] = Field(default_factory=list)
    spark_actions: list[PluginSparkAction] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


class PluginRecord(BaseModel):
    manifest: PluginManifest
    source: Literal["builtin", "user"]
    path: str


def _builtin_plugins_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "plugins"


def _user_plugins_dir() -> Path:
    d = get_tolstoy_home() / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _state_file() -> Path:
    return get_tolstoy_home() / "plugins_state.json"


def _load_enabled_overrides() -> dict[str, bool]:
    p = _state_file()
    if not p.exists():
        return {}
    try:
        return dict(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError):
        return {}


def _save_enabled_overrides(overrides: dict[str, bool]) -> None:
    p = _state_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(overrides, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def _scan_dir(base: Path, source: Literal["builtin", "user"], overrides: dict[str, bool]) -> list[PluginRecord]:
    records: list[PluginRecord] = []
    if not base.exists():
        return records
    for child in sorted(base.iterdir()):
        manifest_path = child / "plugin.json"
        if not child.is_dir() or not manifest_path.exists():
            continue
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = PluginManifest.model_validate(raw)
            if manifest.id in overrides:
                manifest.enabled = overrides[manifest.id]
            records.append(PluginRecord(manifest=manifest, source=source, path=str(child)))
        except (OSError, json.JSONDecodeError, ValueError):
            continue
    return records


def list_plugins() -> list[PluginRecord]:
    overrides = _load_enabled_overrides()
    records = _scan_dir(_builtin_plugins_dir(), "builtin", overrides)
    seen = {r.manifest.id for r in records}
    for rec in _scan_dir(_user_plugins_dir(), "user", overrides):
        if rec.manifest.id not in seen:
            records.append(rec)
    return records


def install_plugin(manifest: PluginManifest) -> PluginRecord:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "-", manifest.id.strip().lower()).strip("-")
    if not safe_id:
        raise ValueError("Invalid plugin id")
    manifest.id = safe_id
    dest = _user_plugins_dir() / safe_id
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path = dest / "plugin.json"
    tmp = manifest_path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(manifest.model_dump(mode="json"), f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, manifest_path)
    return PluginRecord(manifest=manifest, source="user", path=str(dest))


def set_plugin_enabled(plugin_id: str, enabled: bool) -> PluginRecord | None:
    target = next((r for r in list_plugins() if r.manifest.id == plugin_id), None)
    if not target:
        return None
    overrides = _load_enabled_overrides()
    overrides[plugin_id] = enabled
    _save_enabled_overrides(overrides)
    target.manifest.enabled = enabled
    return target


def uninstall_plugin(plugin_id: str) -> bool:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", plugin_id.strip())
    if not safe_id or safe_id != plugin_id:
        return False
    base = _user_plugins_dir().resolve()
    dest = (base / safe_id).resolve()
    if dest.parent != base:
        return False
    if dest.exists() and dest.is_dir():
        shutil.rmtree(dest)
        overrides = _load_enabled_overrides()
        overrides.pop(safe_id, None)
        _save_enabled_overrides(overrides)
        return True
    return False


def run_plugin_linters(text: str) -> list[dict[str, Any]]:
    """Executes declarative regex lint rules & banned phrases from all enabled plugins (zero-token, safe)."""
    if not text.strip():
        return []
    findings: list[dict[str, Any]] = []
    lower = text.lower()
    for rec in list_plugins():
        if not rec.manifest.enabled:
            continue
        pid = rec.manifest.id
        pname = rec.manifest.name
        for phrase in rec.manifest.banned_phrases:
            pl = phrase.lower().strip()
            if not pl:
                continue
            cnt = lower.count(pl)
            if cnt > 0:
                findings.append(
                    {
                        "plugin_id": pid,
                        "plugin_name": pname,
                        "rule_id": "banned_phrase",
                        "rule_name": f"Banned phrase: {phrase}",
                        "severity": "warning",
                        "message": f"Phrase '{phrase}' appears {cnt} time(s).",
                        "count": cnt,
                    }
                )
        for rule in rec.manifest.lint_rules:
            try:
                matches = re.findall(rule.pattern, text, flags=re.IGNORECASE)
            except re.error:
                continue
            if matches:
                findings.append(
                    {
                        "plugin_id": pid,
                        "plugin_name": pname,
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "severity": rule.severity,
                        "message": f"{rule.message} ({len(matches)}x)",
                        "count": len(matches),
                    }
                )
    return findings


def get_plugin_spark_actions() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for rec in list_plugins():
        if not rec.manifest.enabled:
            continue
        for sa in rec.manifest.spark_actions:
            out.append(
                {
                    "id": f"{rec.manifest.id}:{sa.id}",
                    "plugin_id": rec.manifest.id,
                    "plugin_name": rec.manifest.name,
                    "label": sa.label,
                    "directive": sa.directive,
                }
            )
    return out
