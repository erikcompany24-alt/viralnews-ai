"""Prueba de extremo a extremo del motor de producción (guion → voz → recursos → montaje → QC → programación).

Los servicios externos de pago se sustituyen SÓLO en el test por dobles locales:
  - guion: un objeto Script fijo (la llamada real usa Claude)
  - voz: síntesis local con flite de FFmpeg (la app usa ElevenLabs/OpenAI/Edge/Piper)
  - bancos de imágenes: una foto y un clip generados localmente (la app usa Pexels/Pixabay/Unsplash/Commons)
Todo lo demás (alineación de subtítulos, composición FFmpeg, QC, programación) es el código real."""
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from app.db import SessionLocal, init_db
from app.models import NewsItem, Story, Video
from app.services import ffmpeg_utils as ff, pipeline, scriptwriter
from app.services.media import finder, providers as P
from app.services.tts import engine
from app.settings_store import update_config

SCRIPT = scriptwriter.Script(
    hook_style="dato_impactante", tone="sorprendente",
    segments=[
        scriptwriter.Segment(role="hook", narration="Un cometa se podrá ver a simple vista esta semana.", on_screen_text="Cometa visible",
                             emphasis_words=["cometa"], visual=scriptwriter.Visual(type="photo", search_query_en="comet night sky", ai_prompt="a bright comet over mountains")),
        scriptwriter.Segment(role="context", narration="Los astrónomos confirman que su brillo ha aumentado mucho en los últimos días.", on_screen_text="Brillo récord",
                             emphasis_words=["brillo"], visual=scriptwriter.Visual(type="video", search_query_en="telescope observatory", ai_prompt="")),
        scriptwriter.Segment(role="development", narration="Se verá mejor al amanecer, mirando hacia el este, lejos de las luces de la ciudad.", on_screen_text="Al amanecer",
                             emphasis_words=["amanecer"], visual=scriptwriter.Visual(type="photo", search_query_en="sunrise horizon", ai_prompt="")),
        scriptwriter.Segment(role="twist", narration="Y lo más impactante: no volverá a pasar cerca hasta dentro de ochenta mil años.", on_screen_text="80.000 años",
                             emphasis_words=["ochenta"], visual=scriptwriter.Visual(type="graphic", search_query_en="", ai_prompt="", graphic_value="80.000", graphic_label="años hasta su regreso")),
        scriptwriter.Segment(role="closing", narration="¿Vas a madrugar para verlo? Cuéntamelo en los comentarios.", on_screen_text="¿Lo verás?",
                             emphasis_words=["comentarios"], visual=scriptwriter.Visual(type="photo", search_query_en="people looking sky", ai_prompt="")),
    ],
    title="Un cometa visible a simple vista: no volverá en 80.000 años", description="Los astrónomos confirman el brillo del cometa.",
    hashtags=["#cometa", "#astronomia", "#shorts"], tags=["cometa", "astronomía"], music_mood="epic", facts_used=["brillo", "80.000 años"])


def fake_flite(text, model, out_wav):
    p = Path(out_wav).with_suffix(".txt")
    p.write_text(text)
    ff.run(["-f", "lavfi", "-i", f"flite=textfile={p}", "-ar", "22050", str(out_wav)])


def make_local_media(tmp: Path):
    img = Image.new("RGB", (1600, 1000), (30, 60, 120))
    d = ImageDraw.Draw(img)
    for i in range(0, 1600, 80):
        d.line([(i, 0), (1600 - i, 1000)], fill=(200, 200, 255), width=6)
    img.save(tmp / "photo.jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:d=4:r=30", "-pix_fmt", "yuv420p", str(tmp / "clip.mp4")], check=True)


def test_full_production(monkeypatch, tmp_path):
    init_db()
    make_local_media(tmp_path)
    monkeypatch.setattr(scriptwriter, "generate_script", lambda *a, **k: SCRIPT)
    monkeypatch.setattr(scriptwriter, "review_script", lambda *a, **k: scriptwriter.ScriptReview(
        factual_ok=True, language_ok=True, title_coherent=True, hook_strength=8, issues=[]))
    monkeypatch.setattr(engine, "_piper", fake_flite)
    n = {"i": 0}

    def fake_search(kind_pref, q):
        n["i"] += 1
        if kind_pref == "video":
            return [P.Candidate("video", "pexels", f"v{n['i']}", str(tmp_path / "clip.mp4"), "https://pexels.com/x", "Pexels License", "", "Autor", False, 1280, 720, 4)]
        return [P.Candidate("photo", "pexels", f"p{n['i']}", str(tmp_path / "photo.jpg"), "https://pexels.com/y", "Pexels License", "", "Autor", False, 1600, 1000)]
    monkeypatch.setattr(finder, "_search", fake_search)
    monkeypatch.setattr(P, "download", lambda c, dest: (Path(dest).write_bytes(Path(c.download_url).read_bytes()), str(dest))[1])

    db = SessionLocal()
    update_config(db, {"tts_provider": "piper", "mode": "automatic", "duration_min": 10, "duration_max": 60, "music_enabled": False})
    st = Story(title="Un cometa visible a simple vista sorprende a los astrónomos", summary="", category="ciencia",
               source_count=2, verified=True, status="analyzed", first_seen=datetime.now(timezone.utc))
    db.add(st)
    db.flush()
    db.add_all([NewsItem(source_name="Medio A", domain="a.es", title=st.title, url=f"https://a.es/c{st.id}", story_id=st.id),
                NewsItem(source_name="Medio B", domain="b.es", title=st.title, url=f"https://b.es/c{st.id}", story_id=st.id)])
    db.commit()
    v = pipeline.create_video_for_story(db, st, {"duration_min": 10, "duration_max": 60})
    pipeline.produce(db, v.id)
    db.refresh(v)
    print(v.qc_report)
    info = ff.probe(v.file_path)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    assert (vs["width"], vs["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert v.qc_report["passed"], [c for c in v.qc_report["checks"] if not c["ok"]]
    assert v.status == "scheduled" and v.scheduled_at
    assert {a.kind for a in v.assets} >= {"photo", "video", "graphic"}
    assert len(v.voice["words"]) == sum(len(s.narration.split()) for s in SCRIPT.segments)
    Path("/tmp/sf_last_video.txt").write_text(v.file_path)
    db.close()
