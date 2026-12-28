"""Opt-in, content-free usage events.

Rules this module enforces:
- Nothing is recorded or sent until the user turns it on.
- An event can only carry the fields listed in EVENTS, with the listed types. Story text,
  prompts, keys, paths, model names and error messages have no field to travel in.
- Every event is written to a local log the user can read.
- Sending happens only if a receiver is configured, and only to the receiver that was shown
  when the user agreed. A new address means asking again.
"""

from __future__ import annotations

import json
import os
import platform
import sys
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from app.config import get_tolstoy_home

SCHEMA_VERSION = 1
CONSENT_VERSION = 1
APP_VERSION = "0.1.0"
# The maintainer sets this once a receiver exists. Empty means events stay on this machine.
DEFAULT_ENDPOINT = ""
MAX_LOG_LINES = 2000

PROVIDERS = {
    "ollama", "openai", "anthropic", "gemini", "openrouter",
    "fireworks", "together", "opencode_go", "custom",
}
ROLES = {"writer", "patch", "planner", "critic", "state_updater"}
ERRORS = {"none", "connection", "timeout", "auth", "not_found", "rate_limit", "spend_cap", "other"}
OS_NAMES = {"linux", "darwin", "windows", "other"}

# event -> {field: allowed set, or a type}
EVENTS: dict[str, dict[str, Any]] = {
    "app_start": {"app_version": {APP_VERSION}, "os": OS_NAMES, "python": {"3.12", "3.13", "3.14", "other"}},
    "novel_created": {},
    "provider_test": {"provider": PROVIDERS, "ok": bool},
    "ai_call": {
        "role": ROLES,
        "provider": PROVIDERS,
        "ok": bool,
        "error": ERRORS,
        "latency_ms": int,
        "input_tokens": int,
        "output_tokens": int,
    },
    "active_day": {"days_since_opt_in": int},
}

_lock = threading.RLock()
_sending = threading.Lock()  # one sender at a time, so a batch is never posted twice


def _state_path() -> Path:
    return get_tolstoy_home() / "telemetry.json"


def log_path() -> Path:
    return get_tolstoy_home() / "telemetry_log.jsonl"


def endpoint() -> str:
    url = os.environ.get("TOLSTOY_TELEMETRY_URL", DEFAULT_ENDPOINT).strip()
    if url.startswith("https://") or url.startswith(("http://localhost", "http://127.0.0.1")):
        return url
    return ""


def hard_disabled() -> bool:
    return os.environ.get("DO_NOT_TRACK") == "1" or os.environ.get("TOLSTOY_TELEMETRY") == "0"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(state: dict[str, Any]) -> None:
    tmp = _state_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, _state_path())


def enabled() -> bool:
    return not hard_disabled() and bool(_load().get("enabled"))


def status() -> dict[str, Any]:
    state = _load()
    url = endpoint()
    return {
        "asked": "enabled" in state,
        "enabled": enabled(),
        "hard_disabled": hard_disabled(),
        "endpoint": url,
        "needs_reconsent": bool(state.get("enabled")) and url != "" and state.get("endpoint") != url,
    }


def set_enabled(value: bool) -> dict[str, Any]:
    with _lock:
        state = _load()
        state["enabled"] = bool(value)
        if value:
            state["install_id"] = state.get("install_id") or uuid.uuid4().hex
            state["consent_version"] = CONSENT_VERSION
            state["consented_on"] = date.today().isoformat()
            state["endpoint"] = endpoint()
            # Events recorded before this consent are never sent afterwards.
            state["sent_seq"] = state.get("seq", 0)
        else:
            # Opting out forgets the identifier, so a later opt-in cannot be linked to it.
            _strip_ids_from_log()
            for key in ("install_id", "last_active_day", "consented_on", "endpoint"):
                state.pop(key, None)
        _save(state)
    return status()


def _strip_ids_from_log() -> None:
    events = read_log(MAX_LOG_LINES)
    if not events:
        return
    for event in events:
        event.pop("install_id", None)
    lines = [json.dumps(e, separators=(",", ":")) for e in events]
    log_path().write_text("\n".join(lines) + "\n", encoding="utf-8")


