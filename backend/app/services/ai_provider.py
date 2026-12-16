import asyncio
import base64
import json
import logging
import time
from pathlib import Path
from typing import Any, AsyncIterator

import httpx

from app.config import BASE_DIR, settings
from app.models import EconomyRecommendationOut, EconomyRequest

logger = logging.getLogger("cs2_copilot")

_SHARED_HTTP_CLIENT: httpx.AsyncClient | None = None
_MODELS_CACHE: dict[str, Any] = {"ts": 0.0, "provider": "", "models": []}
_MODELS_TTL_SEC = 600.0


def _get_http_client() -> httpx.AsyncClient:
    """Returns a shared persistent AsyncClient with keep-alive connection pooling."""
    global _SHARED_HTTP_CLIENT
    if _SHARED_HTTP_CLIENT is None or _SHARED_HTTP_CLIENT.is_closed:
        _SHARED_HTTP_CLIENT = httpx.AsyncClient(
            timeout=25.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _SHARED_HTTP_CLIENT


async def _post_with_retry(url: str, *, headers: dict[str, str], json_payload: dict[str, Any]) -> httpx.Response:
    """Posts JSON using the pooled HTTP client with 1 lightweight retry on 429/503."""
    client = _get_http_client()
    res = await client.post(url, headers=headers, json=json_payload)
    if res.status_code in (429, 503):
        await asyncio.sleep(0.8)
        res = await client.post(url, headers=headers, json=json_payload)
    res.raise_for_status()
    return res


async def list_available_ai_models() -> dict[str, Any]:
    """Lists models accessible by the active API key with a 10-minute in-memory TTL cache."""
    provider = settings.ai_provider.lower().strip()
    now = time.monotonic()
    if (
        _MODELS_CACHE["models"]
        and _MODELS_CACHE["provider"] == provider
        and (now - float(_MODELS_CACHE["ts"])) < _MODELS_TTL_SEC
    ):
        return {
            "provider": provider,
            "active_model": settings.ai_model,
            "cached": True,
            "models": _MODELS_CACHE["models"],
        }

    models: list[dict[str, str]] = []

    if provider == "gemini" and settings.gemini_api_key:
        try:
            client = _get_http_client()
            res = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": settings.gemini_api_key},
            )
            res.raise_for_status()
            for m in res.json().get("models", []):
                name = str(m.get("name", "")).replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                if (
                    "generateContent" in methods
                    and "gemini" in name
                    and not any(
                        skip in name
                        for skip in ("tts", "image", "transcribe", "robotics", "computer-use", "nano-banana")
                    )
                ):
                    models.append(
                        {
                            "id": name,
                            "display_name": str(m.get("displayName") or name),
                        }
                    )
        except Exception as exc:
            logger.warning("list_gemini_models_failed error=%s", exc)

    if not models:
        models = [
            {"id": settings.ai_model, "display_name": settings.ai_model},
            {"id": "gemini-flash-lite-latest", "display_name": "Gemini Flash-Lite Latest"},
            {"id": "gemini-flash-latest", "display_name": "Gemini Flash Latest"},
            {"id": "gemini-2.5-flash", "display_name": "Gemini 2.5 Flash"},
            {"id": "gemini-2.5-pro", "display_name": "Gemini 2.5 Pro"},
        ]
        seen: set[str] = set()
        models = [m for m in models if not (m["id"] in seen or seen.add(m["id"]))]
    else:
        _MODELS_CACHE["ts"] = now
        _MODELS_CACHE["provider"] = provider
        _MODELS_CACHE["models"] = models

    return {
        "provider": provider,
        "active_model": settings.ai_model,
        "cached": False,
        "models": models,
    }


def set_active_ai_model(model_id: str) -> dict[str, Any]:
    """Updates active AI model in runtime settings and persists AI_MODEL to .env if present."""
    cleaned = model_id.strip()
    if not cleaned:
        raise ValueError("Model ID cannot be empty")
    settings.ai_model = cleaned

    env_path = Path(BASE_DIR) / ".env"
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
        updated = False
        out_lines: list[str] = []
        for line in lines:
            if line.startswith("AI_MODEL="):
                out_lines.append(f"AI_MODEL={cleaned}")
                updated = True
            else:
                out_lines.append(line)
        if not updated:
            out_lines.append(f"AI_MODEL={cleaned}")
        env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    return {"provider": settings.ai_provider, "active_model": settings.ai_model}


