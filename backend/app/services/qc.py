"""Control de calidad automático antes de publicar."""
import re

from app.models import Video
from app.services import ffmpeg_utils as ff

ALLOWED_LICENSES = re.compile(r"^(pexels license|pixabay content license|unsplash license|cc0.*|public domain|pd.*|cc by(-sa)?.*|"
                              r"original \(generado\)|ia generativa \(openai\)|licencia del usuario.*)$", re.I)


def check_video(video: Video, min_s: int, max_s: int) -> dict:
    checks, fixable = [], []

    def add(key, ok, msg, severity="error", fix=None):
        checks.append({"key": key, "ok": bool(ok), "message": msg, "severity": severity})
        if not ok and fix:
            fixable.append(fix)

    path = video.file_path
    info = ff.probe(path)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    add("resolution", vs and vs["width"] == 1080 and vs["height"] == 1920, f"Resolución {vs and vs['width']}x{vs and vs['height']} (requerida 1080x1920)", fix="rerender")
    add("codec", vs and vs["codec_name"] == "h264" and au and au["codec_name"] == "aac", "Códecs H.264 + AAC", fix="rerender")
    add("duration", min_s - 5 <= dur <= max(max_s + 10, 60) and dur <= 180, f"Duración {dur:.1f}s (objetivo {min_s}-{max_s}s, máx. Shorts 180s)",
        severity="error" if dur > 180 else "warning")
    add("bitrate", int(info["format"].get("bit_rate", 0)) > 2_000_000, f"Bitrate {int(info['format'].get('bit_rate', 0)) // 1000} kb/s", "warning")

    log = ff.analyze(path, "blackdetect=d=0.4:pix_th=0.08")
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)
    add("black_frames", not blacks, "Sin pantallas negras" if not blacks else f"Pantallas negras en {blacks[:3]}", fix="rerender")

    log = ff.analyze(path, "freezedetect=n=0.0005:d=2.5")
    freezes = re.findall(r"freeze_start: ([\d.]+)", log)
    add("frozen", not freezes, "Sin imagen congelada" if not freezes else f"Imagen congelada en {freezes[:3]}s", "warning")

    sil = [(a, b) for a, b in ff.silences(path, -45, 1.4) if b is None or b - a >= 1.4]
    sil = [(a, b) for a, b in sil if a < dur - 1.6]
    add("audio_gaps", not sil, "Narración continua" if not sil else f"Silencios largos en {sil[:3]}", fix="revoice")

    log = ff.analyze(path, "ebur128=peak=true", audio=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    lufs = float(m[-1]) if m else -70
    add("loudness", -18 <= lufs <= -10, f"Volumen integrado {lufs:.1f} LUFS (objetivo -14)", fix="rerender")

    # subtítulos sincronizados: cubren la narración y no se salen del vídeo
    words = (video.voice or {}).get("words", [])
    if words:
        last_end = max(w["end"] for w in words)
        monotonic = all(words[i]["start"] <= words[i + 1]["start"] + 0.01 for i in range(len(words) - 1))
        add("subtitles", monotonic and last_end <= dur + 0.2, f"Subtítulos sincronizados ({len(words)} palabras, última a {last_end:.1f}s)", fix="revoice")
        script_words = sum(len(s["narration"].split()) for s in (video.script or {}).get("segments", []))
        add("narration_complete", abs(script_words - len(words)) <= max(3, script_words * 0.05),
            f"Narración completa ({len(words)}/{script_words} palabras)", fix="revoice")
    else:
        add("subtitles", False, "No hay marcas de tiempo de la voz", fix="revoice")

    bad = [a for a in video.assets if not ALLOWED_LICENSES.match(a.license or "")]
    add("licenses", not bad, "Todos los recursos tienen licencia válida" if not bad else f"Licencias no permitidas: {[a.license for a in bad]}", fix="reassets")
    ai_unlabeled = [a for a in video.assets if a.is_ai and not video.contains_ai_media]
    add("ai_label", not ai_unlabeled, "Recreaciones IA etiquetadas")

    review = video.script_review or {}
    if review:
        add("facts", review.get("factual_ok"), "Hechos respaldados por las fuentes" if review.get("factual_ok") else "Revisión: " + "; ".join(review.get("issues", [])[:3]), fix="rescript")
        add("language", review.get("language_ok"), "Guion sin errores de lengua", fix="rescript")
        add("metadata", review.get("title_coherent"), "Título y descripción coherentes", fix="rescript")
    add("verified", video.story.verified, f"Noticia contrastada ({video.story.source_count} medios)",
        severity="error")
    add("title_len", 0 < len(video.title) <= 100, f"Título de {len(video.title)} caracteres")
    add("description_len", len(video.description) <= 5000, "Descripción dentro del límite")
    errors = [c for c in checks if not c["ok"] and c["severity"] == "error"]
    return {"passed": not errors, "checks": checks, "fixes": sorted(set(fixable)), "duration": dur, "lufs": lufs}
