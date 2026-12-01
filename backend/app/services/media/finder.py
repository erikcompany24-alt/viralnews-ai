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


_BAD_WORDS = ("green screen", "greenscreen", "green-screen", "chroma", "croma", "pantalla verde", "blue screen",
              "bluescreen", "alpha channel", "transparent background", "fondo transparente", "isolated on green")


def _bad_tags(c: P.Candidate) -> bool:
    t = (c.tags or "").lower().replace("_", " ")
    return any(w in t or w.replace(" ", "-") in t for w in _BAD_WORDS)


def _is_key(r, g, b) -> bool:
    return (g > 150 and r < 120 and b < 120 and g - r > 70 and g - b > 70) or (b > 160 and r < 90 and g < 120 and b - r > 90 and b - g > 60)


def _chroma_ratio(img) -> float:
    """Proporción de croma puro (verde/azul) en los bordes de la imagen, donde suele estar el fondo de un croma."""
    w, h = 60, 106
    small = img.convert("RGB").resize((w, h))
    px = small.load()
    bw, bh = w // 6, h // 8
    border = [px[x, y] for y in range(h) for x in range(w) if x < bw or x >= w - bw or y < bh or y >= h - bh]
    return sum(1 for c in border if _is_key(*c)) / len(border)


def looks_like_chroma(path: str, kind: str) -> bool:
    """Descarta clips o fotos de pantalla de croma (fondo verde/azul) que no sirven como imagen de noticia."""
    from PIL import Image
    try:
        if kind == "video":
            import subprocess
            import tempfile
            ratios = []
            for t in ("0.5", "2"):
                with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", t, "-i", path, "-frames:v", "1", f.name],
                                   check=True, timeout=60)
                    ratios.append(_chroma_ratio(Image.open(f.name)))
            return max(ratios) > 0.55
        return _chroma_ratio(Image.open(path)) > 0.55
    except Exception:  # noqa: BLE001 — si no se puede comprobar, no bloquea
        return False


def _frame_for_check(path: str, kind: str) -> str | None:
    if kind != "video":
        return path
    import subprocess
    out = f"{path}.check.jpg"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", path, "-frames:v", "1", out], check=True, timeout=60)
        return out
    except Exception:  # noqa: BLE001
        return None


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
        from app.services import llm
        from app.settings_store import get_config
        check = get_config(db).get("visual_ai_check", True)
        scene_text = f"{seg.get('on_screen_text', '')}. {seg['narration']}"
        kind_pref = "video" if (vtype == "video" or prefer_video) else "photo"
        entity = (vis.get("entity") or "").strip()
        cands: list[P.Candidate] = []
        if entity:  # personas públicas, lugares u organizaciones concretas: foto libre de Wikimedia primero
            try:
                cands += P.wikimedia_photos(entity, 4)
            except Exception:  # noqa: BLE001
                pass
        for q in (vis.get("search_query_en"), vis.get("search_query_alt")):
            if q:
                cands += _search(kind_pref, q)
        checked = 0
        for c in cands:
            if (c.provider, c.external_id) in used:
                continue
            if c.kind == "video" and c.duration and c.duration < 3:
                continue
            if _bad_tags(c):
                continue
            if checked >= 5:
                break
            ext = ".mp4" if c.kind == "video" else ".jpg"
            try:
                path = P.download(c, f"{dest_base}_{checked}{ext}")
            except Exception:  # noqa: BLE001
                continue
            used.add((c.provider, c.external_id))
            if looks_like_chroma(path, c.kind):
                continue
            checked += 1
            if check:
                frame = _frame_for_check(path, c.kind)
                score = llm.image_matches(frame, scene_text, entity) if frame else None
                if score is not None and score < 6:
                    log_event("recursos", f"Imagen descartada (no encaja con la escena, {score}/10): {c.source_url}", video_id=video.id)
                    continue
            return Asset(scene_index=scene_index, kind=c.kind, provider=c.provider, external_id=c.external_id,
                         source_url=c.source_url, local_path=path, license=c.license, license_url=c.license_url,
                         author=c.author, attribution_required=c.attribution_required,
                         query=(entity or vis.get("search_query_en") or "")[:500])

    if allow_ai and vis.get("ai_prompt"):
        try:
            p = ai_images.generate(vis["ai_prompt"], f"{dest_base}_ai.png")
            return Asset(scene_index=scene_index, kind="ai_image", provider="openai", local_path=p, license="IA generativa (OpenAI)",
                         is_ai=True, query=vis["ai_prompt"][:500])
        except ai_images.AINotConfigured:
            pass
        except Exception as e:  # noqa: BLE001
            log_event("recursos", f"Fallo generando imagen IA: {e}", "warning", video_id=video.id)

    return graphic_asset("ninguna imagen con licencia encajaba con la escena: gráfico original con el texto")
