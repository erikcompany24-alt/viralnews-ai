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
)


from celery.signals import task_prerun  # noqa: E402


@task_prerun.connect
def _load_panel_secrets(**_):
    """Cada tarea usa las claves más recientes guardadas desde el panel."""
    from app import secrets_store
    secrets_store.apply()