def ai_status() -> dict[str, Any]:
    provider = settings.ai_provider.lower().strip()
    configured = False
    if provider == "openai":
        configured = bool(settings.openai_api_key)
    elif provider == "gemini":
        configured = bool(settings.gemini_api_key)
    elif provider == "openrouter":
        configured = bool(settings.openrouter_api_key)
    elif provider == "anthropic":
        configured = bool(settings.anthropic_api_key)
    elif provider == "ollama":
        configured = True

    return {
        "ai_provider": provider,
        "ai_model": settings.ai_model,
        "ai_vision_model": settings.ai_vision_model,
        "ai_configured": configured,
        "offline_mode": not configured,
    }


def _resolve_openai_compat() -> tuple[str, str, str]:
    provider = settings.ai_provider.lower().strip()
    if provider == "openrouter":
        return settings.openrouter_base_url.rstrip("/"), settings.openrouter_api_key, settings.ai_model
    if provider == "ollama":
        return settings.ollama_base_url.rstrip("/"), "ollama", settings.ai_model
    return "https://api.openai.com/v1", settings.openai_api_key, settings.ai_model


async def _call_llm_json(
    system_prompt: str,
    user_content: Any,
    model_override: str | None = None,
    max_tokens: int = 2400,
    response_schema: dict[str, Any] | None = None,
    vision_image: tuple[str, str] | None = None,
) -> dict[str, Any] | None:
    """Provider-agnostic structured JSON LLM call (Gemini, OpenAI, OpenRouter, Ollama, Anthropic)."""
    status = ai_status()
    if not status["ai_configured"]:
        return None

    provider = status["ai_provider"]
    user_text = user_content if isinstance(user_content, str) else json.dumps(user_content, ensure_ascii=False)

    try:
        if provider == "gemini":
            model = model_override or settings.ai_model or "gemini-flash-lite-latest"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            headers = {
                "x-goog-api-key": settings.gemini_api_key,
                "Content-Type": "application/json",
            }
            parts: list[dict[str, Any]] = [{"text": user_text}]
            if vision_image is not None:
                mime_type, b64 = vision_image
                parts.append({"inlineData": {"mimeType": mime_type, "data": b64}})
            gen_cfg: dict[str, Any] = {
                "responseMimeType": "application/json",
                "temperature": 0.2,
                "maxOutputTokens": max_tokens,
            }
            if response_schema is not None:
                gen_cfg["responseSchema"] = response_schema
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": gen_cfg,
            }
            res = await _post_with_retry(url, headers=headers, json_payload=payload)
            data = res.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)

        if provider == "anthropic":
            model = model_override or settings.ai_model
            headers = {
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            anth_content: Any = user_text
            if vision_image is not None:
                mime_type, b64 = vision_image
                anth_content = [
                    {"type": "image", "source": {"type": "base64", "media_type": mime_type, "data": b64}},
                    {"type": "text", "text": user_text},
                ]
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "system": system_prompt + "\nRespond ONLY with valid JSON, no markdown fences.",
                "messages": [{"role": "user", "content": anth_content}],
            }
            res = await _post_with_retry(
                "https://api.anthropic.com/v1/messages", headers=headers, json_payload=payload
            )
            text = res.json()["content"][0]["text"]
            return json.loads(text)

        # OpenAI / OpenRouter / Ollama compatible endpoint
        base_url, api_key, default_model = _resolve_openai_compat()
        model = model_override or default_model
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        oai_content: Any = user_text
        if vision_image is not None:
            mime_type, b64 = vision_image
            oai_content = [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
            ]
        payload = {
            "model": model,
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": oai_content},
            ],
        }
        res = await _post_with_retry(
            f"{base_url}/chat/completions", headers=headers, json_payload=payload
        )
        content = res.json()["choices"][0]["message"]["content"]
        return json.loads(content)
    except Exception as exc:
        logger.warning("llm_call_failed provider=%s error=%s", provider, exc)
        return None


