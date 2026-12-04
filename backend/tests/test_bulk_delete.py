"""Borrado múltiple de vídeos desde la lista del panel."""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db
from app.main import app
from app.models import Story, Video
from app.security import require_auth
from app.services import youtube


def _story(db, title):
    st = Story(title=title, summary="", category="ciencia", source_count=2, verified=True,
               status="in_production", first_seen=datetime.now(timezone.utc))
    db.add(st); db.flush()
    return st


def _call(body):
    app.dependency_overrides[require_auth] = lambda: 1
    try:
        return TestClient(app).post("/api/videos/bulk-delete", json=body)
    finally:
        app.dependency_overrides.clear()


def test_bulk_delete_local_and_skips_youtube(monkeypatch):
    init_db()
    deleted_yt = []
    monkeypatch.setattr(youtube, "delete_video", lambda db, yid: deleted_yt.append(yid))
    db = SessionLocal()
    st = _story(db, "Bulk A")
    a = Video(story_id=st.id, status="pending_review", title="A")
    b = Video(story_id=st.id, status="failed", title="B")
    st2 = _story(db, "Bulk B")
    c = Video(story_id=st2.id, status="published", title="C", youtube_video_id="yt_c")
    d = Video(story_id=st2.id, status="uploading", title="D")
    db.add_all([a, b, c, d]); db.commit()
    ids = [a.id, b.id, c.id, d.id]
    sid = st.id
    db.close()

    r = _call({"ids": ids + [999999]})
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["deleted"]) == sorted(ids[:2])
    assert {s["id"] for s in j["skipped"]} == {ids[2], ids[3]}
    assert deleted_yt == []

    db = SessionLocal()
    assert db.get(Video, ids[0]) is None and db.get(Video, ids[1]) is None
    assert db.get(Video, ids[2]) is not None
    assert db.get(Story, sid).status in ("analyzed", "detected")  # noticia liberada
    db.close()

    r = _call({"ids": [ids[2]], "from_youtube": True})
    assert r.status_code == 200, r.text
    assert r.json()["deleted"] == [ids[2]]
    assert deleted_yt == ["yt_c"]
    db = SessionLocal()
    assert db.get(Video, ids[2]) is None
    db.close()
