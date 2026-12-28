from __future__ import annotations

import time
from typing import Any

import httpx

from app.ai.cost import estimate_run_cost, make_spend_record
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
    if kind == "gemini" or (kind == "anthropic" and not model.startswith(CLAUDE_SAMPLING_MODELS)):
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
                    "claude-sonnet-5-5",
                    "claude-opus-5-5",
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
) -> tuple[str, int, int]:
    """Returns (text, input_tokens, output_tokens)."""
    base = _normalize_base_url(provider.base_url, provider.kind)
    timeout = httpx.Timeout(120.0, connect=10.0)

    if provider.kind == "ollama":
        url = f"{base}/api/chat"
        payload = {
            "model": model,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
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
            return text, in_tok, out_tok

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
            in_tok = int(usage.get("input_tokens") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(usage.get("output_tokens") or estimate_tokens(text))
            return text, in_tok, out_tok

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
            return text, in_tok, out_tok

    # OpenAI & OpenAI-compatible (OpenCode Go, OpenRouter, Fireworks, Together, LM Studio, custom)
    if provider.id not in ("custom",) and not provider.api_key:
        raise AIProviderError(f"API key missing for {provider.name}. Paste your key and click Save Settings.")
    url = f"{base}/chat/completions"
    headers = {"content-type": "application/json"}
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
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(_extract_http_error(resp))
        data = resp.json()
        msg = data.get("choices", [{}])[0].get("message", {})
        text = msg.get("content") or msg.get("reasoning_content") or ""
        usage = data.get("usage", {})
        in_tok = int(usage.get("prompt_tokens") or estimate_tokens(system_prompt + user_prompt))
        out_tok = int(usage.get("completion_tokens") or estimate_tokens(text))
        return text, in_tok, out_tok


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
        text, in_tok, out_tok = await _call_provider(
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
) -> dict[str, Any]:
    cfg = settings or load_settings()
    routing = cfg.routing.get(role) or cfg.routing["writer"]
    provider = cfg.providers.get(routing.provider_id)
    if not provider:
        raise AIProviderError(f"Unknown provider '{routing.provider_id}' for role '{role}'.")

    # The cap has to cover everything the request may be billed for.
    headroom = _reasoning_headroom(provider.kind, routing.model)
    est = estimate_run_cost(
        cfg,
        role=role,
        prompt_text=user_prompt,
        cached_prefix_text=system_prompt[: cached_tokens * 4] if cached_tokens > 0 else "",
        chapter_id=chapter_id,
        novel_id=novel_id,
        estimated_output_tokens=min(routing.max_tokens, 1200),
        worst_case_output_tokens=routing.max_tokens + headroom if headroom else None,
    )
    if provider.id != "ollama" and not est.within_caps:
        raise AIProviderError(est.cap_warning or "Spend cap exceeded.")

    started = time.monotonic()
    try:
        text, in_tok, out_tok = await _call_provider(
            provider=provider,
            model=routing.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=routing.temperature,
            max_tokens=routing.max_tokens,
            session_id=f"tolstoy-{novel_id}" if novel_id else "tolstoy-default",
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
    telemetry.record_ai_call(role, provider.id, started, input_tokens=in_tok, output_tokens=out_tok)

    rec = make_spend_record(
        novel_id=novel_id,
        chapter_id=chapter_id,
        role=role,
        provider_id=provider.id,
        model=routing.model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cached_tokens=cached_tokens,
    )
    cfg.spend_log.append(rec)
    if len(cfg.spend_log) > 2000:
        cfg.spend_log = cfg.spend_log[-2000:]
    save_settings(cfg)
    # Fingerprint every model output so it can never be mistaken for the writer's own text.
    training.remember_ai_output(text, provider.id, routing.model, provider.base_url, provider.kind)

    return {
        "text": text,
        "provider_id": provider.id,
        "model": routing.model,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cost_usd": rec.cost_usd,
    }
