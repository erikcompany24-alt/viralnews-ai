"""Registro de actividad persistente (visible en el panel) + logging estándar."""
import logging

from app.db import session_scope
from app.models import ActivityLog

logger = logging.getLogger("shorts")


def log_event(component: str, message: str, level: str = "info", story_id=None, video_id=None, details=None, db=None):
    getattr(logger, "warning" if level == "warning" else level if level in ("info", "error") else "info")(
        "[%s] %s", component, message)
    entry = ActivityLog(component=component, message=message[:4000], level=level,
                        story_id=story_id, video_id=video_id, details=details)
    if db is not None:
        db.add(entry)
        return
    try:
        with session_scope() as s:
            s.add(entry)
    except Exception:  # el log nunca debe tumbar el pipeline
        logger.exception("No se pudo guardar el log")
