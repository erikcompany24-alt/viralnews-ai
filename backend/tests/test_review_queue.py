"""Modo supervisado: crea vídeos para revisar aunque «Vídeos diarios» sea bajo; caducan si la noticia envejece."""
from datetime import datetime, timedelta, timezone

from app.db import SessionLocal, init_db
from app.models import Story, Video
from app.services import pipeline, selection
from app.settings_store import DEFAULTS
from app.worker import tasks


def _cfg(**kw):
    c = dict(DEFAULTS); c.update(mode="supervised", videos_per_day=3, review_queue_max=10, max_created_per_day=20); c.update(kw)
    return c


def test_supervised_fills_review_queue(monkeypatch):
    init_db()
    db = SessionLocal()
    db.query(Video).delete(); db.commit()
    made = []
    stories = [Story(title=f"Noticia {i}", summary="", category="ciencia", source_count=3, verified=True, status="analyzed",
                     first_seen=datetime.now(timezone.utc)) for i in range(5)]
    db.add_all(stories); db.commit()
    monkeypatch.setattr(selection, "pick_for_production", lambda db_, n: stories[:n])
    monkeypatch.setattr(tasks.produce_video, "delay", lambda vid, *a: made.append(vid))
    # ya hay 3 pendientes de revisar (= vídeos diarios): aun así debe seguir creando
    for st in stories[:3]:
        db.add(Video(story_id=st.id, status="pending_review", title=st.title))
    db.commit()
    tasks.plan_production(db, _cfg())
    assert len(made) == 2  # máx. 2 fabricándose a la vez
    tasks.plan_production(db, _cfg())
    assert len(made) == 2  # ya hay 2 en producción
    db.close()


def test_unreviewed_expire(monkeypatch):
    init_db()
    db = SessionLocal()
    monkeypatch.setattr(pipeline, "delete_video_files", lambda v: None)
    st = Story(title="Vieja", summary="", category="ciencia", source_count=3, verified=True, status="in_production",
               first_seen=datetime.now(timezone.utc) - timedelta(hours=30))
    db.add(st); db.flush()
    v = Video(story_id=st.id, status="pending_review", title="Vieja"); db.add(v); db.commit()
    vid = v.id
    assert tasks.expire_unreviewed(db, _cfg(review_expiry_hours=24)) >= 1
    assert db.get(Video, vid) is None and db.get(Story, st.id).status == "discarded"
    db.close()


def test_zero_means_unlimited(monkeypatch):
    init_db()
    db = SessionLocal()
    db.query(Video).delete(); db.commit()
    made = []
    stories = [Story(title=f"Sin límite {i}", summary="", category="ciencia", source_count=3, verified=True, status="analyzed",
                     first_seen=datetime.now(timezone.utc) - timedelta(hours=100)) for i in range(15)]
    db.add_all(stories); db.commit()
    for st in stories[:12]:
        db.add(Video(story_id=st.id, status="pending_review", title=st.title))
    db.commit()
    monkeypatch.setattr(selection, "pick_for_production", lambda db_, n: stories[12:12 + n])
    monkeypatch.setattr(tasks.produce_video, "delay", lambda vid, *a: made.append(vid))
    tasks.plan_production(db, _cfg(review_queue_max=0, max_created_per_day=50))
    assert len(made) == 2
    assert tasks.expire_unreviewed(db, _cfg(review_expiry_hours=0)) == 0
    db.close()
