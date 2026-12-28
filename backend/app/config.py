from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.models.schemas import AppSettings, default_providers, default_role_routing


def get_tolstoy_home() -> Path:
    env_home = os.environ.get("TOLSTOY_HOME")
    if env_home:
        home = Path(env_home).expanduser().resolve()
    else:
        home = Path.home() / ".tolstoy"
    home.mkdir(parents=True, exist_ok=True)
    return home


def get_config_path() -> Path:
    return get_tolstoy_home() / "config.json"


def get_default_novels_dir() -> Path:
    env_dir = os.environ.get("TOLSTOY_NOVELS_DIR")
    if env_dir:
        d = Path(env_dir).expanduser().resolve()
    else:
        d = get_tolstoy_home() / "novels"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_settings() -> AppSettings:
    path = get_config_path()
    if not path.exists():
        settings = AppSettings()
        _apply_env_overrides(settings)
        return settings
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        settings = AppSettings.model_validate(raw)
    except (OSError, json.JSONDecodeError, ValueError):
        settings = AppSettings()
    # Merge newly added default providers/roles into older config.json files
    for pid, default_prov in default_providers().items():
        if pid not in settings.providers:
            settings.providers[pid] = default_prov
    for role, default_route in default_role_routing().items():
        if role not in settings.routing:
            settings.routing[role] = default_route
    _replace_retired_models(settings)
    _apply_env_overrides(settings)
    return settings


# Old defaults that new users can no longer call, saved into config.json by earlier versions.
RETIRED_MODELS = {
    "claude-sonnet-4-20250514": "claude-sonnet-5-5",
    "claude-3-7-sonnet-latest": "claude-sonnet-5-5",
    "claude-3-5-haiku-latest": "claude-haiku-5-5",
}


def _replace_retired_models(settings: AppSettings) -> None:
    # OpenCode moved its Go endpoint; follow it for configs that hold the old default.
    go = settings.providers.get("opencode_go")
    if go and go.base_url.rstrip("/") == "https://opencode.ai/zen/go/v1":
        go.base_url = default_providers()["opencode_go"].base_url
    for prov in settings.providers.values():
        prov.default_model = RETIRED_MODELS.get(prov.default_model, prov.default_model)
    for route in settings.routing.values():
        route.model = RETIRED_MODELS.get(route.model, route.model)


def save_settings(settings: AppSettings) -> AppSettings:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    data = settings.model_dump(mode="json")
    # An address that came from the environment stays out of the file, so that
    # changing the variable later still takes effect.
    ollama = data.get("providers", {}).get("ollama")
    if ollama and ollama.get("base_url") == os.environ.get("TOLSTOY_OLLAMA_URL"):
        ollama["base_url"] = default_providers()["ollama"].base_url
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return settings


def _apply_env_overrides(settings: AppSettings) -> None:
    env_map: dict[str, str] = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "fireworks": "FIREWORKS_API_KEY",
        "together": "TOGETHER_API_KEY",
        "opencode_go": "OPENCODE_API_KEY",
        "nanogpt": "NANOGPT_API_KEY",
    }
    # Docker and remote setups can point the local provider somewhere else.
    ollama_url = os.environ.get("TOLSTOY_OLLAMA_URL")
    ollama = settings.providers.get("ollama")
    if ollama_url and ollama and ollama.base_url == default_providers()["ollama"].base_url:
        ollama.base_url = ollama_url

    defaults = default_providers()
    for provider_id, env_var in env_map.items():
        env_key = os.environ.get(env_var)
        prov = settings.providers.get(provider_id)
        default = defaults.get(provider_id)
        # An environment key is only for the provider's own address, never a custom one.
        if (
            env_key
            and prov
            and default
            and not prov.api_key
            and prov.base_url.rstrip("/") == default.base_url.rstrip("/")
        ):
            settings.providers[provider_id].api_key = env_key
            settings.providers[provider_id].enabled = True


def mask_settings(settings: AppSettings) -> dict[str, Any]:
    data = settings.model_dump(mode="json")
    for p in data.get("providers", {}).values():
        key = p.get("api_key") or ""
        p["has_api_key"] = bool(key)
        if len(key) > 8:
            p["api_key_masked"] = f"{key[:4]}...{key[-4:]}"
        elif key:
            p["api_key_masked"] = "••••"
        else:
            p["api_key_masked"] = ""
        p["api_key"] = ""
    return data
