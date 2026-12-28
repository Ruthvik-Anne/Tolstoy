"""Cloud model choices for writers: a strong model for prose, a cheap one for bookkeeping.

Model IDs were checked against the providers' own pricing pages on 2026-12-28.
"""

from __future__ import annotations

from app.models.schemas import AppSettings, default_providers, default_role_routing

# provider id -> (writer, planner, patch and critic; state_updater)
PRESETS: dict[str, tuple[str, str]] = {
    "anthropic": ("claude-sonnet-5-6", "claude-haiku-5-5"),
    "openai": ("gpt-6.2-sol", "gpt-6-luna"),
    "gemini": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
    "openrouter": ("deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v4.1-flash"),
    "opencode_go": ("deepseek-v4.1-flash", "deepseek-v4.1-flash"),
    "nanogpt": ("deepseek/deepseek-v4.1-flash-1214", "deepseek/deepseek-v4.1-flash-1214"),
}

# Defaults shipped by earlier versions. A saved config still holds these, and they are not a choice.
OLD_DEFAULTS = {"gpt-4o-mini", "claude-sonnet-5-5", "google/gemini-2.5-flash", "glm-5"}


def routing_is_untouched(settings: AppSettings) -> bool:
    return all(
        (r.provider_id, r.model) == (d.provider_id, d.model)
        for role, d in default_role_routing().items()
        if (r := settings.routing.get(role))
    )


def apply_preset(settings: AppSettings, provider_id: str) -> None:
    strong, cheap = PRESETS[provider_id]
    provider = settings.providers[provider_id]
    chosen = provider.default_model.strip()
    if chosen and chosen not in OLD_DEFAULTS and chosen != default_providers()[provider_id].default_model:
        strong = chosen
    provider.default_model = strong
    for role, routing in settings.routing.items():
        routing.provider_id = provider_id
        routing.model = cheap if role == "state_updater" else strong
