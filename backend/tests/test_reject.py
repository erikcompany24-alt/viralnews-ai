"""Rechazar un vídeo lo elimina del todo (también de YouTube) y descarta la noticia."""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db
from app.main import app
from app.models import Story, Video
from app.security import require_auth
from app.services import youtube


def test_reject_deletes_everywhere(monkeypatch):
    init_db()
    deleted = []
    monkeypatch.setattr(youtube, "delete_video", lambda db, yid: deleted.append(yid))
    app.dependency_overrides[require_auth] = lambda: 1
    db = SessionLocal()
    st = Story(title="Prueba rechazo", summary="", category="ciencia", source_count=2, verified=True,
               status="done", first_seen=datetime.now(timezone.utc))
    db.add(st); db.flush()
    v = Video(story_id=st.id, status="published", title="Vídeo de prueba", youtube_video_id="abc123")
    db.add(v); db.commit()
    vid, sid = v.id, st.id
    db.close()
    try:
        r = TestClient(app).post(f"/api/videos/{vid}/reject")
        assert r.status_code == 200, r.text
    finally:
        app.dependency_overrides.clear()
    db = SessionLocal()
    assert db.get(Video, vid) is None
    assert db.get(Story, sid).status == "discarded"
    assert deleted == ["abc123"]
    db.close()
