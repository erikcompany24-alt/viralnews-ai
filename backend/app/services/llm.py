"""Cliente de IA de texto (Anthropic Claude) con salida estructurada validada por Pydantic."""
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMNotConfigured(Exception):
    pass


class LLMRefused(Exception):
    pass


def is_configured() -> bool:
    return bool(get_settings().anthropic_api_key)


def _client() -> anthropic.Anthropic:
    s = get_settings()
    if not s.anthropic_api_key:
        raise LLMNotConfigured("IA de texto pendiente de configuración: falta ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=4, timeout=600)


def structured(prompt: str, schema: type[T], system: str, fast: bool = False, effort: str = "medium",
               max_tokens: int = 16000) -> T:
    s = get_settings()
    model = s.llm_model_fast if fast else s.llm_model
    kwargs = dict(
        model=model, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema, output_config={"effort": effort},
    )
    client = _client()
    if model.startswith(("claude-opus-5", "claude-sonnet-5-5", "claude-fable")):
        # reintento automático en otro modelo si el clasificador de seguridad rechaza (p. ej. noticias de sucesos)
        resp = client.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        resp = client.beta.messages.parse(**kwargs)
    if resp.stop_reason == "refusal":
        raise LLMRefused("El modelo rechazó la petición")
    if resp.parsed_output is None:
        raise ValueError(f"Respuesta sin JSON válido (stop_reason={resp.stop_reason})")
    return resp.parsed_output
