import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api, public
from app.config import get_settings
from app.db import SessionLocal, init_db
from app import secrets_store
from app.settings_store import get_app_settings, seed_sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Shorts Factory API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[get_settings().public_base_url], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(public)
app.include_router(api)


@app.on_event("startup")
def startup():
    init_db()
    db = SessionLocal()
    try:
        get_app_settings(db)
        seed_sources(db)
        secrets_store.apply(force=True, db=db)
        _purge_rejected(db)
    finally:
        db.close()


def _purge_rejected(db):
    """Los vídeos rechazados con versiones anteriores se quedaban en la lista: ahora se eliminan del todo."""
    from sqlalchemy import select
    from app.models import Video
    from app.services import pipeline
    for v in db.scalars(select(Video).where(Video.status == "rejected")).all():
        if v.story is not None:
            v.story.status, v.story.discard_reason = "discarded", "Vídeo rechazado"
        pipeline.delete_video_files(v)
        db.delete(v)
    db.commit()
