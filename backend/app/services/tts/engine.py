"""Síntesis de voz con marcas de tiempo por palabra (para subtítulos sincronizados).

Proveedores:
  elevenlabs  — de pago, la voz más natural; devuelve alineación por carácter (sincronía exacta)
  openai      — de pago y barato (gpt-4o-mini-tts); sin marcas: se estiman y se ajustan a los silencios reales
  edge        — gratuito (voces neuronales de Microsoft Edge, es-ES Álvaro/Elvira); devuelve marcas por palabra.
                 Servicio no oficial: puede cambiar sin aviso. Recomendado sólo para empezar.
  piper       — gratuito y local (open source, sin Internet); sin marcas: se estiman
"""
import asyncio
import base64
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import get_settings
from app.services import ffmpeg_utils as ff


class TTSNotConfigured(Exception):
    pass


@dataclass
class Word:
    text: str
    start: float
    end: float


def provider_status() -> dict:
    s = get_settings()
    return {
        "elevenlabs": bool(s.elevenlabs_api_key),
        "openai": bool(s.openai_api_key),
        "edge": True,
        "piper": bool(shutil.which(s.piper_binary) and (s.piper_model_male or s.piper_model_female)),
    }


def _elevenlabs(text: str, voice_id: str, out_mp3: Path) -> list[Word]:
    s = get_settings()
    if not s.elevenlabs_api_key:
        raise TTSNotConfigured("ElevenLabs pendiente de configuración: falta ELEVENLABS_API_KEY")
    if not voice_id:
        raise TTSNotConfigured("ElevenLabs: elige un voice_id en Configuración > Voz")
    r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
                   headers={"xi-api-key": s.elevenlabs_api_key},
                   json={"text": text, "model_id": "eleven_multilingual_v2", "language_code": "es",
                         "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35, "use_speaker_boost": True}},
                   timeout=180)
    r.raise_for_status()
    data = r.json()
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data["alignment"]
    words, cur, start = [], "", None
    for ch, st, en in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                words.append(Word(cur, start, last_end))
            cur, start = "", None
            continue
        if start is None:
            start = st
        cur += ch
        last_end = en
    if cur:
        words.append(Word(cur, start, last_end))
    return words


def _openai(text: str, voice: str, out_mp3: Path) -> None:
    s = get_settings()
    if not s.openai_api_key:
        raise TTSNotConfigured("OpenAI TTS pendiente de configuración: falta OPENAI_API_KEY")
    r = httpx.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {s.openai_api_key}"},
                   json={"model": "gpt-4o-mini-tts", "voice": voice or "onyx", "input": text, "response_format": "mp3",
                         "instructions": "Narrador profesional de noticias digitales en español de España (acento peninsular, "
                                         "pronunciación castellana). Ritmo dinámico, entonación expresiva, energía alta pero creíble."},
                   timeout=180)
    r.raise_for_status()
    out_mp3.write_bytes(r.content)


def _edge(text: str, voice: str, out_mp3: Path) -> list[Word]:
    import edge_tts

    async def go():
        words = []
        comm = edge_tts.Communicate(text, voice or "es-ES-AlvaroNeural", rate="+8%", boundary="WordBoundary")
        with open(out_mp3, "wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    st = chunk["offset"] / 1e7
                    words.append(Word(chunk["text"], st, st + chunk["duration"] / 1e7))
        return words
    return asyncio.run(go())


def _piper(text: str, model: str, out_wav: Path) -> None:
    s = get_settings()
    if not shutil.which(s.piper_binary) or not model:
        raise TTSNotConfigured("Piper pendiente de configuración: instala piper y define PIPER_MODEL_MALE/FEMALE")
    p = subprocess.run([s.piper_binary, "--model", model, "--output_file", str(out_wav)], input=text, text=True,
                       capture_output=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-1000:])


def estimate_word_times(text: str, audio_path: str) -> list[Word]:
    """Reparte la duración real entre palabras (peso por longitud + pausas en puntuación) y
    ancla los finales de frase a los silencios detectados en el audio."""
    total = ff.duration(audio_path)
    tokens = text.split()
    weights = []
    for t in tokens:
        w = len(re.sub(r"\W", "", t)) + 2
        if re.search(r"[.!?…]$", t):
            w += 6
        elif re.search(r"[,;:]$", t):
            w += 3
        weights.append(w)
    sil = [(a, b) for a, b in ff.silences(audio_path, -38, 0.18) if b]
    lead = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    usable = total - lead
    scale = usable / sum(weights)
    words, t = [], lead
    for tok, w in zip(tokens, weights):
        dur = w * scale
        words.append(Word(tok, t, t + dur * 0.85))
        t += dur
    # anclar fin de frase al silencio más cercano
    sentence_ends = [i for i, tok in enumerate(tokens) if re.search(r"[.!?…]$", tok)]
    for i in sentence_ends:
        near = min(sil, key=lambda s: abs(s[0] - words[i].end), default=None)
        if near and abs(near[0] - words[i].end) < 0.6:
            shift = near[0] - words[i].end
            words[i].end += shift
    return words


def synthesize(text: str, provider: str, voice: str, workdir: Path) -> tuple[str, list[Word]]:
    workdir.mkdir(parents=True, exist_ok=True)
    raw = workdir / ("voice_raw.wav" if provider == "piper" else "voice_raw.mp3")
    if provider == "elevenlabs":
        words = _elevenlabs(text, voice, raw)
    elif provider == "openai":
        _openai(text, voice, raw)
        words = None
    elif provider == "edge":
        words = _edge(text, voice, raw)
    elif provider == "piper":
        _piper(text, voice, raw)
        words = None
    else:
        raise TTSNotConfigured(f"Proveedor de voz desconocido: {provider}")
    out = workdir / "voice.wav"
    # limpieza: mono 48 kHz, filtro paso alto, compresión suave para voz de locutor
    ff.run(["-i", str(raw), "-af", "highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,"
            "loudnorm=I=-16:TP=-1.5:LRA=7", "-ar", "48000", "-ac", "1", str(out)])
    if not words:
        words = estimate_word_times(text, str(out))
    return str(out), words