async def stream_llm_text(
    system_prompt: str,
    user_content: Any,
    model_override: str | None = None,
    max_tokens: int = 1024,
) -> AsyncIterator[str]:
    """Streams plain-text/markdown tokens from Gemini or OpenAI-compatible providers."""
    status = ai_status()
    if not status["ai_configured"]:
        return

    provider = status["ai_provider"]
    user_text = user_content if isinstance(user_content, str) else json.dumps(user_content, ensure_ascii=False)
    client = _get_http_client()

    try:
        if provider == "gemini":
            model = model_override or settings.ai_model or "gemini-flash-lite-latest"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
            headers = {
                "x-goog-api-key": settings.gemini_api_key,
                "Content-Type": "application/json",
            }
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_text}]}],
                "generationConfig": {"temperature": 0.25, "maxOutputTokens": max_tokens},
            }
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(raw)
                        parts = chunk.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        for pt in parts:
                            txt = pt.get("text")
                            if txt:
                                yield str(txt)
                    except Exception:
                        continue
            return

        if provider in ("openai", "openrouter", "ollama"):
            base_url, api_key, default_model = _resolve_openai_compat()
            model = model_override or default_model
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": model,
                "stream": True,
                "temperature": 0.25,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                ],
            }
            async with client.stream("POST", f"{base_url}/chat/completions", headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(raw)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content")
                        if delta:
                            yield str(delta)
                    except Exception:
                        continue
    except Exception as exc:
        logger.warning("llm_stream_failed provider=%s error=%s", provider, exc)


async def enrich_economy_with_ai(
    req: EconomyRequest,
    baseline: EconomyRecommendationOut,
    pro_meta: dict[str, Any] | None,
    player_weapons: list[dict[str, Any]],
) -> EconomyRecommendationOut:
    """
    Uses the configured LLM to refine the Freeze Time economy & tactical decision
    combining round/score/loss-bonus, FACEIT Top Performer meta, and player stats.
    Falls back gracefully to `baseline` if AI is not configured or errors out.
    """
    system_prompt = (
        "És um treinador tático de Counter-Strike 2 (nível FACEIT Challenger / Pro). "
        "Recebes o estado da ronda (mapa, lado, dinheiro, ronda, score, loss bonus), "
        "o meta dos melhores performers da FACEIT e as estatísticas reais do jogador. "
        "Devolve APENAS um objeto JSON válido com as chaves: "
        "primary_weapon (string), secondary_weapon (string), armor (string), "
        "utility_loadout (array of strings), recommended_position (string), "
        "priority_utility (string), reasoning_pt (string curta e direta em português de Portugal)."
    )
    user_payload = json.dumps(
        {
            "round_context": req.model_dump(),
            "baseline_plan": baseline.model_dump(),
            "faceit_top_meta": pro_meta,
            "player_top_weapons": player_weapons[:5],
        },
        ensure_ascii=False,
    )

    try:
        data = await _call_llm_json(system_prompt, user_payload)
        if not data:
            return baseline
        return baseline.model_copy(
            update={
                "primary_weapon": str(data.get("primary_weapon") or baseline.primary_weapon),
                "secondary_weapon": str(data.get("secondary_weapon") or baseline.secondary_weapon),
                "armor": str(data.get("armor") or baseline.armor),
                "utility_loadout": list(data.get("utility_loadout") or baseline.utility_loadout),
                "recommended_position": str(data.get("recommended_position") or baseline.recommended_position),
                "priority_utility": str(data.get("priority_utility") or baseline.priority_utility),
                "reasoning_pt": str(data.get("reasoning_pt") or baseline.reasoning_pt),
                "source": "llm",
            }
        )
    except Exception:
        return baseline


async def catalog_screenshot_with_vision(
    image_bytes: bytes, mime_type: str = "image/png", map_hint: str | None = None
) -> dict[str, Any]:
    """
    Uses a multimodal Vision LLM to identify map, side, utility type, origin/destination callouts,
    throw type, and PT instructions from a CS2 practice screenshot.
    """
    status = ai_status()
    if not status["ai_configured"]:
        return {
            "status": "not_configured",
            "message_pt": (
                f"Provider IA '{status['ai_provider']}' sem API key no .env. "
                "Configura OPENAI_API_KEY, OPENROUTER_API_KEY ou AI_PROVIDER=ollama no .env."
            ),
        }

    b64 = base64.b64encode(image_bytes).decode("ascii")

    system_prompt = (
        "És um analista de Counter-Strike 2. Analisa o screenshot de treino de utilitários e "
        "devolve APENAS JSON válido com as chaves: "
        "map_slug (mirage|inferno|dust2|ancient|anubis|nuke|train), "
        "side (CT|TR), utility_type (SMOKE|MOLOTOV|FLASH|HE), "
        "from_callout (EN FACEIT name), to_callout (EN FACEIT name), "
        "throw_type (JUMPTHROW|W_JUMPTHROW|LEFT_CLICK|RIGHT_CLICK|LEFT_RIGHT_CLICK|RUNNING|WALK_JUMPTHROW), "
        "title (string em PT), instructions_pt (string curta e prática em PT)."
    )
    prompt_text = f"Identifica esta lineup de CS2.{f' Dica de mapa: {map_hint}.' if map_hint else ''}"

    result = await _call_llm_json(
        system_prompt,
        prompt_text,
        model_override=settings.ai_vision_model,
        max_tokens=1024,
        vision_image=(mime_type, b64),
    )
    return {"status": "ok", "suggestion": result}
