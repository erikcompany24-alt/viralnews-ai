"""Las imágenes que no encajan con la escena se descartan; si ninguna encaja se usa un gráfico propio."""
from pathlib import Path

from PIL import Image

from app.db import SessionLocal, init_db
from app.models import Story, Video
from app.services import llm
from app.services.media import finder, providers as P

SEG = {"narration": "El actor Michael Caine ha muerto a los 93 años.", "on_screen_text": "Adiós a Michael Caine",
       "visual": {"type": "photo", "search_query_en": "old cinema", "search_query_alt": "", "entity": "Michael Caine",
                  "ai_prompt": "", "graphic_value": "", "graphic_label": ""}}
from app.services.render.styles import BASE_STYLES, pick_style  # noqa: E402
STYLE = pick_style(1, list(BASE_STYLES))


def _setup(tmp_path, monkeypatch, scores):
    init_db()
    img = tmp_path / "src.jpg"; Image.new("RGB", (1200, 1600), (120, 100, 90)).save(img)
    cand = lambda i, prov: P.Candidate("photo", prov, f"{prov}{i}", str(img), f"https://x/{prov}{i}", "CC0", "", "a", False, 1200, 1600)
    monkeypatch.setattr(P, "wikimedia_photos", lambda q, n=8: [cand(1, "wikimedia")])
    monkeypatch.setattr(finder, "_search", lambda k, q: [cand(2, "pexels"), cand(3, "pexels")])
    monkeypatch.setattr(P, "download", lambda c, dest: (Path(dest).write_bytes(Path(c.download_url).read_bytes()), str(dest))[1])
    it = iter(scores)
    monkeypatch.setattr(llm, "image_matches", lambda path, text, entity="": next(it))
    db = SessionLocal()
    st = Story(title="t", summary="", category="ciencia", source_count=2, verified=True, status="in_production")
    db.add(st); db.flush()
    v = Video(story_id=st.id, status="assets", title="t"); db.add(v); db.commit()
    return db, v


def test_rejects_unrelated_then_accepts(tmp_path, monkeypatch):
    db, v = _setup(tmp_path, monkeypatch, [2, 8])
    a = finder.find_assets_for_scene(db, v, 0, SEG, STYLE, False, set(), tmp_path, False)
    assert a.provider == "pexels" and a.external_id == "pexels2"
    db.close()


def test_entity_from_wikimedia_first(tmp_path, monkeypatch):
    db, v = _setup(tmp_path, monkeypatch, [9])
    a = finder.find_assets_for_scene(db, v, 0, SEG, STYLE, False, set(), tmp_path, False)
    assert a.provider == "wikimedia"
    db.close()


def test_nothing_fits_uses_graphic(tmp_path, monkeypatch):
    db, v = _setup(tmp_path, monkeypatch, [1, 1, 1])
    a = finder.find_assets_for_scene(db, v, 0, SEG, STYLE, False, set(), tmp_path, False)
    assert a.kind == "graphic"
    db.close()
