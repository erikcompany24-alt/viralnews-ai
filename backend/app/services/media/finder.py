"""Selecciona el material visual de cada escena respetando licencias y evitando repeticiones."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.activity import log_event
from app.models import Asset, Video
from app.services.media import ai_images, providers as P
from app.services.render import graphics


def recently_used(db: Session, days: int = 30) -> set[tuple[str, str]]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(select(Asset.provider, Asset.external_id).join(Video).where(Video.created_at >= since)).all()
    return {(p, e) for p, e in rows if e}


def _search(kind_pref: str, q: str) -> list[P.Candidate]:
    order = ([P.pexels_videos, P.pixabay_videos, P.pexels_photos, P.pixabay_photos, P.unsplash_photos, P.wikimedia_photos]
             if kind_pref == "video" else
             [P.pexels_photos, P.unsplash_photos, P.pixabay_photos, P.wikimedia_photos, P.pexels_videos, P.pixabay_videos])
    out = []
    for fn in order:
        try:
            out += fn(q, 6)
        except Exception:  # noqa: BLE001 — un banco caído no bloquea
            continue
        if len(out) >= 12:
            break
    return out


def find_assets_for_scene(db: Session, video: Video, scene_index: int, seg: dict, style: dict, allow_ai: bool,
                          used: set, workdir: Path, prefer_video: bool) -> Asset:
    vis = seg["visual"]
    vtype = vis["type"]
    dest_base = workdir / f"asset_{scene_index:02d}"

    def graphic_asset(reason: str) -> Asset:
        if vis.get("graphic_value"):
            p = graphics.stat_card(vis["graphic_value"], vis.get("graphic_label") or seg["on_screen_text"], style, f"{dest_base}.jpg", seed=video.id + scene_index)
        else:
            p = graphics.title_card(seg["on_screen_text"] or seg["narration"][:60], style, f"{dest_base}.jpg", seed=video.id + scene_index)
        return Asset(scene_index=scene_index, kind="graphic", provider="generado", local_path=p, license="Original (generado)",
                     query=reason)

    if vtype == "graphic":
        return graphic_asset("gráfico solicitado por el guion")

    if vtype in ("photo", "video"):
        kind_pref = "video" if (vtype == "video" or prefer_video) else "photo"
        for c in _search(kind_pref, vis["search_query_en"]):
            if (c.provider, c.external_id) in used:
                continue
            if c.kind == "video" and c.duration and c.duration < 3:
                continue
            ext = ".mp4" if c.kind == "video" else ".jpg"
            try:
                path = P.download(c, f"{dest_base}{ext}")
            except Exception:  # noqa: BLE001
                continue
            used.add((c.provider, c.external_id))
            return Asset(scene_index=scene_index, kind=c.kind, provider=c.provider, external_id=c.external_id,
                         source_url=c.source_url, local_path=path, license=c.license, license_url=c.license_url,
                         author=c.author, attribution_required=c.attribution_required, query=vis["search_query_en"])

    if allow_ai and vis.get("ai_prompt"):
        try:
            p = ai_images.generate(vis["ai_prompt"], f"{dest_base}_ai.png")
            return Asset(scene_index=scene_index, kind="ai_image", provider="openai", local_path=p, license="IA generativa (OpenAI)",
                         is_ai=True, query=vis["ai_prompt"][:500])
        except ai_images.AINotConfigured:
            pass
        except Exception as e:  # noqa: BLE001
            log_event("recursos", f"Fallo generando imagen IA: {e}", "warning", video_id=video.id)

    return graphic_asset("sin material con licencia disponible: gráfico original")
