"""IA de texto con salida estructurada (validada con Pydantic).

Proveedores (configurables desde el panel):
  gemini     Google Gemini — tiene plan GRATUITO (Google AI Studio) con límites diarios
  groq       Groq (modelos abiertos tipo Llama) — plan GRATUITO con límites por minuto/día
  anthropic  Claude — de pago, la mejor calidad
Con LLM_PROVIDER=auto se usa el primero configurado y, si da error de límite o caída,
se pasa automáticamente al siguiente."""
import json
import re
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


class _ModelGone(Exception):
    """Este modelo no sirve ahora (retirado, saturado o sin cuota gratis): probar el siguiente."""


def _models(primary: str, fallbacks: list[str]) -> list[str]:
    return [primary] + [m for m in fallbacks if m != primary]


GEMINI_FALLBACKS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
GROQ_FALLBACKS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
_WAIT_RE = re.compile(r"try again in ([0-9.]+)\s*(ms|s)", re.I)


def _wait_hint(msg: str) -> float | None:
    m = _WAIT_RE.search(msg)
    if not m:
        return None
    v = float(m.group(1))
    return v / 1000 if m.group(2).lower() == "ms" else v


def _try_models(models, call):
    """Prueba los modelos en orden. Si uno está retirado (404), saturado (503) o sin cuota, pasa al siguiente.
    Si el proveedor pide esperar unos segundos (límite por minuto), espera y repite ese modelo."""
    errs = []
    for m in models:
        for _ in range(3):
            try:
                return call(m)
            except _Retryable as e:
                msg = str(e)
                wait = _wait_hint(msg)
                if "HTTP 429" in msg and wait is not None and wait <= 65:
                    errs.append(f"{m}: límite por minuto, espero {wait:.0f}s")
                    time.sleep(wait + 1)
                    continue
                errs.append(f"{m}: {msg[:250]}")
                break
            except RuntimeError as e:
                msg = str(e)
                if msg.startswith(("HTTP 404", "HTTP 400")) and ("model" in msg.lower() or "json_validate_failed" in msg):
                    errs.append(f"{m}: {msg[:250]}")
                    break
                raise
    raise _Retryable(" | ".join(errs)[:1200])


def _gemini_text(prompt, system, max_tokens=16000):
    s = get_settings()
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8, "maxOutputTokens": max_tokens}}
    data = _try_models(_models(s.gemini_model, GEMINI_FALLBACKS), lambda m: _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", {"x-goog-api-key": s.gemini_api_key}, body))
    cand = (data.get("candidates") or [{}])[0]
    if cand.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
        raise LLMRefused("Gemini bloqueó la respuesta por sus filtros de seguridad")
    return "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))


def _groq_body(model, prompt, system):
    # El plan gratuito de Groq limita los tokens por minuto (~8000): pedimos un máximo moderado de salida
    # y razonamiento bajo en los modelos gpt-oss para que el JSON quepa entero.
    body = {"model": model, "temperature": 0.7, "max_completion_tokens": 4096,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"
    return body


def _groq_text(prompt, system, max_tokens=16000):
    s = get_settings()
    url, headers = "https://api.groq.com/openai/v1/chat/completions", {"Authorization": f"Bearer {s.groq_api_key}"}

    def call(m):
        body = _groq_body(m, prompt, system)
        try:
            return _post(url, headers, {**body, "response_format": {"type": "json_object"}})
        except RuntimeError as e:
            if "json_validate_failed" not in str(e):
                raise
            return _post(url, headers, body)  # sin modo JSON estricto: validamos nosotros con Pydantic
    data = _try_models(_models(s.groq_model, GROQ_FALLBACKS), call)
    return data["choices"][0]["message"]["content"] or ""


def _json_provider(fn, prompt, schema, system):
    full = prompt + _schema_prompt(schema)
    last_err = None
    for _ in range(2):
        text = fn(full if last_err is None else full + f"\n\nTu respuesta anterior no era válida ({last_err}). Corrígela.", system)
        text = text.strip()
        if "```" in text:
            text = text.split("```", 2)[1].removeprefix("json").strip() if text.count("```") >= 2 else text.replace("```", "")
        i, j = text.find("{"), text.rfind("}")
        if i > 0 and j > i:
            text = text[i:j + 1]
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            last_err = str(e)[:600]
    raise ValueError(f"La IA no devolvió un JSON válido: {last_err}")


def structured(prompt: str, schema: type[T], system: str, fast: bool = False, effort: str = "medium",
               max_tokens: int = 16000, rounds: int = 3) -> T:
    """Prueba cada proveedor configurado. Si todos fallan por saturación o límites temporales,
    espera (30 s, luego 90 s) y lo vuelve a intentar antes de rendirse."""
    providers = configured_providers()
    if not providers:
        raise LLMNotConfigured("IA de texto pendiente de configuración: añade una clave de Gemini (gratis), Groq (gratis) o Claude")
    errors = []
    for rnd in range(rounds):
        transient = False
        for p in providers:
            try:
                if p == "anthropic":
                    return _anthropic(prompt, schema, system, fast, effort, max_tokens)
                if p == "gemini":
                    return _json_provider(_gemini_text, prompt, schema, system)
                return _json_provider(_groq_text, prompt, schema, system)
            except _Retryable as e:
                transient = True
                errors.append(f"{p}: {e}")
            except (LLMNotConfigured, LLMRefused):
                raise
            except Exception as e:  # error no recuperable en este proveedor: probamos el siguiente
                errors.append(f"{p}: {e}")
        if not transient or rnd == rounds - 1:
            break
        time.sleep(30 if rnd == 0 else 90)
    raise RuntimeError("Todos los proveedores de IA fallaron: " + " | ".join(errors)[-1500:])


def image_matches(image_path: str, scene_text: str, entity: str = "") -> int | None:
    """Puntúa de 0 a 10 si una imagen encaja con lo que se narra en la escena (Gemini con visión, gratis).
    Devuelve None si no se puede comprobar (sin clave de Gemini o error): en ese caso no se bloquea nada."""
    import base64
    import io

    from PIL import Image
    s = get_settings()
    if not s.gemini_api_key:
        return None
    try:
        img = Image.open(image_path).convert("RGB")
        img.thumbnail((512, 512))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        b64 = base64.b64encode(buf.getvalue()).decode()
    except Exception:  # noqa: BLE001
        return None
    who = f" La escena trata de «{entity}»: si la imagen muestra claramente a otra persona o lugar distinto, puntúa 0." if entity else ""
    prompt = ("Eres editor de vídeo de un canal de noticias. Esta imagen se mostrará mientras el narrador dice: "
              f"«{scene_text[:500]}».{who} ¿Encaja la imagen con lo que se dice? Una imagen genérica pero coherente "
              "(p. ej. un hospital cuando se habla de sanidad) vale 6-7; una imagen sin relación, engañosa, de croma, "
              "con marcas de agua o texto que contradiga, vale 0-3. Responde solo JSON: {\"score\": <0-10>, \"reason\": \"...\"}")
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/jpeg", "data": b64}}, {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0, "maxOutputTokens": 200}}
    for m in ("gemini-flash-lite-latest", "gemini-flash-latest", "gemini-2.5-flash-lite"):
        try:
            data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                         {"x-goog-api-key": s.gemini_api_key}, body)
            parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts", [])
            txt = "".join(p.get("text", "") for p in parts)
            i, j = txt.find("{"), txt.rfind("}")
            return max(0, min(10, int(json.loads(txt[i:j + 1])["score"])))
        except Exception:  # noqa: BLE001
            continue
    return None
