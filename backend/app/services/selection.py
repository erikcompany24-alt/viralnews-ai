"""IA editorial: analiza las noticias candidatas y decide cuáles merecen vídeo."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.activity import log_event
from app.models import Story, Video
from app.services import llm
from app.services.scoring import score_story
from app.services.text_utils import similarity, tokens
from app.settings_store import CATEGORIES, get_app_settings, get_config


class StoryVerdict(BaseModel):
    id: int
    category: str = Field(description="Una de las claves de categoría permitidas")
    is_current: bool = Field(description="True si es un hecho nuevo de las últimas 24-48h, no una noticia antigua reciclada")
    is_rumor: bool = Field(description="True si es un rumor, especulación o afirmación no verificada")
    reliability: int = Field(description="0-10 fiabilidad según las fuentes citadas")
    viral_potential: int = Field(description="0-10")
    public_interest: int = Field(description="0-10 interés para público español general")
    emotional_impact: int = Field(description="0-10")
    visual_potential: int = Field(description="0-10 facilidad para ilustrar con imágenes de archivo, gráficos o recreaciones")
    sensitive: bool = Field(description="True si implica víctimas menores, violencia gráfica, datos personales de particulares u otro contenido que no debe convertirse en entretenimiento viral")
    recommended: bool
    tone: Literal["urgente", "serio", "sorprendente", "curioso", "divertido", "emotivo", "polémico"]
    angle: str = Field(description="Enfoque recomendado para el Short en una frase")
    reason: str = Field(description="Justificación breve en español")


class Verdicts(BaseModel):
    verdicts: list[StoryVerdict]


SYSTEM = """Eres el jefe de redacción de un canal de YouTube Shorts de noticias en español de España.
Evalúas noticias candidatas con criterio periodístico y de crecimiento en YouTube.
Reglas: descarta noticias antiguas presentadas como nuevas, rumores no verificados, contenido sin fuentes fiables,
temas sin interés audiovisual y casos sensibles (víctimas menores, morbo, datos de particulares).
Sé exigente: sólo recomienda las que tengan alto potencial de visualizaciones y retención y estén contrastadas."""


def _candidate_text(st: Story) -> str:
    srcs = []
    for it in st.items[:8]:
        d = it.published_at.isoformat() if it.published_at else "?"
        srcs.append(f"   - [{'tendencia' if it.is_signal else 'medio'}] {it.source_name} ({d}): {it.title}")
    return (f"ID {st.id} | categoría detectada: {st.category} | medios distintos: {st.source_count} | señales de tendencia: {st.trend_signals}\n"
            f"   Titular: {st.title}\n   Resumen: {(st.summary or '')[:500]}\n" + "\n".join(srcs))


def is_duplicate_of_produced(db: Session, st: Story, days: int = 10) -> Video | None:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    toks = tokens(st.title)
    vids = db.scalars(select(Video).join(Story).where(Video.created_at >= since, Video.status.notin_(["rejected", "failed"]), Story.id != st.id)).all()
    for v in vids:
        if similarity(toks, tokens(v.story.title)) >= 0.5 or (v.title and similarity(toks, tokens(v.title)) >= 0.5):
            return v
    return None


def analyze_candidates(db: Session, limit: int = 15) -> int:
    """Envía a la IA las mejores noticias aún no analizadas. Devuelve cuántas se analizaron."""
    config = get_config(db)
    learned = get_app_settings(db).learned or {}
    now = datetime.now(timezone.utc)
    max_age = timedelta(hours=config["max_story_age_hours"])
    cands = db.scalars(select(Story).where(Story.status == "detected", Story.first_seen >= now - max_age)
                       .order_by(Story.score.desc()).limit(limit * 3)).all()
    allowed = set(config["categories"])
    pool = []
    for st in cands:
        if st.source_count == 0 and st.trend_signals > 0 and len(st.items) < 2:
            continue  # sólo tendencia sin cobertura de prensa: esperar
        dup = is_duplicate_of_produced(db, st)
        if dup:
            st.status, st.discard_reason = "discarded", f"Duplicada: ya existe el vídeo #{dup.id}"
            continue
        pool.append(st)
        if len(pool) >= limit:
            break
    db.commit()
    if not pool:
        return 0
    if not llm.is_configured():
        log_event("ia", "Análisis IA pendiente de configuración (añade la clave gratuita de Gemini en Integraciones). Las noticias se quedan en 'detectada'.", "warning", db=db)
        db.commit()
        return 0
    hints = learned.get("editorial_hints", "")
    prompt = (f"Fecha y hora actual: {now.isoformat()}.\nCategorías permitidas (clave: nombre): "
              + ", ".join(f"{k}: {v}" for k, v in CATEGORIES.items())
              + f"\nCategorías que el canal quiere cubrir: {', '.join(config['categories'])}. Prioritarias: {', '.join(config['priority_categories'])}."
              + (f"\nAprendizajes del canal: {hints}" if hints else "")
              + "\n\nEvalúa cada noticia candidata y devuelve un veredicto por ID:\n\n" + "\n\n".join(_candidate_text(s) for s in pool))
    result = llm.structured(prompt, Verdicts, SYSTEM, fast=True, effort="low")
    by_id = {v.id: v for v in result.verdicts}
    analyzed = 0
    for st in pool:
        v = by_id.get(st.id)
        if not v:
            continue
        analyzed += 1
        st.ai_analysis = v.model_dump()
        st.analyzed_at = now
        if v.category in CATEGORIES:
            st.category = v.category
        st.verified = st.source_count >= config["min_sources"] and not v.is_rumor and v.reliability >= 6
        score_story(st, config, learned, now)
        reasons = []
        if not v.is_current:
            reasons.append("No es actual (noticia antigua)")
        if v.is_rumor:
            reasons.append("Rumor no verificado")
        if v.reliability < 5:
            reasons.append("Fuentes poco fiables")
        if v.sensitive:
            reasons.append("Tema sensible")
        if v.visual_potential < 3:
            reasons.append("Poco interés audiovisual")
        if st.category not in allowed:
            reasons.append(f"Categoría no seleccionada ({st.category})")
        if reasons:
            st.status, st.discard_reason = "discarded", "; ".join(reasons)
        else:
            st.status = "analyzed"
    db.commit()
    log_event("ia", f"IA analizó {analyzed} noticias", db=db)
    db.commit()
    return analyzed


LAST_REASONS: dict = {}


def pick_for_production(db: Session, n: int) -> list[Story]:
    """Mejores noticias analizadas, verificadas y no duplicadas.
    En modo supervisado el umbral de puntuación es 20 puntos más bajo, porque cada vídeo pasa por tu revisión."""
    config = get_config(db)
    min_score = config["min_score_auto"] - (20 if config.get("mode") == "supervised" else 0)
    reasons = {"no_recomendada": 0, "sin_contrastar": 0, "puntuacion_baja": 0, "duplicada": 0}
    now = datetime.now(timezone.utc)
    cands = db.scalars(select(Story).where(Story.status == "analyzed",
                                           Story.first_seen >= now - timedelta(hours=config["max_story_age_hours"]))
                       .order_by(Story.score.desc()).limit(40)).all()
    chosen = []
    for st in cands:
        if len(chosen) >= n:
            break
        if not (st.ai_analysis or {}).get("recommended"):
            reasons["no_recomendada"] += 1
            continue
        if not st.verified:
            reasons["sin_contrastar"] += 1
            continue
        if st.score < min_score:
            reasons["puntuacion_baja"] += 1
            continue
        if sum(1 for x in st.videos if x.status == "failed") >= 2:
            continue
        if is_duplicate_of_produced(db, st) or any(similarity(tokens(st.title), tokens(c.title)) >= 0.5 for c in chosen):
            reasons["duplicada"] += 1
            continue
        chosen.append(st)
    LAST_REASONS.clear()
    LAST_REASONS.update(reasons, candidatas=len(cands), elegidas=len(chosen), min_score=min_score)
    return chosen
