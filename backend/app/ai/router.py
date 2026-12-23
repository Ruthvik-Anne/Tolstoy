from __future__ import annotations

from typing import Any

import httpx

from app.ai.cost import make_spend_record
from app.config import load_settings, save_settings
from app.engines.context_compiler import estimate_tokens
from app.models.schemas import AppSettings, ProviderConfig


class AIProviderError(RuntimeError):
    pass


async def detect_ollama(base_url: str = "http://localhost:11434") -> dict[str, Any]:
    url = base_url.rstrip("/") + "/api/tags"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                return {"available": True, "base_url": base_url, "models": models}
            return {"available": False, "base_url": base_url, "models": [], "error": f"HTTP {resp.status_code}"}
    except Exception as exc:
        return {"available": False, "base_url": base_url, "models": [], "error": str(exc)}


async def _call_provider(
    provider: ProviderConfig,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 2048,
) -> tuple[str, int, int]:
    """Returns (text, input_tokens, output_tokens)."""
    base = provider.base_url.rstrip("/")
    timeout = httpx.Timeout(90.0, connect=8.0)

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
            resp.raise_for_status()
            data = resp.json()
            text = data.get("message", {}).get("content", "")
            in_tok = int(data.get("prompt_eval_count") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(data.get("eval_count") or estimate_tokens(text))
            return text, in_tok, out_tok

    if provider.kind == "anthropic":
        if not provider.api_key:
            raise AIProviderError(f"API key missing for {provider.name}. Add it in Settings.")
        url = f"{base}/v1/messages"
        headers = {
            "x-api-key": provider.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content", [])
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            usage = data.get("usage", {})
            in_tok = int(usage.get("input_tokens") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(usage.get("output_tokens") or estimate_tokens(text))
            return text, in_tok, out_tok

    if provider.kind == "gemini":
        if not provider.api_key:
            raise AIProviderError(f"API key missing for {provider.name}. Add it in Settings.")
        url = f"{base}/models/{model}:generateContent?key={provider.api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            text = ""
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts)
            usage = data.get("usageMetadata", {})
            in_tok = int(usage.get("promptTokenCount") or estimate_tokens(system_prompt + user_prompt))
            out_tok = int(usage.get("candidatesTokenCount") or estimate_tokens(text))
            return text, in_tok, out_tok

    # OpenAI & OpenAI-compatible (OpenRouter, Fireworks, Together, LM Studio, custom)
    if provider.kind == "openai" and not provider.api_key:
        raise AIProviderError(f"API key missing for {provider.name}. Add it in Settings.")
    url = f"{base}/chat/completions"
    headers = {"content-type": "application/json"}
    if provider.api_key:
        headers["authorization"] = f"Bearer {provider.api_key}"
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
        resp.raise_for_status()
        data = resp.json()
        text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        in_tok = int(usage.get("prompt_tokens") or estimate_tokens(system_prompt + user_prompt))
        out_tok = int(usage.get("completion_tokens") or estimate_tokens(text))
        return text, in_tok, out_tok


async def test_provider_connection(provider: ProviderConfig, model: str | None = None) -> dict[str, Any]:
    target_model = model or provider.default_model
    try:
        if provider.kind == "ollama":
            det = await detect_ollama(provider.base_url)
            if not det["available"]:
                return {"ok": False, "provider_id": provider.id, "error": det.get("error", "Ollama unreachable")}
            models = det["models"]
            return {
                "ok": True,
                "provider_id": provider.id,
                "model": target_model,
                "models": models,
                "message": f"Ollama online ({len(models)} model(s) installed).",
            }
        text, in_tok, out_tok = await _call_provider(
            provider, target_model, "Respond briefly.", "Say OK.", temperature=0.0, max_tokens=16
        )
        return {
            "ok": True,
            "provider_id": provider.id,
            "model": target_model,
            "reply": text.strip()[:80],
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

    text, in_tok, out_tok = await _call_provider(
        provider=provider,
        model=routing.model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=routing.temperature,
        max_tokens=routing.max_tokens,
    )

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

    return {
        "text": text,
        "provider_id": provider.id,
        "model": routing.model,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cost_usd": rec.cost_usd,
    }
