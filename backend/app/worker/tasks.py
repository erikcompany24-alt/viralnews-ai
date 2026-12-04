"""Tareas en segundo plano. El 'tick' de automatización se ejecuta cada minuto (Celery beat)
y decide qué hacer según la configuración vigente, así los cambios del panel se aplican al momento."""
from datetime import datetime, timedelta, timezone

import redis
from googleapiclient.errors import HttpError
from sqlalchemy import func, select

from app.activity import log_event
from app.config import get_settings
from app.db import SessionLocal
from app.models import Source, Story, Video
from app.services import optimizer, pipeline, scheduler, selection, youtube
from app.services.crawler.crawler import crawl_all
from app.settings_store import get_app_settings, get_config
from app.worker.celery_app import celery

r = redis.Redis.from_url(get_settings().redis_url)
IN_PRODUCTION = ("queued", "scripting", "voice", "assets", "rendering", "qc")


def _due(key: str, minutes: float) -> bool:
    last = r.get(key)
    if last and datetime.now(timezone.utc) - datetime.fromisoformat(last.decode()) < timedelta(minutes=minutes):
        return False
    return True


def _mark(key: str):
    r.set(key, datetime.now(timezone.utc).isoformat())


@celery.task
def automation_tick():
    if not r.set("lock:tick", "1", nx=True, ex=55):
        return "busy"
    db = SessionLocal()
    try:
        row = get_app_settings(db)
        r.set("heartbeat:tick", datetime.now(timezone.utc).isoformat())
        if _due("last:recover", 5):
            _mark("last:recover")
            recover_stuck_videos(db)
        if not row.automation_enabled:
            _status("Automatización detenida: pulsa ACTIVAR AUTOMATIZACIÓN.")
            return "paused"
        config = get_config(db)
        if _due("last:crawl", config["crawl_interval_minutes"]):
            _mark("last:crawl")
            crawl_task.delay()
        if _due("last:analyze", 10):
            _mark("last:analyze")
            analyze_task.delay()
        if config["mode"] != "manual":
            plan_production(db, config)
        if _due("last:expire", 15):
            _mark("last:expire")
            expire_unreviewed(db, config)
        schedule_uploads(db)
        if youtube.account(db) and _due("last:status", 15):
            _mark("last:status")
            check_published.delay()
        if youtube.account(db) and _due("last:stats", config["stats_interval_minutes"]):
            _mark("last:stats")
            stats_task.delay()
        return "ok"
    finally:
        db.close()
        r.delete("lock:tick")


def plan_production(db, config):
    """Automático: produce lo justo para llenar los huecos de publicación.
    Supervisado: mantiene una bandeja de vídeos listos para revisar (independiente de cuántos se publican al día)."""
    in_prod = db.scalar(select(func.count(Video.id)).where(Video.status.in_(IN_PRODUCTION))) or 0
    ready = db.scalar(select(func.count(Video.id)).where(Video.status.in_(["pending_review", "approved"]))) or 0
    created_24h = db.scalar(select(func.count(Video.id)).where(Video.created_at >= datetime.now(timezone.utc) - timedelta(hours=24))) or 0
    if config["mode"] == "automatic":
        free = scheduler.free_slots_within(db, config, 36)
        need = free + config["production_buffer"] - in_prod - ready
        cap = int(config["videos_per_day"] * 1.5) + config["production_buffer"] - created_24h
        need = min(need, cap, 3)  # máx. 3 nuevas producciones por tick
        if need <= 0:
            _status("Al día: hay vídeos suficientes para los próximos huecos de publicación." if cap > 0 else
                    f"Tope diario alcanzado ({created_24h} vídeos creados en 24 h).")
            return
    else:
        qmax = int(config.get("review_queue_max") or 0)
        maxday = int(config.get("max_created_per_day", 20))
        cap = maxday - created_24h
        if cap <= 0:
            _status(f"Pausado hasta mañana: ya se han creado {created_24h} vídeos en las últimas 24 h y el tope es {maxday} "
                    "(Configuración → Bandeja de revisión → Máx. vídeos creados al día).")
            return
        if qmax > 0 and in_prod + ready >= qmax:
            _status(f"Bandeja llena: {ready} vídeos esperan tu revisión (máximo {qmax}).")
            return
        if in_prod >= 2:
            _status(f"Creando {in_prod} vídeos ahora mismo.")
            return
        need = min((qmax - in_prod - ready) if qmax > 0 else 2, cap, 2 - in_prod)
    picked = selection.pick_for_production(db, need)
    if picked:
        _status(f"Creando {len(picked)} vídeo(s) nuevo(s).")
    else:
        rs = selection.LAST_REASONS
        _status(f"Esperando noticias nuevas aptas: de {rs.get('candidatas', 0)} recientes, {rs.get('no_recomendada', 0)} no "
                f"recomendadas, {rs.get('sin_contrastar', 0)} sin contrastar, {rs.get('puntuacion_baja', 0)} con puntuación baja "
                f"y {rs.get('duplicada', 0)} ya usadas.")
    if not picked and _due("last:nopick", 30):
        _mark("last:nopick")
        rs = selection.LAST_REASONS
        log_event("pipeline", f"Esperando noticias nuevas que cumplan los criterios: de {rs.get('candidatas', 0)} analizadas recientes, "
                  f"{rs.get('no_recomendada', 0)} no recomendadas por la IA, {rs.get('sin_contrastar', 0)} sin contrastar en "
                  f"{config.get('min_sources', 2)} medios, {rs.get('puntuacion_baja', 0)} con puntuación < {rs.get('min_score', '?')} "
                  f"y {rs.get('duplicada', 0)} ya usadas. Puedes bajar «Puntuación mínima» en Configuración.", db=db)
    for st in picked:
        v = pipeline.create_video_for_story(db, st, config)
        log_event("pipeline", f"Noticia seleccionada para vídeo: {st.title}", story_id=st.id, video_id=v.id, db=db)
        db.commit()
        produce_video.delay(v.id)


