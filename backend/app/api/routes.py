"""API REST del panel."""
import shutil
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.activity import log_event
from app.api.serializers import story_brief, story_full, video_brief, video_full
from app.config import get_settings
from app.db import get_db
from app.models import ActivityLog, MusicTrack, Source, Story, User, Video, VideoStats
from app import secrets_store
from app.security import COOKIE, hash_password, make_token, require_auth, sign_state, verify_password, verify_state
from app.services import ffmpeg_utils, llm, optimizer, pipeline, scheduler, storage, youtube
from app.services.media.providers import configured_providers
from app.services.tts.engine import provider_status
from app.settings_store import CATEGORIES, DEFAULTS, VISUAL_STYLES, get_app_settings, get_config, update_config

public = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


def tasks():
    from app.worker import tasks as t  # import diferido: la API arranca aunque Redis tarde
    return t


# ---------------- auth ----------------
class Login(BaseModel):
    email: str
    password: str


class Setup(Login):
    name: str = ""


def _set_session(response: Response, user: User):
    secure = get_settings().public_base_url.startswith("https")
    response.set_cookie(COOKIE, make_token(user.id), httponly=True, samesite="lax", secure=secure, max_age=14 * 86400)


@public.get("/auth/status")
def auth_status(db: Session = Depends(get_db)):
    return {"needs_setup": db.scalar(select(func.count(User.id))) == 0}


