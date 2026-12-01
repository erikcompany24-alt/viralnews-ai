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


def test_retired_groq_model_falls_back(keys, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "groq_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(s, "llm_provider", "groq")
    monkeypatch.setattr(s, "gemini_api_key", "")
    used = []

    def fake_post(url, headers, body):
        used.append(body["model"])
        if body["model"] == "llama-3.3-70b-versatile":
            raise RuntimeError('HTTP 404: {"error":{"code":"model_not_found"}}')
        return {"choices": [{"message": {"content": '{"ok": true, "items": []}'}}]}
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.structured("hola", Out, "sys").ok
    assert used == ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]


def test_hard_error_moves_to_next_provider_and_reports_all(keys, monkeypatch):
    def fake_post(url, headers, body):
        raise RuntimeError("HTTP 400: clave no válida")
    monkeypatch.setattr(llm, "_post", fake_post)
    with pytest.raises(RuntimeError) as e:
        llm.structured("hola", Out, "sys")
    assert "gemini:" in str(e.value) and "groq:" in str(e.value)


def test_gemini_overloaded_tries_next_model(keys, monkeypatch):
    used = []

    def fake_post(url, headers, body):
        used.append(url)
        if "gemini-flash-latest" in url:
            raise llm._Retryable('HTTP 503: {"status": "UNAVAILABLE"}')
        return {"candidates": [{"content": {"parts": [{"text": '{"ok": true, "items": []}'}]}, "finishReason": "STOP"}]}
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.structured("hola", Out, "sys").ok
    assert "gemini-flash-lite-latest" in used[1]


def test_groq_waits_on_tpm_and_retries_without_strict_json(keys, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "")
    monkeypatch.setattr(s, "groq_model", "openai/gpt-oss-120b")
    slept, bodies = [], []
    monkeypatch.setattr(llm.time, "sleep", lambda x: slept.append(x))

    def fake_post(url, headers, body):
        bodies.append(body)
        if len(bodies) == 1:
            raise llm._Retryable("HTTP 429: Rate limit reached on tokens per minute (TPM). Please try again in 5.445s.")
        if len(bodies) == 2:
            raise RuntimeError('HTTP 400: {"error":{"code":"json_validate_failed"}}')
        return {"choices": [{"message": {"content": 'Aquí va: {"ok": true, "items": ["x"]}'}}]}
    monkeypatch.setattr(llm, "_post", fake_post)
    out = llm.structured("hola", Out, "sys")
    assert out.items == ["x"] and slept and slept[0] > 5
    assert "response_format" in bodies[1] and "response_format" not in bodies[2]
    assert bodies[0]["reasoning_effort"] == "low" and bodies[0]["max_completion_tokens"] == 4096