def expire_unreviewed(db, config) -> int:
    """Vídeos pendientes de revisar cuya noticia ya no es actual: se eliminan para no publicar noticias viejas."""
    hours = int(config.get("review_expiry_hours") or 0)
    if hours <= 0:
        return 0  # 0 = no caducan nunca
    limit = datetime.now(timezone.utc) - timedelta(hours=hours)
    n = 0
    for v in db.scalars(select(Video).where(Video.status == "pending_review")).all():
        seen = v.story.first_seen if v.story else v.created_at
        if seen and (seen if seen.tzinfo else seen.replace(tzinfo=timezone.utc)) < limit:
            if v.story is not None:
                v.story.status, v.story.discard_reason = "discarded", "Caducada sin revisar"
            pipeline.delete_video_files(v)
            db.delete(v)
            n += 1
    if n:
        db.commit()
        log_event("pipeline", f"{n} vídeo(s) sin revisar eliminados porque la noticia tiene más de {hours} h", db=db)
    return n


def schedule_uploads(db):
    s = get_settings()
    if not youtube.account(db):
        return
    lead = timedelta(minutes=s.youtube_upload_lead_minutes)
    due = db.scalars(select(Video).where(Video.status == "scheduled", Video.scheduled_at <= datetime.now(timezone.utc) + lead)
                     .order_by(Video.scheduled_at)).all()
    left = youtube.uploads_left_today(db)
    for v in due[:left]:
        v.status = "uploading"
        v.stage_detail = "En cola de subida"
        db.commit()
        upload_video.delay(v.id)
    if due and left == 0:
        log_event("youtube", "Cuota diaria agotada: subidas pendientes esperan al reinicio de cuota", "warning", db=db)
        db.commit()


@celery.task(autoretry_for=(Exception,), retry_backoff=60, max_retries=2)
def crawl_task(source_id: int | None = None):
    db = SessionLocal()
    try:
        return crawl_all(db, source_id)
    finally:
        db.close()


@celery.task
def analyze_task():
    db = SessionLocal()
    try:
        return selection.analyze_candidates(db)
    except Exception as e:  # noqa: BLE001
        log_event("ia", f"Error en análisis IA: {e}", "error")
        raise
    finally:
        db.close()


VIDEO_TIME_LIMIT = 30 * 60          # tiempo máximo por vídeo
STALE_MINUTES = 20                  # sin avances durante este tiempo => se considera atascado


def _video_lock(video_id: int) -> str:
    return f"lock:video:{video_id}"


@celery.task(bind=True, acks_late=True, time_limit=VIDEO_TIME_LIMIT + 120, soft_time_limit=VIDEO_TIME_LIMIT)
def produce_video(self, video_id: int, from_step: str = "script"):
    # Evita que el mismo vídeo se produzca dos veces a la vez (p. ej. si un mensaje se reentrega tras un reinicio).
    if not r.set(_video_lock(video_id), "1", nx=True, ex=VIDEO_TIME_LIMIT + 300):
        return "duplicado"
    db = SessionLocal()
    try:
        v = db.get(Video, video_id)
        if v is None or v.status not in IN_PRODUCTION:
            return "ya no está en producción"
        pipeline.produce(db, video_id, from_step)
    finally:
        db.close()
        r.delete(_video_lock(video_id))


