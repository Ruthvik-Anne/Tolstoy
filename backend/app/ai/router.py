from __future__ import annotations

import os
import time
from typing import Any, NamedTuple

import httpx

from app.ai.cost import estimate_run_cost, make_spend_record
from app.ai.prose import clean_reply
from app.config import load_settings, save_settings
from app.engines.context_compiler import estimate_tokens
from app.models.schemas import AppSettings, ProviderConfig
from app.privacy import telemetry, training

# Spare output budget for models that reason before they answer.
REASONING_HEADROOM_TOKENS = 8000

# Claude models that still accept a temperature and do not think unless asked to.
CLAUDE_SAMPLING_MODELS = (
    "claude-haiku-4-5",
    "claude-sonnet-4-5",
    "claude-sonnet-4-6",
    "claude-opus-4-5",
    "claude-opus-4-6",
)


class AIProviderError(RuntimeError):
    pass


def _normalize_base_url(base_url: str, kind: str) -> str:
    url = base_url.strip().rstrip("/")
    for suffix in ("/chat/completions", "/v1/messages", "/api/chat", "/api/tags"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    if kind == "openai" and url and not url.endswith("/v1"):
        url = f"{url}/v1"
    return url


def _reasoning_headroom(kind: str, model: str) -> int:
    """Extra output tokens requested, and billable, on top of the visible reply."""
    if (
        kind == "gemini"
        or (kind == "anthropic" and not model.startswith(CLAUDE_SAMPLING_MODELS))
        or (kind == "openai" and model.startswith(REASONING_PREFIXES))
        or (kind == "openai_compatible" and model.startswith(GATEWAY_REASONING_PREFIXES))
    ):
        return REASONING_HEADROOM_TOKENS
    return 0


def _extract_http_error(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return f"HTTP {resp.status_code}: {err['message']}"
            if isinstance(err, str) and err:
                return f"HTTP {resp.status_code}: {err}"
            if data.get("message"):
                return f"HTTP {resp.status_code}: {data['message']}"
    except Exception:
        pass
    snippet = resp.text.strip()[:240]
    return f"HTTP {resp.status_code}: {snippet or resp.reason_phrase}"


# Models that reason before answering: the reasoning is billed and counts against the output limit.
REASONING_PREFIXES = ("gpt-5", "gpt-6", "o1", "o3", "o4")
# Gateway model IDs whose hidden reasoning is billed against max_tokens.
GATEWAY_REASONING_PREFIXES = (
    "anthropic/claude-sonnet-5",
    "anthropic/claude-opus-5",
    "openai/gpt-6",
    "google/gemini-3",
    "deepseek",
    "z-ai/",
    "glm-",
    "moonshotai/",
    "kimi-",
    "minimax",
    "qwen",
)

# Claude models whose safety classifiers can refuse, with a server-side fallback available.
CLAUDE_FALLBACK_MODELS = (
    "claude-sonnet-5-5",
    "claude-sonnet-5-6",
    "claude-opus-5",
    "claude-fable-5-1",
    "claude-fable-5-2",
)


class Reply(NamedTuple):
    text: str
    input_tokens: int  # all input, cached or not
    output_tokens: int
    truncated: bool  # stopped at the output limit
    cache_read: int = 0
    cache_write: int = 0
    served_model: str = ""  # set when the provider answered with a different model


def _ollama_window(prompt: str, max_tokens: int) -> tuple[int, int]:
    """Picks num_ctx so Ollama does not silently drop the start of the prompt.

    Ollama defaults to a 4k window below 24 GiB of VRAM, less than one chapter prompt
    plus its reply. Sizes are bucketed because changing num_ctx reloads the model.
    """
    try:
        cap = int(os.environ.get("TOLSTOY_OLLAMA_MAX_CTX", "16384"))
    except ValueError:
        cap = 16384
    # ~4 characters per token for Latin text, ~1 for CJK and other non-ASCII scripts.
    wide = sum(1 for c in prompt if ord(c) > 0x2E7F)
    prompt_tokens = int((estimate_tokens(prompt) + wide * 0.75) * 1.15) + 64
    if prompt_tokens + 512 > cap:
        raise AIProviderError(
            f"This request needs about {prompt_tokens} prompt tokens, more than the {cap}-token Ollama window. "
            "Lower the context budget, or raise TOLSTOY_OLLAMA_MAX_CTX if your machine has the memory."
        )
    need = prompt_tokens + max_tokens
    num_ctx = next((size for size in (8192, 16384, 32768, 65536, 131072) if size >= need), need)
    num_ctx = min(num_ctx, cap)
    return num_ctx, min(max_tokens, num_ctx - prompt_tokens)


async def detect_ollama(base_url: str = "http://localhost:11434") -> dict[str, Any]:
    norm = _normalize_base_url(base_url, "ollama")
    url = f"{norm}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                return {"available": True, "base_url": norm, "models": models}
            return {"available": False, "base_url": norm, "models": [], "error": _extract_http_error(resp)}
    except Exception as exc:
        return {"available": False, "base_url": norm, "models": [], "error": str(exc)}


async def list_provider_models(provider: ProviderConfig) -> dict[str, Any]:
    """Fetches available model IDs from any provider (Ollama, OpenAI-compatible, Gemini)."""
    base = _normalize_base_url(provider.base_url, provider.kind)
    timeout = httpx.Timeout(12.0, connect=6.0)
    try:
        if provider.kind == "ollama":
            det = await detect_ollama(base)
            return {"ok": det["available"], "models": det.get("models", []), "error": det.get("error")}
        if provider.kind == "gemini":
            if not provider.api_key:
                return {"ok": False, "models": [], "error": f"API key missing for {provider.name}."}
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(f"{base}/models", headers={"x-goog-api-key": provider.api_key})
                if resp.status_code >= 400:
                    return {"ok": False, "models": [], "error": _extract_http_error(resp)}
                data = resp.json()
                models = [
                    str(m.get("name", "")).replace("models/", "")
                    for m in data.get("models", [])
                    if "generateContent" in m.get("supportedGenerationMethods", [])
                ]
                return {"ok": True, "models": sorted(models)[:80]}
        if provider.kind == "anthropic":
            return {
                "ok": True,
                "models": [
                    "claude-sonnet-5-6",
                    "claude-opus-5-6",
                    "claude-haiku-5-5",
                ],
            }
        # OpenAI & OpenAI-compatible (OpenCode Go, OpenRouter, Fireworks, Together, LM Studio, custom)
        headers: dict[str, str] = {}
        if provider.api_key:
            headers["authorization"] = f"Bearer {provider.api_key}"
        if provider.id == "opencode_go" or "opencode.ai" in base:
            headers["x-opencode-session"] = "tolstoy-default"
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{base}/models", headers=headers)
            if resp.status_code >= 400:
                return {"ok": False, "models": [], "error": _extract_http_error(resp)}
            data = resp.json()
            raw_list = data.get("data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            models = sorted(
                str(m.get("id", m.get("name", "")))
                for m in raw_list
                if isinstance(m, dict) and (m.get("id") or m.get("name"))
            )
            return {"ok": True, "models": models[:100]}
    except Exception as exc:
        return {"ok": False, "models": [], "error": str(exc)}


async def _call_provider(
    provider: ProviderConfig,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    session_id: str | None = None,
    cache_system: bool = False,
) -> Reply:
    base = _normalize_base_url(provider.base_url, provider.kind)
    timeout = httpx.Timeout(300.0, connect=10.0)

    if provider.kind == "ollama":
        url = f"{base}/api/chat"
        num_ctx, num_predict = _ollama_window(system_prompt + user_prompt, max_tokens)
        # Local generation of a long scene can take several minutes on modest hardware.
        timeout = httpx.Timeout(600.0, connect=10.0)
        payload = {
            "model": model,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": num_predict, "num_ctx": num_ctx},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code >= 400:
                raise AIProviderError(_extract_http_error(resp))
            data = resp.json()
            text = data.get("message", {}).get("content", "")
            in_tok = int(data.get("prompt_eval_count") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(data.get("eval_count") or estimate_tokens(text))
            return Reply(text, in_tok, out_tok, data.get("done_reason") == "length")

    if provider.kind == "anthropic":
        if not provider.api_key:
            raise AIProviderError(f"API key missing for {provider.name}. Paste it and click Save Settings.")
        url = f"{base}/v1/messages"
        headers = {
            "x-api-key": provider.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        # Newer Claude models reject a temperature, and their thinking counts against
        # max_tokens, so leave room for it on top of the visible reply.
        payload = {
            "model": model,
            "max_tokens": max_tokens + _reasoning_headroom("anthropic", model),
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        if model.startswith(CLAUDE_SAMPLING_MODELS):
            payload["temperature"] = min(temperature, 1.0)
        if cache_system:
            # The canon and writing rules repeat across the scenes of a chapter.
            payload["system"] = [{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}]
        if model.startswith(CLAUDE_FALLBACK_MODELS) and base == "https://api.anthropic.com":
            # Fiction can trip a safety classifier; let another Claude model answer instead.
            headers["anthropic-beta"] = "server-side-fallback-2026-07-01"
            payload["fallbacks"] = "default"
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise AIProviderError(_extract_http_error(resp))
            data = resp.json()
            if data.get("stop_reason") == "refusal":
                raise AIProviderError("Claude declined this request. Rephrase it or use another model.")
            blocks = data.get("content", [])
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            usage = data.get("usage", {})
            read = int(usage.get("cache_read_input_tokens") or 0)
            write = int(usage.get("cache_creation_input_tokens") or 0)
            # input_tokens is only the part that was neither read from nor written to the cache.
            in_tok = int(usage.get("input_tokens") or 0) + read + write
            in_tok = in_tok or estimate_tokens(system_prompt + user_prompt)
            out_tok = int(usage.get("output_tokens") or estimate_tokens(text))
            cut = data.get("stop_reason") == "max_tokens"
            served = str(data.get("model") or "")
            served = "" if served.startswith(model) else served
            return Reply(text, in_tok, out_tok, cut, read, write, served)

    if provider.kind == "gemini":
        if not provider.api_key:
            raise AIProviderError(f"API key missing for {provider.name}. Paste it and click Save Settings.")
        url = f"{base}/models/{model}:generateContent"
        headers = {"x-goog-api-key": provider.api_key}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens + _reasoning_headroom("gemini", model),
            },
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise AIProviderError(_extract_http_error(resp))
            data = resp.json()
            candidates = data.get("candidates", [])
            text = ""
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts)
            usage = data.get("usageMetadata", {})
            in_tok = int(usage.get("promptTokenCount") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(usage.get("candidatesTokenCount") or estimate_tokens(text))
            # Thinking is billed as output but counted separately.
            out_tok += int(usage.get("thoughtsTokenCount") or 0)
            cut = bool(candidates) and candidates[0].get("finishReason") == "MAX_TOKENS"
            return Reply(text, in_tok, out_tok, cut, int(usage.get("cachedContentTokenCount") or 0))

    # OpenAI & OpenAI-compatible (OpenCode Go, OpenRouter, Fireworks, Together, LM Studio, custom)
    if provider.id not in ("custom",) and not provider.api_key:
        raise AIProviderError(f"API key missing for {provider.name}. Paste your key and click Save Settings.")
    url = f"{base}/chat/completions"
    # Gateways such as OpenCode ask clients to name themselves rather than the HTTP library.
    headers = {"content-type": "application/json", "user-agent": "tolstoy/0.1"}
    if provider.api_key:
        headers["authorization"] = f"Bearer {provider.api_key}"
    if provider.id == "opencode_go" or "opencode.ai" in base:
        headers["x-opencode-session"] = session_id or "tolstoy-default"
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if provider.kind == "openai" and model.startswith(REASONING_PREFIXES):
        del payload["temperature"]  # reasoning models reject a custom one
    if provider.kind == "openai":
        payload.pop("max_tokens", None)
        payload["max_completion_tokens"] = max_tokens + _reasoning_headroom("openai", model)
    elif _reasoning_headroom(provider.kind, model):
        payload["max_tokens"] = max_tokens + _reasoning_headroom(provider.kind, model)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(_extract_http_error(resp))
        data = resp.json()
        choice = data.get("choices", [{}])[0]
        # Never fall back to reasoning_content: it is the model's scratch work, not prose.
        text = choice.get("message", {}).get("content") or ""
        usage = data.get("usage", {})
        in_tok = int(usage.get("prompt_tokens") or estimate_tokens(system_prompt + user_prompt))
        out_tok = int(usage.get("completion_tokens") or estimate_tokens(text))
        read = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        # gpt-6 bills cache writes at a premium without always saying how much was written,
        # so assume all uncached input was, which can only overstate the spend.
        write = in_tok - read if provider.kind == "openai" and model.startswith("gpt-6") else 0
        return Reply(text, in_tok, out_tok, choice.get("finish_reason") == "length", read, write)


async def test_provider_connection(provider: ProviderConfig, model: str | None = None) -> dict[str, Any]:
    target_model = (model or provider.default_model).strip()
    try:
        if provider.kind == "ollama":
            det = await detect_ollama(provider.base_url)
            if not det["available"]:
                return {"ok": False, "provider_id": provider.id, "error": det.get("error", "Ollama unreachable on localhost:11434")}
            models = det["models"]
            note = f"Ollama online ({len(models)} model(s) installed)."
            if target_model and models and target_model not in models:
                note += f" Note: '{target_model}' not pulled yet — pick an installed model."
            return {
                "ok": True,
                "provider_id": provider.id,
                "model": target_model,
                "models": models,
                "message": note,
            }
        text, in_tok, out_tok, *_ = await _call_provider(
            provider, target_model, "Respond briefly.", "Reply with OK.", temperature=0.0, max_tokens=64
        )
        return {
            "ok": True,
            "provider_id": provider.id,
            "model": target_model,
            "reply": text.strip()[:80] or "OK",
            "message": f"Connected to {provider.name} ({target_model}).",
            "tokens": in_tok + out_tok,
        }
    except Exception as exc:
        return {"ok": False, "provider_id": provider.id, "model": target_model, "error": str(exc)}


async def generate_with_role(
    role: str,
    system_prompt: str,
    user_prompt: str,
    *,
    novel_id: str = "",
    chapter_id: str = "",
    cached_tokens: int = 0,
    settings: AppSettings | None = None,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    cfg = settings or load_settings()
    routing = cfg.routing.get(role) or cfg.routing["writer"]
    provider = cfg.providers.get(routing.provider_id)
    if not provider:
        raise AIProviderError(f"Unknown provider '{routing.provider_id}' for role '{role}'.")

    # A caller rewriting or drafting a long chapter needs more room than the role default.
    limit = max(routing.max_tokens, max_tokens or 0)
    # The cap has to cover everything the request may be billed for.
    headroom = _reasoning_headroom(provider.kind, routing.model)
    est = estimate_run_cost(
        cfg,
        role=role,
        prompt_text=user_prompt,
        cached_prefix_text=system_prompt[: cached_tokens * 4] if cached_tokens > 0 else "",
        chapter_id=chapter_id,
        novel_id=novel_id,
        estimated_output_tokens=min(limit, 1200),
        worst_case_output_tokens=limit + headroom if headroom or limit > routing.max_tokens else None,
    )
    if provider.id != "ollama" and not est.within_caps:
        raise AIProviderError(est.cap_warning or "Spend cap exceeded.")

    started = time.monotonic()
    try:
        reply = await _call_provider(
            provider=provider,
            model=routing.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=routing.temperature,
            max_tokens=limit,
            session_id=f"tolstoy-{novel_id}" if novel_id else "tolstoy-default",
            cache_system=cached_tokens > 0,
        )
    except Exception as exc:
        telemetry.record_ai_call(role, provider.id, started, error=exc)
        if isinstance(exc, httpx.ConnectError):
            hint = (
                f" Start Ollama and run `ollama pull {routing.model}`,"
                " or pick another provider in AI & Settings."
                if provider.kind == "ollama"
                else " Check your connection and the endpoint in AI & Settings."
            )
            raise AIProviderError(f"Could not reach {provider.name} at {provider.base_url}.{hint}") from exc
        raise
    text, in_tok, out_tok, truncated = reply[:4]
    telemetry.record_ai_call(role, provider.id, started, input_tokens=in_tok, output_tokens=out_tok)

    rec = make_spend_record(
        novel_id=novel_id,
        chapter_id=chapter_id,
        role=role,
        provider_id=provider.id,
        model=reply.served_model or routing.model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cached_tokens=reply.cache_read,
        cache_write_tokens=reply.cache_write,
    )
    cfg.spend_log.append(rec)
    if len(cfg.spend_log) > 2000:
        cfg.spend_log = cfg.spend_log[-2000:]
    save_settings(cfg)
    # Fingerprint every model output so it can never be mistaken for the writer's own text.
    training.remember_ai_output(text, provider.id, routing.model, provider.base_url, provider.kind)

    text = clean_reply(text)
    if not text:
        raise AIProviderError(
            f"{routing.model} returned no text. If it is a reasoning model, raise this role's max tokens."
        )

    return {
        "text": text,
        "truncated": truncated,
        "provider_id": provider.id,
        "model": routing.model,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cost_usd": rec.cost_usd,
    }
