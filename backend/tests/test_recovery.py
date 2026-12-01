"""Los vídeos que se quedan a medias se reanudan una vez y, si vuelven a atascarse, quedan en error."""
from datetime import datetime, timedelta, timezone

from app.db import SessionLocal, init_db
from app.models import Story, Video
from app.worker import tasks


def test_stuck_video_is_resumed_then_failed(monkeypatch):
    init_db()
    sent = []
    monkeypatch.setattr(tasks.produce_video, "delay", lambda vid, *a: sent.append(vid))
    db = SessionLocal()
    st = Story(title="Atascada", summary="", category="ciencia", source_count=2, verified=True,
               status="in_production", first_seen=datetime.now(timezone.utc))
    db.add(st); db.flush()
    v = Video(story_id=st.id, status="rendering", title="Atascado")
    db.add(v); db.commit()
    tasks.r.delete(f"recovered:{v.id}", f"lock:video:{v.id}")
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    db.query(Video).filter(Video.id == v.id).update({"updated_at": old}, synchronize_session=False); db.commit()

    assert tasks.recover_stuck_videos(db) == 1
    db.refresh(v)
    assert v.status == "queued" and sent == [v.id]

    v.status = "rendering"; db.commit()
    db.query(Video).filter(Video.id == v.id).update({"updated_at": old}, synchronize_session=False); db.commit()
    tasks.recover_stuck_videos(db)
    db.refresh(v)
    assert v.status == "failed" and "Regenerar" in v.error
    assert db.get(Story, st.id).status != "in_production"
    tasks.r.delete(f"recovered:{v.id}")
    db.close()


def test_recent_video_not_touched(monkeypatch):
    init_db()
    monkeypatch.setattr(tasks.produce_video, "delay", lambda *a: None)
    db = SessionLocal()
    st = Story(title="En curso", summary="", category="ciencia", source_count=2, verified=True,
               status="in_production", first_seen=datetime.now(timezone.utc))
    db.add(st); db.flush()
    v = Video(story_id=st.id, status="voice", title="En curso")
    db.add(v); db.commit()
    tasks.recover_stuck_videos(db)
    db.refresh(v)
    assert v.status == "voice"
    db.close()