@public.post("/auth/setup")
def auth_setup(body: Setup, response: Response, db: Session = Depends(get_db)):
    """Crea la cuenta propietaria. Sólo funciona mientras no exista ninguna cuenta."""
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(400, "La cuenta ya está creada. Inicia sesión.")
    if "@" not in body.email or len(body.password) < 8:
        raise HTTPException(400, "Email válido y contraseña de al menos 8 caracteres")
    u = User(email=body.email.strip().lower(), name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    log_event("sistema", "Cuenta propietaria creada", db=db)
    db.commit()
    _set_session(response, u)
    return {"ok": True}


@public.post("/auth/login")
def login(body: Login, response: Response, db: Session = Depends(get_db)):
    u = db.scalars(select(User).where(User.email == body.email.strip().lower())).first()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Email o contraseña incorrectos")
    _set_session(response, u)
    return {"ok": True}


@public.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@api.get("/auth/me")
def me(uid: int = Depends(require_auth), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    return {"id": uid, "email": u.email if u else None, "name": u.name if u else None}


class UserIn(BaseModel):
    email: str
    password: str
    name: str = ""


@api.get("/users")
def users_list(db: Session = Depends(get_db)):
    return [{"id": u.id, "email": u.email, "name": u.name, "created_at": u.created_at.isoformat()} for u in db.scalars(select(User)).all()]


@api.post("/users")
def users_create(body: UserIn, db: Session = Depends(get_db)):
    if "@" not in body.email or len(body.password) < 8:
        raise HTTPException(400, "Email válido y contraseña de al menos 8 caracteres")
    if db.scalars(select(User).where(User.email == body.email.strip().lower())).first():
        raise HTTPException(400, "Ese email ya tiene cuenta")
    u = User(email=body.email.strip().lower(), name=body.name, password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    return {"id": u.id, "email": u.email}


@api.delete("/users/{user_id}")
def users_delete(user_id: int, uid: int = Depends(require_auth), db: Session = Depends(get_db)):
    if user_id == uid:
        raise HTTPException(400, "No puedes eliminar tu propia cuenta")
    u = db.get(User, user_id) or _404()
    db.delete(u)
    db.commit()
    return {"ok": True}


class PasswordChange(BaseModel):
    current: str
    new: str


@api.post("/auth/password")
def change_password(body: PasswordChange, uid: int = Depends(require_auth), db: Session = Depends(get_db)):
    u = db.get(User, uid) or _404()
    if not verify_password(body.current, u.password_hash):
        raise HTTPException(400, "La contraseña actual no es correcta")
    if len(body.new) < 8:
        raise HTTPException(400, "Mínimo 8 caracteres")
    u.password_hash = hash_password(body.new)
    db.commit()
    return {"ok": True}


# ---------------- claves de API desde el panel ----------------
@api.get("/secrets")
def secrets_get(db: Session = Depends(get_db)):
    return secrets_store.describe(db)


@api.put("/secrets")
def secrets_put(values: dict, db: Session = Depends(get_db)):
    secrets_store.update(db, {k: (v if isinstance(v, str) else None) for k, v in values.items()})
    log_event("sistema", f"Claves actualizadas desde el panel: {', '.join(values.keys())}", db=db)
    db.commit()
    return secrets_store.describe(db)


@api.get("/onboarding")
def onboarding(db: Session = Depends(get_db)):
    s = get_settings()
    cfg = get_config(db)
    steps = [
        {"key": "ai", "title": "Conecta la IA gratis (Gemini)", "done": llm.is_configured(), "href": "/integraciones#claves"},
        {"key": "google", "title": "Pega las credenciales de Google para YouTube", "done": youtube.oauth_configured(), "href": "/integraciones#youtube"},
        {"key": "channel", "title": "Conecta tu canal de YouTube", "done": bool(youtube.account(db)), "href": "/integraciones#youtube"},
        {"key": "images", "title": "Añade un banco de imágenes gratis (Pexels)", "done": bool(s.pexels_api_key or s.pixabay_api_key), "href": "/integraciones#claves"},
        {"key": "config", "title": "Elige vídeos al día, horarios y categorías", "done": bool(get_app_settings(db).data.get("_configured")), "href": "/configuracion"},
        {"key": "start", "title": "Activa la automatización", "done": get_app_settings(db).automation_enabled, "href": "/"},
    ]
    _ = cfg
    return {"steps": steps, "complete": all(x["done"] for x in steps)}


@public.get("/health")
def health():
    from app.version import APP_VERSION
    return {"ok": True, "version": APP_VERSION}


# ---------------- dashboard ----------------
STAGES = [
    ("detected", "Noticia detectada"), ("analyzed", "Analizada"), ("script", "Guion generado"), ("assets", "Recursos visuales"),
    ("production", "Vídeo en producción"), ("done", "Vídeo terminado"), ("scheduled", "Programado"), ("published", "Publicado"),
]


@api.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    config = get_config(db)
    row = get_app_settings(db)
    tz = ZoneInfo(get_settings().timezone)
    now = datetime.now(timezone.utc)
    today = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    vc = dict(db.execute(select(Video.status, func.count()).group_by(Video.status)).all())
    sc = dict(db.execute(select(Story.status, func.count()).where(Story.first_seen >= now - timedelta(hours=48)).group_by(Story.status)).all())
    detected_today = db.scalar(select(func.count(Story.id)).where(Story.first_seen >= today)) or 0
    selected_today = db.scalar(select(func.count(Video.id)).where(Video.created_at >= today)) or 0
    pipeline_counts = {
        "detected": sc.get("detected", 0), "analyzed": sc.get("analyzed", 0),
        "script": vc.get("queued", 0) + vc.get("scripting", 0) + vc.get("voice", 0),
        "assets": vc.get("assets", 0), "production": vc.get("rendering", 0) + vc.get("qc", 0),
        "done": vc.get("pending_review", 0) + vc.get("approved", 0),
        "scheduled": vc.get("scheduled", 0) + vc.get("uploading", 0) + vc.get("uploaded", 0),
        "published": vc.get("published", 0),
    }
    upcoming = db.scalars(select(Video).where(Video.status.in_(["scheduled", "uploading", "uploaded"])).order_by(Video.scheduled_at).limit(6)).all()
    in_progress = db.scalars(select(Video).where(Video.status.in_(["queued", "scripting", "voice", "assets", "rendering", "qc"])).order_by(Video.created_at.desc()).limit(8)).all()
    errors = db.scalars(select(ActivityLog).where(ActivityLog.level == "error", ActivityLog.ts >= now - timedelta(hours=48)).order_by(ActivityLog.ts.desc()).limit(8)).all()
    failed = db.scalars(select(Video).where(Video.status == "failed").order_by(Video.updated_at.desc()).limit(5)).all()
    acc = youtube.account(db)
    # serie de 14 días
    since = today - timedelta(days=13)
    series = {}
    for d in range(14):
        k = (since + timedelta(days=d)).astimezone(tz).strftime("%d/%m")
        series[k] = {"day": k, "detected": 0, "produced": 0, "published": 0}
    for (t,) in db.execute(select(Story.first_seen).where(Story.first_seen >= since)).all():
        k = t.astimezone(tz).strftime("%d/%m")
        if k in series:
            series[k]["detected"] += 1
    for (t,) in db.execute(select(Video.created_at).where(Video.created_at >= since)).all():
        k = t.astimezone(tz).strftime("%d/%m")
        if k in series:
            series[k]["produced"] += 1
    for (t,) in db.execute(select(Video.published_at).where(Video.published_at >= since)).all():
        k = t.astimezone(tz).strftime("%d/%m")
        if k in series:
            series[k]["published"] += 1
    total_views = db.scalar(select(func.sum(VideoStats.views)).where(VideoStats.id.in_(
        select(func.max(VideoStats.id)).group_by(VideoStats.video_id)))) or 0
    try:
        health = tasks().system_health()
    except Exception:  # noqa: BLE001
        health = {"scheduler_last_tick": None, "workers": [], "last_crawl": None}
    return {
        "automation_enabled": row.automation_enabled, "mode": config["mode"], "videos_per_day": config["videos_per_day"],
        "health": health,
        "kpis": {"detected_today": detected_today, "selected_today": selected_today,
                 "in_production": pipeline_counts["script"] + pipeline_counts["assets"] + pipeline_counts["production"],
                 "finished": pipeline_counts["done"], "scheduled": pipeline_counts["scheduled"], "published": vc.get("published", 0),
                 "errors": vc.get("failed", 0), "pending_review": vc.get("pending_review", 0), "total_views": total_views},
        "pipeline": [{"key": k, "label": l, "count": pipeline_counts[k]} for k, l in STAGES],
        "upcoming": [video_brief(v) for v in upcoming], "in_progress": [video_brief(v) for v in in_progress],
        "errors": [{"ts": e.ts.isoformat(), "component": e.component, "message": e.message, "video_id": e.video_id} for e in errors],
        "failed_videos": [video_brief(v) for v in failed],
        "channel": {"connected": bool(acc), "title": acc.channel_title if acc else None, "thumbnail": acc.thumbnail_url if acc else None,
                    "subscribers": acc.subscriber_count if acc else None, "views": acc.view_count if acc else None,
                    "videos": acc.video_count if acc else None},
        "series": list(series.values()),
        "integrations_pending": [i["name"] for i in integrations_status(db) if i["required"] and not i["configured"]],
    }


@api.post("/automation/start")
def automation_start(db: Session = Depends(get_db)):
    row = get_app_settings(db)
    row.automation_enabled = True
    db.commit()
    log_event("sistema", f"Automatización ACTIVADA (modo {get_config(db)['mode']})", db=db)
    db.commit()
    try:
        tasks().automation_tick.delay()
    except Exception:  # noqa: BLE001
        pass
    return {"automation_enabled": True}


@api.post("/automation/stop")
def automation_stop(db: Session = Depends(get_db)):
    row = get_app_settings(db)
    row.automation_enabled = False
    db.commit()
    log_event("sistema", "Automatización DETENIDA", db=db)
    db.commit()
    return {"automation_enabled": False}


# ---------------- noticias ----------------
@api.get("/stories")
def stories(status: str | None = None, category: str | None = None, q: str | None = None, hours: int = 48,
            limit: int = Query(60, le=300), db: Session = Depends(get_db)):
    stmt = select(Story).where(Story.first_seen >= datetime.now(timezone.utc) - timedelta(hours=hours))
    if status:
        stmt = stmt.where(Story.status.in_(status.split(",")))
    if category:
        stmt = stmt.where(Story.category == category)
    if q:
        stmt = stmt.where(Story.title.ilike(f"%{q}%"))
    rows = db.scalars(stmt.order_by(Story.score.desc()).limit(limit)).all()
    counts = dict(db.execute(select(Story.status, func.count()).where(Story.first_seen >= datetime.now(timezone.utc) - timedelta(hours=hours)).group_by(Story.status)).all())
    return {"items": [story_brief(s) for s in rows], "counts": counts}


@api.get("/stories/{sid}")
def story(sid: int, db: Session = Depends(get_db)):
    s = db.get(Story, sid) or _404()
    return story_full(s)


@api.post("/stories/{sid}/produce")
def story_produce(sid: int, db: Session = Depends(get_db)):
    s = db.get(Story, sid) or _404()
    if not llm.is_configured():
        raise HTTPException(400, "IA de texto pendiente de configuración: añade la clave gratuita de Gemini en Integraciones")
    v = pipeline.create_video_for_story(db, s, get_config(db))
    log_event("pipeline", f"Producción manual solicitada: {s.title}", story_id=s.id, video_id=v.id, db=db)
    db.commit()
    tasks().produce_video.delay(v.id)
    return video_brief(v)


@api.post("/stories/{sid}/discard")
def story_discard(sid: int, db: Session = Depends(get_db)):
    s = db.get(Story, sid) or _404()
    s.status, s.discard_reason = "discarded", "Descartada manualmente"
    db.commit()
    return story_brief(s)


@api.post("/stories/{sid}/restore")
def story_restore(sid: int, db: Session = Depends(get_db)):
    s = db.get(Story, sid) or _404()
    s.status, s.discard_reason = ("analyzed" if s.ai_analysis else "detected"), None
    db.commit()
    return story_brief(s)


@api.post("/crawl")
def crawl_now():
    tasks().crawl_task.delay()
    return {"queued": True}


@api.post("/analyze")
def analyze_now():
    tasks().analyze_task.delay()
    return {"queued": True}


# ---------------- vídeos ----------------
@api.get("/videos")
def videos(status: str | None = None, limit: int = Query(60, le=300), db: Session = Depends(get_db)):
    stmt = select(Video)
    if status:
        stmt = stmt.where(Video.status.in_(status.split(",")))
    rows = db.scalars(stmt.order_by(Video.created_at.desc()).limit(limit)).all()
    return {"items": [video_brief(v) for v in rows],
            "counts": dict(db.execute(select(Video.status, func.count()).group_by(Video.status)).all())}


@api.get("/videos/{vid}")
def video(vid: int, db: Session = Depends(get_db)):
    return video_full(db.get(Video, vid) or _404())


class VideoPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
    tags: list[str] | None = None
    segments: list[dict] | None = None   # narración/rótulos editados


@api.patch("/videos/{vid}")
def video_patch(vid: int, body: VideoPatch, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if v.status in ("uploading", "uploaded", "published"):
        raise HTTPException(400, "El vídeo ya está en YouTube")
    for f in ("title", "description", "hashtags", "tags"):
        val = getattr(body, f)
        if val is not None:
            setattr(v, f, val)
    if body.segments is not None and v.script:
        script = dict(v.script)
        segs = script["segments"]
        for i, patch in enumerate(body.segments[:len(segs)]):
            for k in ("narration", "on_screen_text"):
                if k in patch:
                    segs[i][k] = patch[k]
        script["segments"] = segs
        v.script = script
    db.commit()
    return video_full(v)


class Rerender(BaseModel):
    from_step: str = "voice"   # script | voice | assets | render


@api.post("/videos/{vid}/regenerate")
def video_regenerate(vid: int, body: Rerender, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if v.status in ("uploading", "uploaded", "published"):
        raise HTTPException(400, "El vídeo ya está en YouTube")
    if body.from_step not in ("script", "voice", "assets", "render"):
        raise HTTPException(400, "Paso no válido")
    if body.from_step != "script" and not v.script:
        body.from_step = "script"
    if body.from_step == "render" and not v.voice:
        body.from_step = "voice"
    if body.from_step == "assets":
        v.style = None
    v.status, v.progress, v.stage_detail, v.scheduled_at, v.error = "queued", 0, "En cola", None, None
    if v.story and v.story.status in ("analyzed", "detected"):
        v.story.status = "in_production"
    db.commit()
    tasks().produce_video.delay(v.id, body.from_step)
    return video_brief(v)


class Approve(BaseModel):
    scheduled_at: datetime | None = None


@api.post("/videos/{vid}/approve")
def video_approve(vid: int, body: Approve, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if v.status not in ("pending_review", "approved", "scheduled", "failed") or not v.file_path:
        raise HTTPException(400, f"No se puede programar un vídeo en estado {v.status}")
    when = body.scheduled_at
    if when and when.tzinfo is None:
        when = when.replace(tzinfo=ZoneInfo(get_settings().timezone))
    if not when:
        when = scheduler.next_free_slot(db, get_config(db))
    if not when:
        v.status = "approved"
        db.commit()
        return video_brief(v)
    v.scheduled_at, v.status, v.stage_detail, v.error = when.astimezone(timezone.utc), "scheduled", "Programado", None
    db.commit()
    log_event("pipeline", f"Vídeo #{v.id} aprobado y programado para {when.isoformat()}", video_id=v.id, db=db)
    db.commit()
    return video_brief(v)


@api.post("/videos/{vid}/publish-now")
def video_publish_now(vid: int, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if not youtube.account(db):
        raise HTTPException(400, "YouTube pendiente de configuración: conecta tu canal en Integraciones")
    if not v.file_path or v.status in ("uploading", "uploaded", "published"):
        raise HTTPException(400, "El vídeo no está listo o ya está en YouTube")
    v.scheduled_at, v.status, v.stage_detail = datetime.now(timezone.utc), "uploading", "En cola de subida"
    db.commit()
    tasks().upload_video.delay(v.id)
    return video_brief(v)


@api.post("/videos/{vid}/unschedule")
def video_unschedule(vid: int, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if v.status != "scheduled":
        raise HTTPException(400, "Sólo se pueden desprogramar vídeos aún no subidos")
    v.status, v.scheduled_at, v.stage_detail = "pending_review", None, "Desprogramado"
    db.commit()
    return video_brief(v)


@api.post("/videos/{vid}/reject")
def video_reject(vid: int, db: Session = Depends(get_db)):
    """Rechazar = eliminar del todo: se borra de YouTube si ya estaba subido, se borran sus archivos y el registro,
    y la noticia queda descartada para que la automatización no la vuelva a usar."""
    v = db.get(Video, vid) or _404()
    if v.status == "uploading":
        raise HTTPException(400, "Se está subiendo ahora mismo a YouTube. Espera a que termine y vuelve a rechazarlo.")
    if v.youtube_video_id:
        try:
            youtube.delete_video(db, v.youtube_video_id)
        except youtube.NeedsReconnect as e:
            raise HTTPException(400, str(e))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"No se pudo borrar de YouTube: {e}")
    story, title, on_yt = v.story, v.title, bool(v.youtube_video_id)
    if story is not None:
        story.status, story.discard_reason = "discarded", "Vídeo rechazado"
    pipeline.delete_video_files(v)
    db.delete(v)
    log_event("pipeline", f"Vídeo rechazado y eliminado: {title}" + (" (también de YouTube)" if on_yt else ""), db=db)
    db.commit()
    return {"ok": True}


@api.delete("/videos/{vid}")
def video_delete(vid: int, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if v.status in ("uploading",):
        raise HTTPException(400, "Subida en curso")
    pipeline.delete_video_files(v)
    story = v.story
    pipeline.release_story(story, exclude_id=v.id)
    db.delete(v)
    db.commit()
    return {"ok": True}


class BulkDelete(BaseModel):
    ids: list[int]
    from_youtube: bool = False


@api.post("/videos/bulk-delete")
def videos_bulk_delete(body: BulkDelete, db: Session = Depends(get_db)):
    """Elimina varios vídeos de golpe. Los que aún no están en YouTube se borran de la app (sus noticias
    vuelven a quedar disponibles, igual que al borrar uno). Los que ya están en YouTube sólo se borran si
    from_youtube=True, y entonces se tratan como un rechazo: se borran también de YouTube y la noticia se descarta.
    Los que se están subiendo justo ahora se saltan."""
    ids = list(dict.fromkeys(body.ids))[:500]
    deleted, skipped, errors = [], [], []
    yt_error = None
    to_release = []
    for vid in ids:
        v = db.get(Video, vid)
        if v is None:
            continue
        if v.status == "uploading":
            skipped.append({"id": vid, "title": v.title, "reason": "Subiendo a YouTube ahora mismo"})
            continue
        if v.youtube_video_id:
            if not body.from_youtube:
                skipped.append({"id": vid, "title": v.title, "reason": "Ya está en YouTube"})
                continue
            if yt_error:
                errors.append({"id": vid, "title": v.title, "reason": yt_error})
                continue
            try:
                youtube.delete_video(db, v.youtube_video_id)
            except youtube.NeedsReconnect as e:
                yt_error = str(e)  # no tiene sentido reintentar con el resto
                errors.append({"id": vid, "title": v.title, "reason": yt_error})
                continue
            except Exception as e:  # noqa: BLE001
                errors.append({"id": vid, "title": v.title, "reason": f"No se pudo borrar de YouTube: {e}"})
                continue
            if v.story is not None:
                v.story.status, v.story.discard_reason = "discarded", "Vídeo rechazado"
        elif v.story is not None:
            to_release.append(v.story)
        pipeline.delete_video_files(v)
        deleted.append(vid)
        db.delete(v)
        db.flush()
    for story in dict.fromkeys(to_release):  # al final, por si se borran varios vídeos de la misma noticia
        db.expire(story, ["videos"])
        pipeline.release_story(story)
    if deleted:
        log_event("pipeline", f"Borrado múltiple: {len(deleted)} vídeo(s) eliminados", db=db)
    db.commit()
    return {"deleted": deleted, "skipped": skipped, "errors": errors}


@api.get("/videos/{vid}/file")
def video_file(vid: int, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if not v.file_path or not Path(v.file_path).exists():
        _404()
    return FileResponse(v.file_path, media_type="video/mp4", filename=f"short_{vid}.mp4")


@api.get("/videos/{vid}/thumbnail")
def video_thumb(vid: int, db: Session = Depends(get_db)):
    v = db.get(Video, vid) or _404()
    if not v.thumbnail_path or not Path(v.thumbnail_path).exists():
        _404()
    return FileResponse(v.thumbnail_path, media_type="image/jpeg")


# ---------------- calendario ----------------
@api.get("/calendar")
def calendar(start: datetime, end: datetime, db: Session = Depends(get_db)):
    vids = db.scalars(select(Video).where(or_(Video.scheduled_at.between(start, end), Video.published_at.between(start, end)))).all()
    config = get_config(db)
    taken = {t.replace(second=0, microsecond=0) for t in scheduler.taken_slots(db)}
    free = [s.isoformat() for s in scheduler.upcoming_slots(config, days=31) if start <= s <= end and s.replace(second=0, microsecond=0) not in taken]
    return {"videos": [video_brief(v) for v in vids], "free_slots": free, "daily_times": scheduler.daily_times(config)}


# ---------------- configuración ----------------
@api.get("/settings")
def settings_get(db: Session = Depends(get_db)):
    return {"config": get_config(db), "automation_enabled": get_app_settings(db).automation_enabled,
            "options": {"categories": CATEGORIES, "visual_styles": VISUAL_STYLES, "tts": provider_status(),
                        "defaults": DEFAULTS, "timezone": get_settings().timezone}}


@api.put("/settings")
def settings_put(patch: dict, db: Session = Depends(get_db)):
    errors = []
    if "videos_per_day" in patch and not (1 <= int(patch["videos_per_day"]) <= 50):
        errors.append("Vídeos diarios entre 1 y 50")
    if "review_queue_max" in patch and not (0 <= int(patch["review_queue_max"] or 0) <= 500):
        errors.append("Vídeos pendientes de revisar entre 0 (sin límite) y 500")
    if "review_expiry_hours" in patch and not (int(patch["review_expiry_hours"] or 0) == 0 or 2 <= int(patch["review_expiry_hours"]) <= 720):
        errors.append("Caducidad: 0 (nunca) o entre 2 y 720 horas")
    if "max_created_per_day" in patch and not (1 <= int(patch["max_created_per_day"]) <= 100):
        errors.append("Máximo de vídeos creados al día entre 1 y 100")
    if "duration_min" in patch and "duration_max" in patch and not (15 <= int(patch["duration_min"]) <= int(patch["duration_max"]) <= 180):
        errors.append("Duración: 15 ≤ mínima ≤ máxima ≤ 180 s")
    if "mode" in patch and patch["mode"] not in ("automatic", "supervised", "manual"):
        errors.append("Modo no válido")
    for t in patch.get("publish_times", []):
        try:
            h, m = map(int, t.split(":"))
            assert 0 <= h < 24 and 0 <= m < 60
        except Exception:  # noqa: BLE001
            errors.append(f"Hora no válida: {t}")
    if errors:
        raise HTTPException(400, "; ".join(errors))
    cfg = update_config(db, patch)
    row = get_app_settings(db)
    row.data = {**row.data, "_configured": True}
    db.commit()
    log_event("sistema", "Configuración actualizada", details={"keys": list(patch.keys())}, db=db)
    db.commit()
    return {"config": cfg}


# ---------------- fuentes ----------------
class SourceIn(BaseModel):
    kind: str
    name: str
    url: str = ""
    category: str = "actualidad"
    country: str = "ES"
    language: str = "es"
    reliability: float = 0.7
    is_signal_only: bool = False
    enabled: bool = True


def _src(s: Source) -> dict:
    return {c: getattr(s, c) for c in ("id", "kind", "name", "url", "category", "country", "language", "reliability",
                                        "is_signal_only", "enabled", "last_error", "items_last_fetch")} | {"last_fetch_at": s.last_fetch_at.isoformat() if s.last_fetch_at else None}


@api.get("/sources")
def sources_list(db: Session = Depends(get_db)):
    return [_src(s) for s in db.scalars(select(Source).order_by(Source.kind, Source.name)).all()]


@api.post("/sources")
def sources_create(body: SourceIn, db: Session = Depends(get_db)):
    s = Source(**body.model_dump())
    db.add(s)
    db.commit()
    return _src(s)


@api.put("/sources/{sid}")
def sources_update(sid: int, body: SourceIn, db: Session = Depends(get_db)):
    s = db.get(Source, sid) or _404()
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return _src(s)


@api.delete("/sources/{sid}")
def sources_delete(sid: int, db: Session = Depends(get_db)):
    s = db.get(Source, sid) or _404()
    db.delete(s)
    db.commit()
    return {"ok": True}


@api.post("/sources/{sid}/test")
def sources_test(sid: int, db: Session = Depends(get_db)):
    from app.services.crawler.crawler import fetch_source
    from app.services.crawler.sources import NotConfigured
    s = db.get(Source, sid) or _404()
    try:
        items = fetch_source(s, get_config(db))
        return {"ok": True, "count": len(items), "sample": [i.title for i in items[:5]]}
    except NotConfigured as e:
        return {"ok": False, "pending": True, "error": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ---------------- música ----------------
def _track(t: MusicTrack) -> dict:
    return {c: getattr(t, c) for c in ("id", "title", "artist", "license", "license_url", "attribution", "mood", "duration", "enabled")}


@api.get("/music")
def music_list(db: Session = Depends(get_db)):
    return [_track(t) for t in db.scalars(select(MusicTrack).order_by(MusicTrack.id.desc())).all()]


@api.post("/music")
def music_upload(file: UploadFile = File(...), title: str = Form(...), artist: str = Form(""), license: str = Form(...),
                 license_url: str = Form(""), attribution: str = Form(""), mood: str = Form("neutral"), db: Session = Depends(get_db)):
    if not license.strip():
        raise HTTPException(400, "Indica la licencia de la pista (p. ej. 'YouTube Audio Library', 'Pixabay Content License', 'CC BY 4.0')")
    d = get_settings().media_dir / "music"
    d.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in (file.filename or "track.mp3") if c.isalnum() or c in "._-")[-80:]
    dest = d / f"{int(datetime.now().timestamp())}_{safe}"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        dur = ffmpeg_utils.duration(str(dest))
    except Exception:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "Archivo de audio no válido")
    lic = license if license.lower().startswith("licencia del usuario") else license
    t = MusicTrack(title=title, artist=artist, file_path=str(dest), license=lic, license_url=license_url, attribution=attribution,
                   mood=mood, duration=dur)
    db.add(t)
    db.commit()
    return _track(t)


@api.patch("/music/{tid}")
def music_toggle(tid: int, body: dict, db: Session = Depends(get_db)):
    t = db.get(MusicTrack, tid) or _404()
    for k in ("enabled", "mood", "title", "artist", "attribution"):
        if k in body:
            setattr(t, k, body[k])
    db.commit()
    return _track(t)


@api.delete("/music/{tid}")
def music_delete(tid: int, db: Session = Depends(get_db)):
    t = db.get(MusicTrack, tid) or _404()
    Path(t.file_path).unlink(missing_ok=True)
    db.delete(t)
    db.commit()
    return {"ok": True}


# ---------------- integraciones ----------------
def integrations_status(db: Session) -> list[dict]:
    s = get_settings()
    media = configured_providers()
    tts = provider_status()
    acc = youtube.account(db)
    return [
        {"key": "anthropic", "name": "IA de texto (Gemini / Groq / Claude)", "configured": llm.is_configured(), "required": True, "paid": False,
         "env": ["GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"], "detail": f"En uso: {llm.describe()}"},
        {"key": "youtube_oauth", "name": "YouTube (OAuth 2.0)", "configured": youtube.oauth_configured(), "required": True, "paid": False,
         "env": ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"],
         "detail": (f"Canal conectado: {acc.channel_title}" if acc else "Canal no conectado"), "connected": bool(acc)},
        {"key": "tts_edge", "name": "Voz Edge TTS (gratis)", "configured": tts["edge"], "required": False, "paid": False, "env": [],
         "detail": "Sin clave. Servicio no oficial de Microsoft: úsalo para empezar."},
        {"key": "tts_elevenlabs", "name": "Voz ElevenLabs", "configured": tts["elevenlabs"], "required": False, "paid": True, "env": ["ELEVENLABS_API_KEY"]},
        {"key": "tts_openai", "name": "Voz OpenAI TTS", "configured": tts["openai"], "required": False, "paid": True, "env": ["OPENAI_API_KEY"]},
        {"key": "tts_piper", "name": "Voz Piper (local, gratis)", "configured": tts["piper"], "required": False, "paid": False,
         "env": ["PIPER_MODEL_MALE", "PIPER_MODEL_FEMALE"]},
        {"key": "pexels", "name": "Pexels (fotos y vídeos)", "configured": media["pexels"], "required": False, "paid": False, "env": ["PEXELS_API_KEY"]},
        {"key": "pixabay", "name": "Pixabay (fotos y vídeos)", "configured": media["pixabay"], "required": False, "paid": False, "env": ["PIXABAY_API_KEY"]},
        {"key": "unsplash", "name": "Unsplash (fotos)", "configured": media["unsplash"], "required": False, "paid": False, "env": ["UNSPLASH_ACCESS_KEY"]},
        {"key": "wikimedia", "name": "Wikimedia Commons", "configured": True, "required": False, "paid": False, "env": [], "detail": "Sin clave; sólo CC0/CC BY/CC BY-SA"},
        {"key": "ai_images", "name": "Imágenes IA (OpenAI)", "configured": media["ai_images"], "required": False, "paid": True, "env": ["OPENAI_API_KEY"]},
        {"key": "youtube_api_key", "name": "Tendencias de YouTube", "configured": bool(s.youtube_api_key), "required": False, "paid": False, "env": ["YOUTUBE_API_KEY"]},
        {"key": "reddit", "name": "Reddit API", "configured": bool(s.reddit_client_id and s.reddit_client_secret), "required": False, "paid": False,
         "env": ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET"]},
        {"key": "newsapi", "name": "NewsAPI", "configured": bool(s.newsapi_key), "required": False, "paid": True, "env": ["NEWSAPI_KEY"]},
        {"key": "s3", "name": "Almacenamiento cloud (S3/R2)", "configured": storage.s3_configured(), "required": False, "paid": True,
         "env": ["S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "S3_ENDPOINT_URL"]},
    ]


@api.get("/integrations")
def integrations(db: Session = Depends(get_db)):
    acc = youtube.account(db)
    s = get_settings()
    return {"items": integrations_status(db),
            "youtube": {"connected": bool(acc), "channel": acc.channel_title if acc else None, "channel_id": acc.channel_id if acc else None,
                        "quota_used": youtube.quota_used(db), "quota_limit": s.youtube_daily_quota,
                        "uploads_left_today": youtube.uploads_left_today(db), "redirect_uri": s.youtube_redirect_uri}}


@api.post("/integrations/{key}/test")
def integration_test(key: str, db: Session = Depends(get_db)):
    import httpx
    s = get_settings()
    try:
        if key == "anthropic":
            from pydantic import BaseModel as BM

            class Ping(BM):
                ok: bool
            llm.structured("Responde ok=true", Ping, "Test de conexión", fast=True, effort="low", max_tokens=2000, rounds=1)
        elif key == "pexels":
            from app.services.media.providers import pexels_photos
            if not s.pexels_api_key:
                raise RuntimeError("Pendiente de configuración")
            pexels_photos("city", 1)
        elif key == "youtube_oauth":
            if not youtube.account(db):
                raise RuntimeError("Canal no conectado")
            youtube.spend(db, 1)
            youtube.client(db).channels().list(part="id", mine=True).execute()
        elif key == "tts_elevenlabs":
            r = httpx.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": s.elevenlabs_api_key}, timeout=20)
            r.raise_for_status()
            return {"ok": True, "voices": [{"id": v["voice_id"], "name": v["name"]} for v in r.json().get("voices", [])]}
        elif key in ("tts_openai", "ai_images"):
            r = httpx.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {s.openai_api_key}"}, timeout=20)
            r.raise_for_status()
        else:
            return {"ok": None, "message": "Sin prueba automática para esta integración"}
        return {"ok": True}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}


# ---------------- YouTube OAuth ----------------
@api.get("/youtube/connect")
def youtube_connect():
    try:
        return {"url": youtube.auth_url(sign_state(f"yt{int(datetime.now().timestamp())}"))}
    except youtube.YouTubeNotConfigured as e:
        raise HTTPException(400, str(e))


@public.get("/youtube/oauth/callback")
def youtube_callback(code: str | None = None, state: str = "", error: str | None = None, db: Session = Depends(get_db)):
    base = get_settings().public_base_url.rstrip("/")
    if error or not code or not verify_state(state):
        return RedirectResponse(f"{base}/integraciones?youtube=error&reason={error or 'state'}")
    try:
        acc = youtube.handle_callback(db, code)
        log_event("youtube", f"Canal conectado: {acc.channel_title}", db=db)
        db.commit()
        return RedirectResponse(f"{base}/integraciones?youtube=ok")
    except Exception as e:  # noqa: BLE001
        log_event("youtube", f"Error conectando canal: {e}", "error")
        return RedirectResponse(f"{base}/integraciones?youtube=error&reason=token")


@api.post("/youtube/disconnect")
def youtube_disconnect(db: Session = Depends(get_db)):
    acc = youtube.account(db)
    if acc:
        db.delete(acc)
        db.commit()
    return {"ok": True}


# ---------------- analítica ----------------
@api.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    rows = optimizer.performance_rows(db)
    scores = optimizer._score(rows)
    published = db.scalars(select(Video).where(Video.youtube_video_id.isnot(None)).order_by(Video.published_at.desc().nullslast()).limit(50)).all()
    totals = Counter()
    for v in published:
        if v.stats:
            s = v.stats[-1]
            totals["views"] += s.views
            totals["likes"] += s.likes
            totals["comments"] += s.comments
            totals["subs"] += s.subscribers_gained or 0
    rets = [r["avg_view_percentage"] for r in rows if r["avg_view_percentage"] is not None]
    return {
        "totals": {**totals, "videos": len(published), "avg_retention": round(sum(rets) / len(rets), 1) if rets else None},
        "by_category": optimizer.breakdown(rows, "category", scores), "by_hour": optimizer.breakdown(rows, "hour", scores),
        "by_duration": optimizer.breakdown(rows, "duration_bucket", scores), "by_hook": optimizer.breakdown(rows, "hook_style", scores),
        "by_style": optimizer.breakdown(rows, "visual_style", scores), "by_voice": optimizer.breakdown(rows, "voice", scores),
        "videos": [video_brief(v) | {"stats": (lambda s: s and {"views": s.views, "likes": s.likes, "comments": s.comments,
                                                                 "avg_view_percentage": s.avg_view_percentage, "subscribers_gained": s.subscribers_gained,
                                                                 "engaged_views": s.engaged_views})(v.stats[-1] if v.stats else None)} for v in published],
        "learned": get_app_settings(db).learned or {}, "connected": bool(youtube.account(db)),
    }


@api.post("/analytics/refresh")
def analytics_refresh(db: Session = Depends(get_db)):
    if not youtube.account(db):
        raise HTTPException(400, "YouTube pendiente de configuración")
    tasks().stats_task.delay()
    return {"queued": True}


@api.post("/analytics/optimize")
def analytics_optimize(db: Session = Depends(get_db)):
    return optimizer.optimize(db)


# ---------------- registros ----------------
@api.get("/logs")
def logs(level: str | None = None, component: str | None = None, limit: int = Query(200, le=1000), db: Session = Depends(get_db)):
    stmt = select(ActivityLog)
    if level:
        stmt = stmt.where(ActivityLog.level.in_(level.split(",")))
    if component:
        stmt = stmt.where(ActivityLog.component == component)
    rows = db.scalars(stmt.order_by(ActivityLog.ts.desc()).limit(limit)).all()
    return [{"id": l.id, "ts": l.ts.isoformat(), "level": l.level, "component": l.component, "message": l.message,
             "story_id": l.story_id, "video_id": l.video_id, "details": l.details} for l in rows]


def _404():
    raise HTTPException(404, "No encontrado")
