from celery import Celery

from app.config import get_settings

s = get_settings()
celery = Celery("shorts", broker=s.redis_url, backend=s.redis_url, include=["app.worker.tasks"])
celery.conf.update(
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_routes={"app.worker.tasks.produce_video": {"queue": "render"}},
    beat_schedule={
        "automation-tick": {"task": "app.worker.tasks.automation_tick", "schedule": 60.0},
    },
    broker_connection_retry_on_startup=True,
    # Si el worker muere, Redis reentrega el mensaje pasado este tiempo; la recuperación propia actúa antes.
    broker_transport_options={"visibility_timeout": 7200},
)


from celery.signals import task_prerun  # noqa: E402


@task_prerun.connect
def _load_panel_secrets(**_):
    """Cada tarea usa las claves más recientes guardadas desde el panel."""
    from app import secrets_store
    secrets_store.apply()


from celery.signals import worker_ready  # noqa: E402


@worker_ready.connect
def _recover_on_start(**_):
    """Al arrancar (tras reiniciar o actualizar la app) ningún vídeo puede estar procesándose todavía:
    se liberan los bloqueos viejos y se reanudan los que quedaron a medias."""
    from app.db import SessionLocal
    from app.worker import tasks
    for k in tasks.r.scan_iter("lock:video:*"):
        tasks.r.delete(k)
    db = SessionLocal()
    try:
        tasks.recover_stuck_videos(db, on_startup=True)
    except Exception:  # noqa: BLE001
        pass
    finally:
        db.close()
