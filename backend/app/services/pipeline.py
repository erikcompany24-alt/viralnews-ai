"""Pipeline de producción de un vídeo: guion → recursos → voz → montaje → control de calidad → programación."""
import difflib
import math
import random
import traceback
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.activity import log_event
from app.models import Asset, MusicTrack, Story, Video
from app.services import qc, scheduler, scriptwriter, storage
from app.services.media.finder import find_assets_for_scene, recently_used
from app.services.render import composer
from app.services.render.styles import pick_style
from app.services.text_utils import normalize
from app.services.tts import engine as tts
from app.settings_store import get_app_settings, get_config

MAX_SCENE_SECONDS = 6.5


class NeedsConfiguration(Exception):
    pass


def _set(db: Session, v: Video, status: str, progress: int, detail: str = ""):
    v.status, v.progress, v.stage_detail = status, progress, detail
    db.commit()


def create_video_for_story(db: Session, story: Story, config: dict) -> Video:
    dmin, dmax = config["duration_min"], config["duration_max"]
    rng = random.Random(story.id)
    v = Video(story_id=story.id, status="queued", target_duration=rng.randint(dmin, dmax))
    story.status = "in_production"
    db.add(v)
    db.commit()
    return v


# ---------- pasos ----------
def step_script(db: Session, v: Video, learned: dict, config: dict):
    _set(db, v, "scripting", 8, "Escribiendo guion con IA")
    feedback = None
    for attempt in range(2):
        script = scriptwriter.generate_script(v.story, v.target_duration, config["narration_style"], learned, feedback)
        review = scriptwriter.review_script(v.story, script)
        if review.factual_ok and review.language_ok and review.title_coherent:
            break
        feedback = review.issues
        log_event("guion", f"Revisión detectó problemas, reescribiendo: {review.issues[:3]}", "warning", video_id=v.id)
    data = script.model_dump()
    if v.script and v.script.get("music_credit"):
        data["music_credit"] = v.script["music_credit"]
    v.script, v.script_review = data, review.model_dump()
    v.title = script.title
    tags = [h if h.startswith("#") else f"#{h}" for h in script.hashtags]
    if "#shorts" not in [t.lower() for t in tags]:
        tags.append("#shorts")
    v.hashtags = tags[:8]
    v.tags = script.tags[:20]
    v.description = script.description
    db.commit()


def _scene_plan(v: Video, seg_times: list[tuple[float, float]]) -> list[tuple[int, int, float, float]]:
    """Divide segmentos largos en varias escenas. Devuelve (scene_idx, seg_idx, start, end)."""
    plan, k = [], 0
    for si, (a, b) in enumerate(seg_times):
        parts = max(1, math.ceil((b - a) / MAX_SCENE_SECONDS))
        step = (b - a) / parts
        for p in range(parts):
            plan.append((k, si, a + p * step, a + (p + 1) * step))
            k += 1
    return plan


def step_voice(db: Session, v: Video, config: dict):
    _set(db, v, "voice", 25, "Generando narración")
    provider = config["tts_provider"]
    gender = config["voice_gender"]
    if gender == "alternate":
        gender = "male" if v.id % 2 else "female"
    voice_id = (config["voices"].get(provider) or {}).get(gender, "")
    if provider == "piper":
        from app.config import get_settings
        s = get_settings()
        voice_id = s.piper_model_male if gender == "male" else s.piper_model_female
    segs = v.script["segments"]
    text = " ".join(s["narration"].strip() for s in segs)
    audio, words = tts.synthesize(text, provider, voice_id, storage.video_dir(v.id))
    # alinear palabras del guion (texto exacto para subtítulos) con las marcas de la voz
    script_tokens = [(tok, si) for si, s in enumerate(segs) for tok in s["narration"].split()]
    a = [normalize(t).strip() for t, _ in script_tokens]
    b = [normalize(w.text).strip() for w in words]
    times: list = [None] * len(script_tokens)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (words[blk.b + k].start, words[blk.b + k].end)
    # interpolar huecos (números leídos como varias palabras, etc.)
    known = [i for i, t in enumerate(times) if t]
    if not known:
        raise RuntimeError("No se pudo sincronizar la voz con el guion")
    for i in range(len(times)):
        if times[i]:
            continue
        prev = max((k for k in known if k < i), default=None)
        nxt = min((k for k in known if k > i), default=None)
        if prev is None:
            times[i] = (0.0, times[nxt][0])
        elif nxt is None:
            times[i] = (times[prev][1], times[prev][1] + 0.35)
        else:
            gap = nxt - prev
            st = times[prev][1] + (times[nxt][0] - times[prev][1]) * (i - prev) / gap
            times[i] = (st, st + (times[nxt][0] - times[prev][1]) / gap)
    out_words = [{"text": t, "seg": si, "start": round(times[i][0], 3), "end": round(times[i][1], 3)}
                 for i, (t, si) in enumerate(script_tokens)]
    v.audio_path = audio
    v.voice = {"provider": provider, "voice_id": voice_id, "gender": gender, "words": out_words}
    db.commit()


