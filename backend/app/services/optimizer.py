"""Analítica y optimización continua.

Con las estadísticas de los vídeos publicados calcula el rendimiento por temática, duración, hora,
tipo de gancho, estilo visual y voz, y ajusta automáticamente:
  - pesos por categoría en la puntuación viral (acotados 0.7–1.3)
  - pesos de estilos visuales (con un 20% de exploración)
  - ganchos de referencia y pistas para la IA guionista
Sólo actúa cuando hay datos suficientes (≥ MIN_SAMPLES por grupo)."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Video
from app.settings_store import get_app_settings

MIN_SAMPLES = 3


def _latest(v: Video):
    return v.stats[-1] if v.stats else None


def performance_rows(db: Session) -> list[dict]:
    tz = ZoneInfo(get_settings().timezone)
    vids = db.scalars(select(Video).where(Video.youtube_video_id.isnot(None))).all()
    rows = []
    for v in vids:
        st = _latest(v)
        if not st:
            continue
        pub = v.published_at or v.scheduled_at or v.uploaded_at
        age_h = (datetime.now(timezone.utc) - pub).total_seconds() / 3600 if pub else 0
        if age_h < 24:  # sólo vídeos con al menos 24h de vida
            continue
        dur = v.duration or v.target_duration
        rows.append({
            "video_id": v.id, "title": v.title, "category": v.story.category, "views": st.views, "likes": st.likes,
            "comments": st.comments, "avg_view_percentage": st.avg_view_percentage, "avg_view_duration": st.avg_view_duration,
            "subscribers_gained": st.subscribers_gained, "engaged_views": st.engaged_views,
            "hour": pub.astimezone(tz).strftime("%H:00") if pub else None,
            "duration_bucket": "<30s" if dur < 30 else "30-45s" if dur < 45 else "45-60s" if dur <= 60 else ">60s",
            "hook_style": (v.script or {}).get("hook_style"), "visual_style": (v.style or {}).get("name"),
            "voice": f"{(v.voice or {}).get('provider')}:{(v.voice or {}).get('gender')}",
            "hook": (v.script or {}).get("segments", [{}])[0].get("narration"),
        })
    return rows


def _score(rows: list[dict]) -> dict[int, float]:
    """Índice de rendimiento: vistas relativas a la mediana (60%) + retención relativa (40%)."""
    if not rows:
        return {}
    mv = median([r["views"] for r in rows]) or 1
    rets = [r["avg_view_percentage"] for r in rows if r["avg_view_percentage"] is not None]
    mr = median(rets) if rets else None
    out = {}
    for r in rows:
        s = 0.6 * min(3.0, r["views"] / mv)
        s += 0.4 * (min(2.0, r["avg_view_percentage"] / mr) if mr and r["avg_view_percentage"] is not None else 1.0)
        out[r["video_id"]] = s
    return out


def breakdown(rows: list[dict], key: str, scores: dict) -> list[dict]:
    g = defaultdict(list)
    for r in rows:
        if r.get(key):
            g[r[key]].append(r)
    out = []
    for k, rs in g.items():
        rets = [x["avg_view_percentage"] for x in rs if x["avg_view_percentage"] is not None]
        out.append({"key": k, "videos": len(rs), "avg_views": round(sum(x["views"] for x in rs) / len(rs)),
                    "avg_retention": round(sum(rets) / len(rets), 1) if rets else None,
                    "index": round(sum(scores[x["video_id"]] for x in rs) / len(rs), 3)})
    return sorted(out, key=lambda x: -x["index"])


def optimize(db: Session) -> dict:
    rows = performance_rows(db)
    scores = _score(rows)
    row = get_app_settings(db)
    learned = dict(row.learned or {})
    learned["updated_at"] = datetime.now(timezone.utc).isoformat()
    learned["sample_size"] = len(rows)
    if len(rows) < MIN_SAMPLES * 2:
        learned["status"] = f"Recopilando datos ({len(rows)} vídeos con más de 24h). Se necesitan al menos {MIN_SAMPLES * 2}."
        row.learned = learned
        db.commit()
        return learned
    cat = breakdown(rows, "category", scores)
    learned["category_weights"] = {c["key"]: round(max(0.7, min(1.3, c["index"])), 3) for c in cat if c["videos"] >= MIN_SAMPLES}
    sty = breakdown(rows, "visual_style", scores)
    learned["style_weights"] = {c["key"]: round(max(0.3, c["index"]), 3) for c in sty if c["videos"] >= MIN_SAMPLES}
    ranked = sorted(rows, key=lambda r: -scores[r["video_id"]])
    learned["top_hooks"] = [r["hook"] for r in ranked[:5] if r["hook"]]
    hooks = [h for h in breakdown(rows, "hook_style", scores) if h["videos"] >= MIN_SAMPLES]
    durs = [d for d in breakdown(rows, "duration_bucket", scores) if d["videos"] >= MIN_SAMPLES]
    hours = [h for h in breakdown(rows, "hour", scores) if h["videos"] >= MIN_SAMPLES]
    hints = []
    if hooks:
        hints.append(f"El tipo de gancho que mejor funciona es '{hooks[0]['key']}'" + (f" y el peor '{hooks[-1]['key']}'" if len(hooks) > 1 else ""))
    if durs:
        hints.append(f"La duración con mejor rendimiento es {durs[0]['key']}")
    learned["script_hints"] = ". ".join(hints)
    if cat:
        learned["editorial_hints"] = f"Mejores temáticas: {', '.join(c['key'] for c in cat[:3])}. Peores: {', '.join(c['key'] for c in cat[-2:])}."
    learned["best_hours"] = [h["key"] for h in hours[:4]]
    learned["best_duration"] = durs[0]["key"] if durs else None
    learned["status"] = "Optimizando con datos reales"
    row.learned = learned
    db.commit()
    return learned
