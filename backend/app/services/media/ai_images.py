"""Generación de imágenes con IA (OpenAI Images). Las imágenes se marcan is_ai=True
y el vídeo muestra el rótulo 'RECREACIÓN GENERADA CON IA' en esas escenas."""
import base64

import httpx

from app.config import get_settings


class AINotConfigured(Exception):
    pass


def generate(prompt: str, dest) -> str:
    s = get_settings()
    if not s.openai_api_key:
        raise AINotConfigured("Imágenes IA pendientes de configuración: falta OPENAI_API_KEY")
    r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {s.openai_api_key}"},
                   json={"model": s.openai_image_model, "size": "1024x1536", "quality": "medium", "n": 1,
                         "prompt": prompt + ". Vertical composition, cinematic editorial illustration, no text, no logos, "
                                            "no real identifiable people."}, timeout=240)
    r.raise_for_status()
    item = r.json()["data"][0]
    if item.get("b64_json"):
        with open(dest, "wb") as f:
            f.write(base64.b64decode(item["b64_json"]))
    else:
        with httpx.stream("GET", item["url"], timeout=120) as rr, open(dest, "wb") as f:
            for ch in rr.iter_bytes():
                f.write(ch)
    return str(dest)
