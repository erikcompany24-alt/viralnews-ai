"""Rastreo de todas las fuentes, deduplicación y agrupación en 'stories'."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.activity import log_event
from app.models import NewsItem, Source, Story
from app.services.crawler import sources as S
from app.services.scoring import score_story
from app.services.text_utils import similarity, tokens
from app.settings_store import get_app_settings, get_config

MATCH_PRESS = 0.5     # umbral para considerar que dos titulares cuentan lo mismo
MATCH_SIGNAL = 0.38   # umbral más laxo para señales de tendencia (titulares cortos)


def fetch_source(src: Source, config: dict) -> list[S.FetchedItem]:
    k = src.kind
    if k == "rss":
        return S.fetch_rss(src.url, src.name)
    if k == "google_news":
        return S.fetch_google_news(src.url, src.country, src.language)
    if k == "google_trends":
        return S.fetch_google_trends(src.url or src.country)
    if k == "reddit":
        return S.fetch_reddit(src.url)
    if k == "youtube_trending":
        return S.fetch_youtube_trending(src.url or src.country)
    if k == "hackernews":
        return S.fetch_hackernews()
    if k == "newsapi":
        return S.fetch_newsapi(src.country, src.url)
    if k == "gdelt":
        return S.fetch_gdelt(src.url)
    raise ValueError(f"Tipo de fuente desconocido: {k}")


def _story_tokens(story: Story) -> set:
    return set(story.fingerprint.split())


def _recompute(story: Story):
    press = [i for i in story.items if not i.is_signal]
    story.source_count = len({i.domain or i.source_name for i in press})
    story.trend_signals = len({i.source_name for i in story.items if i.is_signal})
    story.engagement = sum(i.engagement for i in story.items)
    dates = [i.published_at for i in press if i.published_at] or [i.published_at for i in story.items if i.published_at]
    if dates:
        story.earliest_published = min(d if d.tzinfo else d.replace(tzinfo=timezone.utc) for d in dates)
    best = max(press, key=lambda i: len(i.summary or ""), default=None)
    if best and len(best.summary or "") > len(story.summary or ""):
        story.summary = best.summary


def ingest(db: Session, src: Source | None, items: list[S.FetchedItem], is_signal: bool, category: str, country: str,
           active: list[Story]) -> int:
    now = datetime.now(timezone.utc)
    new = 0
    known = set(db.scalars(select(NewsItem.url).where(NewsItem.url.in_([i.url for i in items]))).all()) if items else set()
    for it in items:
        if not it.title or it.url in known:
            continue
        known.add(it.url)
        toks = tokens(f"{it.title}")
        if len(toks) < 2:
            continue
        best, best_sim = None, 0.0
        for st in active:
            sim = similarity(toks, _story_tokens(st))
            if sim > best_sim:
                best, best_sim = st, sim
        threshold = MATCH_SIGNAL if is_signal else MATCH_PRESS
        ni = NewsItem(source_id=src.id if src else None, source_name=it.source_name, domain=it.domain, title=it.title,
                      summary=it.summary, url=it.url, published_at=it.published_at, engagement=it.engagement,
                      is_signal=is_signal)
        if best is not None and best_sim >= threshold:
            ni.story = best
            # el fingerprint crece con vocabulario de titulares de prensa
            if not is_signal:
                best.fingerprint = " ".join(sorted(_story_tokens(best) | toks))[:4000]
            best.last_seen = now
        else:
            if it.published_at and (now - (it.published_at if it.published_at.tzinfo else it.published_at.replace(tzinfo=timezone.utc))) > timedelta(hours=72):
                continue  # noticia antigua: ni la registramos como nueva
            st = Story(title=it.title, summary=it.summary, fingerprint=" ".join(sorted(toks)), category=category,
                       country=country, first_seen=now, last_seen=now, snapshots=[])
            db.add(st)
            ni.story = st
            active.append(st)
        db.add(ni)
        new += 1
    db.flush()
    return new


def crawl_all(db: Session, only_source_id: int | None = None) -> dict:
    config = get_config(db)
    learned = get_app_settings(db).learned or {}
    now = datetime.now(timezone.utc)
    q = select(Source).where(Source.enabled.is_(True))
    if only_source_id:
        q = select(Source).where(Source.id == only_source_id)
    srcs = db.scalars(q).all()
    # señales al final: así primero existen las stories de prensa con las que casar
    srcs = sorted(srcs, key=lambda s: s.is_signal_only)
    active = list(db.scalars(select(Story).where(Story.last_seen >= now - timedelta(hours=48))).all())
    summary = {"sources_ok": 0, "sources_error": 0, "sources_pending": 0, "new_items": 0}
    for src in srcs:
        if src.country not in config.get("countries", ["ES"]) and src.kind in ("google_news", "google_trends", "youtube_trending"):
            continue
        last = src.last_fetch_at if (src.last_fetch_at is None or src.last_fetch_at.tzinfo) else src.last_fetch_at.replace(tzinfo=timezone.utc)
        if not only_source_id and src.last_error and "429" in src.last_error and last and now - last < timedelta(minutes=60):
            continue  # la fuente nos pidió ir más despacio: la dejamos descansar una hora
        try:
            items = fetch_source(src, config)
            n = ingest(db, src, items, src.is_signal_only, src.category, src.country, active)
            src.last_error, src.items_last_fetch = None, n
            summary["sources_ok"] += 1
            summary["new_items"] += n
        except S.NotConfigured as e:
            src.last_error = f"Pendiente de configuración: {e}"
            summary["sources_pending"] += 1
        except Exception as e:  # noqa: BLE001 — una fuente caída no detiene el rastreo
            src.last_error = f"{type(e).__name__}: {e}"[:500]
            summary["sources_error"] += 1
            log_event("crawler", f"Error en fuente {src.name}: {src.last_error}", "warning", db=db)
        src.last_fetch_at = now
        db.commit()

    # recalcular métricas, snapshot de velocidad y puntuación
    touched = [s for s in active if s.last_seen >= now - timedelta(hours=48)]
    for st in touched:
        _recompute(st)
        snaps = list(st.snapshots or [])
        snaps.append({"t": now.isoformat(), "sources": st.source_count + st.trend_signals, "engagement": round(st.engagement, 2)})
        st.snapshots = snaps[-24:]
        score_story(st, config, learned, now)
    db.commit()
    log_event("crawler", f"Rastreo completado: {summary['new_items']} artículos nuevos de {summary['sources_ok']} fuentes "
              f"({summary['sources_error']} con error, {summary['sources_pending']} pendientes de configuración)", db=db)
    db.commit()
    return summary