def recover_stuck_videos(db, on_startup: bool = False) -> int:
    """Vídeos que se quedaron a medias (reinicio, actualización, apagado del PC): se reintentan una vez
    automáticamente y, si vuelven a atascarse, se marcan como error para poder pulsar «Regenerar»."""
    limit = datetime.now(timezone.utc) - timedelta(minutes=0 if on_startup else STALE_MINUTES)
    stuck = db.scalars(select(Video).where(Video.status.in_(IN_PRODUCTION), Video.updated_at <= limit)).all()
    n = 0
    for v in stuck:
        if r.exists(_video_lock(v.id)):
            continue  # se está procesando ahora mismo
        key = f"recovered:{v.id}"
        if r.get(key):
            v.status, v.stage_detail = "failed", "Error"
            v.error = "La producción se interrumpió dos veces (¿se apagó el PC o se reinició la app?). Pulsa «Regenerar» para intentarlo de nuevo."
            pipeline.release_story(v.story, exclude_id=v.id)
            db.commit()
            log_event("pipeline", f"Vídeo #{v.id} atascado: marcado como error", "warning", video_id=v.id, db=db)
        else:
            r.set(key, "1", ex=24 * 3600)
            v.status, v.progress, v.stage_detail = "queued", 0, "Reanudando tras una interrupción"
            db.commit()
            produce_video.delay(v.id)
            log_event("pipeline", f"Vídeo #{v.id} se quedó a medias: se reanuda automáticamente", "warning", video_id=v.id, db=db)
        n += 1
    return n


@celery.task(bind=True, max_retries=4)
def upload_video(self, video_id: int):
    db = SessionLocal()
    try:
        v = db.get(Video, video_id)
        config = get_config(db)
        v.stage_detail = "Subiendo a YouTube"
        db.commit()
        try:
            yid = youtube.upload(db, v, v.scheduled_at, config["privacy_after_publish"], config["made_for_kids"], config["youtube_category_id"])
        except youtube.QuotaExceeded as e:
            v.status, v.stage_detail, v.error = "scheduled", "Esperando cuota", str(e)
            db.commit()
            log_event("youtube", str(e), "warning", video_id=v.id)
            return
        except HttpError as e:
            reason = str(e)
            v.attempts += 1
            if e.resp.status in (500, 502, 503, 504) and self.request.retries < self.max_retries:
                v.status, v.stage_detail = "scheduled", "Reintentando subida"
                db.commit()
                raise self.retry(countdown=120 * (self.request.retries + 1))
            v.status, v.error, v.stage_detail = "failed", f"YouTube: {reason[:800]}", "Error de publicación"
            db.commit()
            log_event("youtube", f"Error subiendo vídeo #{v.id}: {reason[:500]}", "error", video_id=v.id)
            return
        now = datetime.now(timezone.utc)
        v.youtube_video_id, v.uploaded_at, v.error = yid, now, None
        if v.scheduled_at and v.scheduled_at > now + timedelta(minutes=15):
            v.status, v.stage_detail = "uploaded", "Subido y programado en YouTube"
        else:
            v.status, v.published_at, v.stage_detail = "published", now, "Publicado"
        db.commit()
        log_event("youtube", f"Vídeo #{v.id} subido a YouTube ({yid})", video_id=v.id)
    finally:
        db.close()


@celery.task
def check_published():
    db = SessionLocal()
    try:
        vids = db.scalars(select(Video).where(Video.status == "uploaded")).all()
        st = youtube.video_status(db, [v.youtube_video_id for v in vids])
        for v in vids:
            s = st.get(v.youtube_video_id)
            if s is None:
                v.status, v.error = "failed", "El vídeo ya no existe en YouTube"
            elif s.get("privacyStatus") == "public" or (s.get("privacyStatus") == "unlisted" and not s.get("publishAt")):
                v.status, v.published_at, v.stage_detail = "published", v.scheduled_at or datetime.now(timezone.utc), "Publicado"
            elif s.get("uploadStatus") in ("rejected", "failed"):
                v.status, v.error = "failed", f"YouTube: {s.get('rejectionReason') or s.get('failureReason')}"
        db.commit()
    finally:
        db.close()


@celery.task
def stats_task():
    db = SessionLocal()
    try:
        n = youtube.refresh_stats(db)
        if _due("last:optimize", 6 * 60):
            _mark("last:optimize")
            optimizer.optimize(db)
        return n
    except Exception as e:  # noqa: BLE001
        log_event("analitica", f"Error actualizando estadísticas: {e}", "error")
        raise
    finally:
        db.close()


@celery.task
def optimize_task():
    db = SessionLocal()
    try:
        return optimizer.optimize(db)
    finally:
        db.close()


def system_health() -> dict:
    hb = r.get("heartbeat:tick")
    try:
        workers = celery.control.inspect(timeout=1.0).ping() or {}
    except Exception:  # noqa: BLE001
        workers = {}
    return {"scheduler_last_tick": hb.decode() if hb else None, "workers": list(workers.keys()),
            "last_crawl": (r.get("last:crawl") or b"").decode() or None,
            "production_status": (r.get("production:status") or b"").decode() or None}


def _status(msg: str):
    """Qué está haciendo (o por qué no) la producción automática; se muestra en el Panel."""
    r.set("production:status", msg, ex=3600)


__all__ = ["Source", "Story"]
