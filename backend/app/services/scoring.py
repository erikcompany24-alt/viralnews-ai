"""Algoritmo de puntuación viral (0-100).

Componentes (0-1):
  velocity   crecimiento de medios/engagement entre rastreos (detecta noticias que *empiezan* a crecer)
  interest   cobertura: nº de medios distintos + coincidencia con tendencias (Google Trends, YouTube, Reddit)
  recency    frescura de la primera publicación
  emotion    impacto emocional (léxico; la IA lo refina al analizar)
  visual     potencial visual (la IA lo estima; 0.5 por defecto)
  virality   engagement social normalizado
Se multiplica por el peso de la categoría (prioridades del usuario + lo aprendido por el optimizador)."""
from datetime import datetime, timedelta, timezone

from app.models import Story
from app.services.text_utils import emotion_lexicon_score

WEIGHTS = {"velocity": 0.22, "interest": 0.18, "recency": 0.17, "emotion": 0.15, "visual": 0.13, "virality": 0.15}


def _aware(dt):
    if dt and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def velocity(story: Story, now: datetime) -> float:
    snaps = story.snapshots or []
    if len(snaps) < 2:
        # recién detectada: si ya hay varias fuentes en poco tiempo es crecimiento rápido
        age_h = max(0.25, (now - _aware(story.first_seen)).total_seconds() / 3600)
        return min(1.0, (story.source_count + story.trend_signals) / (3 * age_h + 2))
    recent = [s for s in snaps if now - datetime.fromisoformat(s["t"]) <= timedelta(hours=2)]
    base = recent[0] if recent else snaps[-2]
    last = snaps[-1]
    hours = max(0.25, (datetime.fromisoformat(last["t"]) - datetime.fromisoformat(base["t"])).total_seconds() / 3600)
    d_src = (last["sources"] - base["sources"]) / hours
    d_eng = (last.get("engagement", 0) - base.get("engagement", 0)) / max(1.0, base.get("engagement", 0) or 1) / hours
    return max(0.0, min(1.0, d_src / 3 + min(0.5, d_eng / 2)))


def recency(story: Story, now: datetime, max_age_h: float) -> float:
    pub = _aware(story.earliest_published) or _aware(story.first_seen)
    age_h = max(0.0, (now - pub).total_seconds() / 3600)
    if age_h <= 2:
        return 1.0
    return max(0.0, 1 - (age_h - 2) / max(1.0, max_age_h - 2))


def category_multiplier(category: str, config: dict, learned: dict) -> float:
    m = 1.0
    if category in config.get("priority_categories", []):
        m *= 1.15
    m *= float((learned.get("category_weights") or {}).get(category, 1.0))
    return m


def score_story(story: Story, config: dict, learned: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    ai = story.ai_analysis or {}
    text = f"{story.title} {story.summary}"
    comps = {
        "velocity": velocity(story, now),
        "interest": min(1.0, max(0, story.source_count - 1) / 5 + 0.15 * story.trend_signals),
        "recency": recency(story, now, config.get("max_story_age_hours", 24)),
        "emotion": emotion_lexicon_score(text),
        "visual": 0.5,
        "virality": min(1.0, story.engagement / 500) if story.engagement else 0.0,
    }
    if ai:
        # la IA aporta juicio editorial; se mezcla con las señales objetivas
        comps["emotion"] = 0.3 * comps["emotion"] + 0.7 * ai.get("emotional_impact", 5) / 10
        comps["visual"] = ai.get("visual_potential", 5) / 10
        comps["interest"] = 0.5 * comps["interest"] + 0.5 * ai.get("public_interest", 5) / 10
        comps["virality"] = max(comps["virality"], 0.6 * ai.get("viral_potential", 5) / 10)
    base = sum(WEIGHTS[k] * v for k, v in comps.items())
    mult = category_multiplier(story.category, config, learned)
    total = max(0.0, min(100.0, 100 * base * mult))
    comps = {k: round(v, 3) for k, v in comps.items()}
    comps["category_multiplier"] = round(mult, 3)
    story.scores = comps
    story.score = round(total, 1)
    return comps
