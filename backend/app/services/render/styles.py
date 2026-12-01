"""Estilos visuales. Cada vídeo combina un estilo base con variaciones aleatorias
(transiciones, movimiento de cámara, tamaño de subtítulos...) para que ningún Short sea igual."""
import os
import random
from pathlib import Path

FONT_DIR = Path(os.environ.get("FONT_DIR", Path(__file__).resolve().parents[3] / "fonts"))

FONT_FILES = {  # familia -> archivo (OFL, descargadas en el Dockerfile)
    "Anton": "Anton-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf",
}
FALLBACK_FONT = ("DejaVu Sans", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def font(family: str) -> tuple[str, str]:
    f = FONT_DIR / FONT_FILES.get(family, "")
    if family in FONT_FILES and f.exists():
        return family, str(f)
    return FALLBACK_FONT


BASE_STYLES = {
    "impacto": dict(highlight="#FFE600", accent="#FF2D2D", text="#FFFFFF", banner_bg="#FF2D2D", banner_text="#FFFFFF",
                    grad=("#1a0000", "#3d0a0a"), title_font="Anton", sub_font="Archivo Black"),
    "neon": dict(highlight="#00F0FF", accent="#FF2BD6", text="#FFFFFF", banner_bg="#111827", banner_text="#00F0FF",
                 grad=("#05010f", "#1b0b3a"), title_font="Bebas Neue", sub_font="Archivo Black"),
    "editorial": dict(highlight="#F5C542", accent="#F5C542", text="#FFFFFF", banner_bg="#0B0B0B", banner_text="#F5C542",
                      grad=("#0b0b0b", "#2a2a2a"), title_font="Bebas Neue", sub_font="Archivo Black"),
    "urgente": dict(highlight="#FFFFFF", accent="#E10600", text="#FFFFFF", banner_bg="#E10600", banner_text="#FFFFFF",
                    grad=("#200000", "#4a0000"), title_font="Anton", sub_font="Anton"),
    "pop": dict(highlight="#B6FF3B", accent="#8B5CF6", text="#FFFFFF", banner_bg="#8B5CF6", banner_text="#FFFFFF",
                grad=("#140726", "#2e0f5c"), title_font="Archivo Black", sub_font="Archivo Black"),
}

TRANSITIONS = ["fade", "slideleft", "slideup", "smoothleft", "smoothup", "circleopen", "wipeleft", "zoomin", "fadeblack", "radial", "hblur"]
MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "zoom_in_fast"]


def pick_style(video_id: int, enabled: list[str], learned_weights: dict | None = None) -> dict:
    rng = random.Random(video_id * 7919)
    names = [n for n in enabled if n in BASE_STYLES] or list(BASE_STYLES)
    weights = [float((learned_weights or {}).get(n, 1.0)) for n in names]
    # exploración: 20% de las veces se ignoran los pesos aprendidos
    name = rng.choice(names) if rng.random() < 0.2 else rng.choices(names, weights=weights)[0]
    base = dict(BASE_STYLES[name])
    return {
        "name": name, **base,
        "transitions": rng.sample(TRANSITIONS, 4),
        "transition_duration": rng.choice([0.25, 0.3, 0.4]),
        "motions": rng.sample(MOTIONS, 4),
        "zoom_strength": rng.choice([0.12, 0.18, 0.24]),
        "words_per_caption": rng.choice([2, 3, 3, 4]),
        "caption_size": rng.choice([84, 92, 100]),
        "caption_y": rng.choice([560, 640, 720]),
        "caption_upper": rng.random() < 0.6,
        "progress_bar": rng.random() < 0.7,
        "fill_mode": rng.choice(["cover", "blur"]),
        "grade": rng.choice(["none", "contrast", "warm", "cool"]),
        "seed": video_id,
    }