def _valid(name: str, props: dict[str, Any]) -> bool:
    spec = EVENTS.get(name)
    if spec is None or set(props) != set(spec):
        return False
    for key, rule in spec.items():
        value = props[key]
        if rule is bool:
            if not isinstance(value, bool):
                return False
        elif rule is int:
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < 10_000_000:
                return False
        elif value not in rule:
            return False
    return True


def read_log(limit: int = 200) -> list[dict[str, Any]]:
    try:
        lines = log_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def clear_log() -> None:
    with _lock:
        log_path().unlink(missing_ok=True)


def _append(state: dict[str, Any], name: str, props: dict[str, Any]) -> None:
    state["seq"] = state.get("seq", 0) + 1
    event = {
        "schema": SCHEMA_VERSION,
        "seq": state["seq"],
        "install_id": state["install_id"],
        "day": date.today().isoformat(),
        "event": name,
        "props": props,
    }
    try:
        lines = log_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    lines.append(json.dumps(event, separators=(",", ":")))
    log_path().write_text("\n".join(lines[-MAX_LOG_LINES:]) + "\n", encoding="utf-8")


def record(name: str, **props: Any) -> None:
    """Record one event. Never raises: telemetry must not break writing."""
    try:
        if not enabled():
            return
        if "provider" in props and props["provider"] not in PROVIDERS:
            props["provider"] = "custom"
        if not _valid(name, props):
            return
        with _lock:
            state = _load()
            today = date.today()
            if state.get("last_active_day") != today.isoformat():
                since = (today - date.fromisoformat(state["consented_on"])).days
                _append(state, "active_day", {"days_since_opt_in": max(since, 0)})
                state["last_active_day"] = today.isoformat()
            _append(state, name, props)
            _save(state)
        _flush_in_background()
    except Exception:  # noqa: BLE001
        return


def classify_error(exc: BaseException) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.TransportError):
        return "connection"
    text = str(exc).lower()
    if "spend" in text and "cap" in text:
        return "spend_cap"
    if "401" in text or "403" in text or "api key" in text:
        return "auth"
    if "404" in text or "not found" in text:
        return "not_found"
    if "429" in text or "rate limit" in text:
        return "rate_limit"
    return "other"


def record_ai_call(
    role: str,
    provider: str,
    started: float,
    *,
    error: BaseException | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> None:
    record(
        "ai_call",
        role=role,
        provider=provider,
        ok=error is None,
        error="none" if error is None else classify_error(error),
        latency_ms=min(int((time.monotonic() - started) * 1000), 9_999_999),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def record_app_start() -> None:
    system = platform.system().lower()
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    record(
        "app_start",
        app_version=APP_VERSION,
        os=system if system in OS_NAMES else "other",
        python=version if version in EVENTS["app_start"]["python"] else "other",
    )


def flush() -> int:
    """Send unsent events. Returns how many were accepted by the receiver."""
    if not _sending.acquire(blocking=False):
        return 0  # another send is running, and the next event will pick up the rest
    try:
        return _send_pending()
    finally:
        _sending.release()


def _send_pending() -> int:
    with _lock:
        state = _load()
        url = endpoint()
        if not enabled() or not url or state.get("endpoint") != url:
            return 0
        pending = [
            e for e in read_log(MAX_LOG_LINES)
            if e.get("seq", 0) > state.get("sent_seq", 0) and e.get("install_id") == state.get("install_id")
        ][:200]
    if not pending:
        return 0
    try:
        httpx.post(url, json={"events": pending}, timeout=3.0).raise_for_status()
    except httpx.HTTPError:
        return 0
    with _lock:
        state = _load()
        state["sent_seq"] = max(state.get("sent_seq", 0), pending[-1]["seq"])
        _save(state)
    return len(pending)


def _flush_in_background() -> None:
    if endpoint():
        threading.Thread(target=flush, daemon=True).start()