def step_assets(db: Session, v: Video, config: dict, learned: dict):
    _set(db, v, "assets", 40, "Buscando imágenes y vídeos con licencia")
    if not v.style:
        v.style = pick_style(v.id, config["visual_styles"], learned.get("style_weights"))
    words = v.voice["words"]
    segs = v.script["segments"]
    starts = [min(w["start"] for w in words if w["seg"] == i) for i in range(len(segs))]
    total = max(w["end"] for w in words) + 0.7
    seg_times = [(0.0 if i == 0 else starts[i], starts[i + 1] if i + 1 < len(segs) else total) for i in range(len(segs))]
    plan = _scene_plan(v, seg_times)
    for a in list(v.assets):
        db.delete(a)
    db.flush()
    used = recently_used(db)
    workdir = storage.video_dir(v.id)
    for scene_idx, seg_idx, a, b in plan:
        v.stage_detail = f"Recursos: escena {scene_idx + 1}/{len(plan)}"
        db.commit()
        asset = find_assets_for_scene(db, v, scene_idx, segs[seg_idx], v.style, config["allow_ai_images"], used, workdir,
                                      prefer_video=(scene_idx % 2 == 1))
        asset.video_id = v.id
        db.add(asset)
    v.voice = {**v.voice, "plan": plan}
    db.commit()
    db.refresh(v)
    v.contains_ai_media = any(a.is_ai for a in v.assets)
    db.commit()


def _pick_music(db: Session, v: Video, config: dict) -> MusicTrack | None:
    if not config["music_enabled"]:
        return None
    tracks = db.scalars(select(MusicTrack).where(MusicTrack.enabled.is_(True))).all()
    if not tracks:
        return None
    mood = (v.script or {}).get("music_mood", "neutral")
    pool = [t for t in tracks if t.mood == mood] or tracks
    return random.Random(v.id).choice(pool)


def step_render(db: Session, v: Video, config: dict):
    _set(db, v, "rendering", 60, "Montando vídeo (FFmpeg)")
    plan = v.voice["plan"]
    segs = v.script["segments"]
    assets = {a.scene_index: a for a in v.assets}
    scenes = []
    for scene_idx, seg_idx, a, b in plan:
        asset = assets[scene_idx]
        seg = segs[seg_idx]
        first_of_seg = scene_idx == min(p[0] for p in plan if p[1] == seg_idx)
        scenes.append(composer.Scene(start=a, end=b, kind=asset.kind, path=asset.local_path, is_ai=asset.is_ai,
                                     on_screen_text=seg["on_screen_text"] if first_of_seg else "",
                                     emphasis_words=seg.get("emphasis_words"),
                                     show_banner=asset.kind != "graphic" and first_of_seg))
    music = _pick_music(db, v, config)
    v.music_track_id = music.id if music else None
    script = dict(v.script)
    script["music_credit"] = (music.attribution or f"{music.title} — {music.artist}") if music and music.attribution else None
    v.script = script
    press = []
    for it in v.story.items:
        if not it.is_signal and it.source_name not in press:
            press.append(it.source_name)
    credits = "Fuentes: " + ", ".join(press[:3]) if press else ""
    workdir = storage.video_dir(v.id)
    out = str(workdir / "short.mp4")
    words = v.voice["words"]
    composer.compose(scenes, words, v.audio_path, v.style, workdir / "render", out,
                     music_path=music.file_path if music else None, music_db=config["music_volume_db"],
                     sfx=config["sfx_enabled"], credits=credits)
    v.file_path = out
    v.thumbnail_path = composer.thumbnail(out, str(workdir / "thumb.jpg"))
    v.duration = scenes[-1].end
    try:
        v.storage_url = storage.upload_file(out, f"videos/{v.id}/short.mp4")
    except Exception as e:  # noqa: BLE001
        log_event("almacenamiento", f"No se pudo copiar a S3: {e}", "warning", video_id=v.id)
    db.commit()


