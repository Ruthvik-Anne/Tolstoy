from __future__ import annotations

from datetime import UTC, datetime

from app.engines.context_compiler import estimate_tokens
from app.models.schemas import AppSettings, CostEstimate, SpendRecord

# Approximate USD per 1M tokens (input, output)
PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "ollama": (0.0, 0.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5.5": (4.00, 20.00),
    "claude-opus-5-6": (4.00, 20.00),
    "claude-opus-5.6": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
    "claude-opus": (5.00, 25.00),
    "claude-fable": (10.00, 50.00),
    "claude-sonnet": (3.00, 15.00),
    "claude-haiku": (0.80, 4.00),
    "gemini-3.8-flash": (1.50, 7.50),  # price from 2027-01-01
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-helium": (1.50, 7.50),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-carbon": (4.00, 20.00),
    "gpt-6.3-astra": (8.00, 40.00),
    "gpt-6.2-astra": (8.00, 40.00),
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "llama-v3p3-70b": (0.20, 0.60),
    "llama-3.3-70b": (0.20, 0.88),
    # OpenCode Go lists DeepSeek without a vendor prefix and prices it higher than OpenRouter.
    "deepseek/deepseek-v4-pro": (1.32, 3.96),
    "deepseek/deepseek-v4.1-flash": (0.05, 0.24),
    "deepseek-v4-pro": (0.66, 1.98),
    "deepseek-v4.1-flash": (0.15, 0.60),
    "deepseek": (0.14, 0.60),
    "glm-5.3-flash": (0.15, 0.50),
    "glm-5": (1.40, 4.40),
}


def get_model_pricing(provider_id: str, model: str) -> tuple[float, float]:
    if provider_id == "ollama":
        return (0.0, 0.0)
    ml = model.lower()
    for key, price in PRICING_PER_1M.items():
        if key in ml:
            return price
    # Conservative default for unknown cloud model
    return (0.50, 1.50)


def _cache_read_rate(model: str) -> float:
    """Price of a cached input token as a share of the normal input price."""
    ml = model.lower()
    if "fable-5" in ml:
        return 0.025
    if any(k in ml for k in ("sonnet-5-5", "sonnet-5.5", "sonnet-5-6", "sonnet-5.6", "opus-5-5", "opus-5-6")):
        return 0.05
    if ml.startswith("gpt-6"):
        return 0.10 if "luna" in ml else 0.05
    if "claude" in ml or "gemini" in ml:
        return 0.10
    return 0.25


def compute_cost_usd(
    provider_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> tuple[float, float]:
    in_price, out_price = get_model_pricing(provider_id, model)
    billable_in = max(0, input_tokens - cached_tokens - cache_write_tokens)
    read = _cache_read_rate(model)
    # Writing to a prompt cache costs a quarter more than plain input.
    weighted_in = billable_in + cached_tokens * read + cache_write_tokens * 1.25
    cost = (weighted_in * in_price + output_tokens * out_price) / 1_000_000
    savings = (cached_tokens * in_price * (1 - read)) / 1_000_000
    return (round(cost, 6), round(savings, 6))


def estimate_run_cost(
    settings: AppSettings,
    role: str,
    prompt_text: str,
    cached_prefix_text: str = "",
    chapter_id: str = "",
    novel_id: str = "",
    estimated_output_tokens: int = 1200,
    worst_case_output_tokens: int | None = None,
) -> CostEstimate:
    routing = settings.routing.get(role) or settings.routing["writer"]
    provider_id = routing.provider_id
    model = routing.model
    if settings.economy_mode and provider_id != "ollama":
        # Economy mode suggests lower-cost defaults when estimating
        estimated_output_tokens = min(estimated_output_tokens, 1000)
    if worst_case_output_tokens is not None:
        estimated_output_tokens = worst_case_output_tokens

    input_tokens = estimate_tokens(prompt_text) + estimate_tokens(cached_prefix_text)
    cached_tokens = estimate_tokens(cached_prefix_text)
    est_cost, savings = compute_cost_usd(provider_id, model, input_tokens, estimated_output_tokens, cached_tokens)

    today = datetime.now(UTC).date().isoformat()
    daily_spend = sum(r.cost_usd for r in settings.spend_log if r.timestamp.startswith(today))
    chapter_spend = sum(
        r.cost_usd for r in settings.spend_log if chapter_id and r.chapter_id == chapter_id and r.novel_id == novel_id
    )

    within = True
    warning = ""
    if daily_spend + est_cost > settings.daily_spend_cap_usd:
        within = False
        warning = f"Daily spend cap (${settings.daily_spend_cap_usd:.2f}) would be exceeded (spent today: ${daily_spend:.4f})."
    elif chapter_id and chapter_spend + est_cost > settings.per_chapter_spend_cap_usd:
        within = False
        warning = f"Per-chapter cap (${settings.per_chapter_spend_cap_usd:.2f}) would be exceeded (chapter spend: ${chapter_spend:.4f})."

    return CostEstimate(
        role=role,
        provider_id=provider_id,
        model=model,
        input_tokens=input_tokens,
        cached_tokens=cached_tokens,
        estimated_output_tokens=estimated_output_tokens,
        estimated_cost_usd=est_cost,
        estimated_savings_usd=savings,
        within_caps=within,
        cap_warning=warning,
    )


def summarize_spend(settings: AppSettings) -> dict:
    today = datetime.now(UTC).date().isoformat()
    total = sum(r.cost_usd for r in settings.spend_log)
    today_total = sum(r.cost_usd for r in settings.spend_log if r.timestamp.startswith(today))
    total_tokens = sum(r.input_tokens + r.output_tokens for r in settings.spend_log)
    total_cached = sum(r.cached_tokens for r in settings.spend_log)
    return {
        "total_usd": round(total, 6),
        "today_usd": round(today_total, 6),
        "daily_cap_usd": settings.daily_spend_cap_usd,
        "per_chapter_cap_usd": settings.per_chapter_spend_cap_usd,
        "total_tokens": total_tokens,
        "total_cached_tokens": total_cached,
        "call_count": len(settings.spend_log),
        "economy_mode": settings.economy_mode,
    }


def make_spend_record(
    novel_id: str,
    chapter_id: str,
    role: str,
    provider_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> SpendRecord:
    cost, _ = compute_cost_usd(
        provider_id, model, input_tokens, output_tokens, cached_tokens, cache_write_tokens
    )
    return SpendRecord(
        novel_id=novel_id,
        chapter_id=chapter_id,
        role=role,
        provider_id=provider_id,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        cost_usd=cost,
    )
