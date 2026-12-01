"""IA de texto con salida estructurada (validada con Pydantic).

Proveedores (configurables desde el panel):
  gemini     Google Gemini — tiene plan GRATUITO (Google AI Studio) con límites diarios
  groq       Groq (modelos abiertos tipo Llama) — plan GRATUITO con límites por minuto/día
  anthropic  Claude — de pago, la mejor calidad
Con LLM_PROVIDER=auto se usa el primero configurado y, si da error de límite o caída,
se pasa automáticamente al siguiente."""
import json
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMNotConfigured(Exception):
    pass


class LLMRefused(Exception):
    pass


class _Retryable(Exception):
    pass


def configured_providers() -> list[str]:
    s = get_settings()
    avail = {"anthropic": bool(s.anthropic_api_key), "gemini": bool(s.gemini_api_key), "groq": bool(s.groq_api_key)}
    pref = (s.llm_provider or "auto").lower()
    order = ["anthropic", "gemini", "groq"]
    if pref in order:
        order = [pref] + [p for p in order if p != pref]
    return [p for p in order if avail[p]]


def is_configured() -> bool:
    return bool(configured_providers())


def describe() -> str:
    p = configured_providers()
    s = get_settings()
    names = {"anthropic": f"Claude ({s.llm_model})", "gemini": f"Gemini ({s.gemini_model})", "groq": f"Groq ({s.groq_model})"}
    return " → ".join(names[x] for x in p) if p else "sin configurar"


def _schema_prompt(schema: type[BaseModel]) -> str:
    return ("\n\nResponde ÚNICAMENTE con un objeto JSON válido (sin texto adicional ni ```) que cumpla este JSON Schema:\n"
            + json.dumps(schema.model_json_schema(), ensure_ascii=False))


def _anthropic(prompt, schema, system, fast, effort, max_tokens):
    import anthropic
    s = get_settings()
    model = s.llm_model_fast if fast else s.llm_model
    client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=4, timeout=600)
    kwargs = dict(model=model, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": prompt}],
                  output_format=schema, output_config={"effort": effort})
    try:
        if model.startswith(("claude-opus-5", "claude-sonnet-5-5", "claude-fable")):
            resp = client.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            resp = client.beta.messages.parse(**kwargs)
    except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as e:
        raise _Retryable(str(e))
    if resp.stop_reason == "refusal":
        raise LLMRefused("El modelo rechazó la petición")
    if resp.parsed_output is None:
        raise ValueError(f"Respuesta sin JSON válido (stop_reason={resp.stop_reason})")
    return resp.parsed_output


def _post(url, headers, body):
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=180)
    except httpx.HTTPError as e:
        raise _Retryable(str(e))
    if r.status_code in (429, 500, 502, 503, 504):
        raise _Retryable(f"HTTP {r.status_code}: {r.text[:300]}")
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    return r.json()


def _gemini_text(prompt, system):
    s = get_settings()
    data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent",
                 {"x-goog-api-key": s.gemini_api_key},
                 {"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8, "maxOutputTokens": 16000}})
    cand = (data.get("candidates") or [{}])[0]
    if cand.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
        raise LLMRefused("Gemini bloqueó la respuesta por sus filtros de seguridad")
    return "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))


def _groq_text(prompt, system):
    s = get_settings()
    data = _post("https://api.groq.com/openai/v1/chat/completions", {"Authorization": f"Bearer {s.groq_api_key}"},
                 {"model": s.groq_model, "temperature": 0.7, "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
    return data["choices"][0]["message"]["content"]


def _json_provider(fn, prompt, schema, system):
    full = prompt + _schema_prompt(schema)
    last_err = None
    for _ in range(2):
        text = fn(full if last_err is None else full + f"\n\nTu respuesta anterior no era válida ({last_err}). Corrígela.", system)
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            last_err = str(e)[:600]
    raise ValueError(f"La IA no devolvió un JSON válido: {last_err}")


def structured(prompt: str, schema: type[T], system: str, fast: bool = False, effort: str = "medium",
               max_tokens: int = 16000) -> T:
    providers = configured_providers()
    if not providers:
        raise LLMNotConfigured("IA de texto pendiente de configuración: añade una clave de Gemini (gratis), Groq (gratis) o Claude")
    errors = []
    for p in providers:
        for attempt in range(2):
            try:
                if p == "anthropic":
                    return _anthropic(prompt, schema, system, fast, effort, max_tokens)
                if p == "gemini":
                    return _json_provider(_gemini_text, prompt, schema, system)
                return _json_provider(_groq_text, prompt, schema, system)
            except _Retryable as e:
                errors.append(f"{p}: {e}")
                time.sleep(5 * (attempt + 1))
    raise RuntimeError("Todos los proveedores de IA fallaron o alcanzaron su límite gratuito: " + " | ".join(errors)[:1500])