def finalize(db: Session, v: Video, config: dict):
    mode = config["mode"]
    if mode == "automatic":
        slot = scheduler.next_free_slot(db, config)
        if slot:
            v.scheduled_at = slot
            _set(db, v, "scheduled", 100, f"Programado para {slot.isoformat()}")
            log_event("pipeline", f"Vídeo #{v.id} listo y programado automáticamente", video_id=v.id)
            return
    _set(db, v, "pending_review", 100, "Esperando aprobación" if mode != "automatic" else "Sin huecos libres: revisa el calendario")
    log_event("pipeline", f"Vídeo #{v.id} listo, pendiente de revisión", video_id=v.id)


def produce(db: Session, video_id: int, from_step: str = "script"):
    v = db.get(Video, video_id)
    config = get_config(db)
    learned = get_app_settings(db).learned or {}
    order = ["script", "voice", "assets", "render", "qc"]
    try:
        v.attempts += 1
        v.error = None
        db.commit()
        start = order.index(from_step)
        for attempt in range(3):
            if start <= 0:
                step_script(db, v, learned, config)
            if start <= 1:
                step_voice(db, v, config)
            if start <= 2:
                step_assets(db, v, config, learned)
            if start <= 3:
                step_render(db, v, config)
            _set(db, v, "qc", 92, "Control de calidad")
            report = qc.check_video(v, config["duration_min"], config["duration_max"])
            v.qc_report = report
            db.commit()
            if report["passed"]:
                break
            fixes = report["fixes"]
            log_event("calidad", f"QC falló (intento {attempt + 1}): {[c['message'] for c in report['checks'] if not c['ok']][:4]}",
                      "warning", video_id=v.id)
            if attempt == 2 or not fixes:
                break
            # autocorrección: volver al paso más temprano necesario
            start = min(order.index({"rescript": "script", "revoice": "voice", "reassets": "assets", "rerender": "render"}[f]) for f in fixes)
            if start == 3 and v.style:
                v.style = {**v.style, "seed": v.style["seed"] + 1000}
        if v.qc_report and v.qc_report["passed"]:
            v.story.status = "done"
            finalize(db, v, config)
        else:
            v.story.status = "done"
            _set(db, v, "pending_review", 100, "QC no superado: requiere revisión manual")
            v.error = "Control de calidad no superado tras autocorrección"
            db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        v = db.get(Video, video_id)
        pending = type(e).__name__ in ("LLMNotConfigured", "TTSNotConfigured", "AINotConfigured", "NeedsConfiguration")
        v.status = "failed"
        v.error = f"{'Pendiente de configuración: ' if pending else ''}{e}"
        v.stage_detail = "Error"
        release_story(v.story, exclude_id=v.id)
        db.commit()
        log_event("pipeline", f"Error produciendo vídeo #{video_id}: {e}", "error", video_id=video_id,
                  details={"trace": traceback.format_exc()[-3000:]})
        raise


def delete_video_files(v: Video):
    d = storage.video_dir(v.id)
    for p in sorted(Path(d).rglob("*"), reverse=True):
        try:
            p.unlink() if p.is_file() else p.rmdir()
        except OSError:
            pass


__all__ = ["produce", "create_video_for_story", "Asset"]


def release_story(story, exclude_id: int | None = None) -> None:
    """Si una noticia ya no tiene ningún vídeo activo (todos fallaron, se rechazaron o se borraron),
    vuelve a quedar disponible para crear otro vídeo."""
    if story is None or story.status != "in_production":
        return
    active = [x for x in story.videos if x.id != exclude_id and x.status not in ("failed", "rejected")]
    if not active:
        story.status = "analyzed" if story.ai_analysis else "detected"
