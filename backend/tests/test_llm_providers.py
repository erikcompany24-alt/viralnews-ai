"""Proveedores de IA gratuitos: parseo de JSON, reintento si el JSON no es válido y cambio automático de proveedor."""
import pytest
from pydantic import BaseModel

from app.config import get_settings
from app.services import llm


class Out(BaseModel):
    ok: bool
    items: list[str]


@pytest.fixture
def keys(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "anthropic_api_key", "")
    monkeypatch.setattr(s, "gemini_api_key", "g")
    monkeypatch.setattr(s, "groq_api_key", "q")
    monkeypatch.setattr(s, "llm_provider", "auto")
    monkeypatch.setattr(llm.time, "sleep", lambda *_: None)


def test_gemini_parses_and_retries_invalid_json(keys, monkeypatch):
    calls = []

    def fake_post(url, headers, body):
        calls.append(body)
        text = "esto no es json" if len(calls) == 1 else '```json\n{"ok": true, "items": ["a"]}\n```'
        return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}
    monkeypatch.setattr(llm, "_post", fake_post)
    out = llm.structured("hola", Out, "sys")
    assert out.ok and out.items == ["a"] and len(calls) == 2
    assert "JSON Schema" in calls[0]["contents"][0]["parts"][0]["text"]


def test_fallback_to_groq_on_rate_limit(keys, monkeypatch):
    def fake_post(url, headers, body):
        if "generativelanguage" in url:
            raise llm._Retryable("HTTP 429")
        return {"choices": [{"message": {"content": '{"ok": false, "items": []}'}}]}
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.structured("hola", Out, "sys").ok is False
    assert llm.configured_providers() == ["gemini", "groq"]


def test_not_configured(monkeypatch):
    s = get_settings()
    for k in ("anthropic_api_key", "gemini_api_key", "groq_api_key"):
        monkeypatch.setattr(s, k, "")
    with pytest.raises(llm.LLMNotConfigured):
        llm.structured("x", Out, "y")
