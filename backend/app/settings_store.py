"""Configuración editable desde el panel (persistida en BD) con valores por defecto."""
import copy

from sqlalchemy.orm import Session

from app.models import AppSettings, Source

CATEGORIES = {
    "ultima_hora": "Última hora",
    "polemica": "Polémicas y controversias",
    "sucesos": "Sucesos impactantes",
    "tecnologia": "Tecnología e IA",
    "economia": "Economía y actualidad",
    "celebridades": "Celebridades y entretenimiento",
    "deportes": "Deportes",
    "curiosidades": "Curiosidades sorprendentes",
    "insolito": "Historias insólitas",
    "internacional": "Internacional",
    "actualidad": "Actualidad general",
    "ciencia": "Ciencia y salud",
}

VISUAL_STYLES = {
    "impacto": "Impacto (rojo/amarillo, cortes rápidos)",
    "neon": "Neón tecnológico (cian/magenta)",
    "editorial": "Editorial elegante (blanco/dorado)",
    "urgente": "Última hora (rojo intenso, banner)",
    "pop": "Pop colorido (violeta/verde lima)",
}

DEFAULTS: dict = {
    "mode": "supervised",                  # automatic | supervised | manual
    "videos_per_day": 3,
    "publish_times": ["10:00", "14:00", "18:00", "21:00"],
    "duration_min": 30,
    "duration_max": 60,
    "language": "es-ES",
    "categories": ["ultima_hora", "tecnologia", "economia", "curiosidades", "internacional", "deportes", "celebridades"],
    "priority_categories": ["tecnologia", "curiosidades"],
    "countries": ["ES"],
    "narration_style": "dinamico",       # dinamico | serio | cercano | humor
    "tts_provider": "edge",              # elevenlabs | openai | edge | piper
    "voice_gender": "male",              # male | female | alternate
    "voices": {
        "elevenlabs": {"male": "", "female": ""},
        "openai": {"male": "onyx", "female": "nova"},
        "edge": {"male": "es-ES-AlvaroNeural", "female": "es-ES-ElviraNeural"},
        "piper": {"male": "", "female": ""},
    },
    "visual_styles": list(VISUAL_STYLES.keys()),
    "music_enabled": True,
    "music_volume_db": -20,
    "sfx_enabled": True,
    "allow_ai_images": True,
    "visual_ai_check": True,             # la IA (Gemini, gratis) comprueba que cada imagen encaja con lo que se narra
    "min_sources": 2,                    # verificación: medios distintos que cuentan la noticia
    "max_story_age_hours": 24,
    "min_score_auto": 55,                # puntuación mínima para producción automática
    "crawl_interval_minutes": 15,
    "production_buffer": 2,              # vídeos listos de reserva por encima de los huecos
    "review_queue_max": 10,              # supervisado: vídeos pendientes de revisar que se mantienen preparados
    "review_expiry_hours": 24,           # supervisado: se eliminan si la noticia tiene más de estas horas sin revisarse
    "max_created_per_day": 20,           # tope de vídeos creados en 24 h (protege las cuotas gratis de IA)
    "privacy_after_publish": "public",   # public | unlisted
    "made_for_kids": False,
    "youtube_category_id": "25",         # News & Politics
    "stats_interval_minutes": 60,
}


def get_app_settings(db: Session) -> AppSettings:
    row = db.get(AppSettings, 1)
    if row is None:
        row = AppSettings(id=1, data=copy.deepcopy(DEFAULTS), automation_enabled=False, learned={})
        db.add(row)
        db.commit()
    return row


def get_config(db: Session) -> dict:
    data = copy.deepcopy(DEFAULTS)
    data.update(get_app_settings(db).data or {})
    return data


def update_config(db: Session, patch: dict) -> dict:
    row = get_app_settings(db)
    merged = get_config(db)
    for k, v in patch.items():
        if k in DEFAULTS:
            merged[k] = v
    if (row.data or {}).get("_configured"):
        merged["_configured"] = True
    row.data = merged
    db.commit()
    return merged


DEFAULT_SOURCES = [
    # Google News (RSS público): portada y temas para España
    dict(kind="google_news", name="Google News · Portada ES", url="", category="ultima_hora", reliability=0.8),
    dict(kind="google_news", name="Google News · Tecnología", url="topic:TECHNOLOGY", category="tecnologia", reliability=0.8),
    dict(kind="google_news", name="Google News · Economía", url="topic:BUSINESS", category="economia", reliability=0.8),
    dict(kind="google_news", name="Google News · Internacional", url="topic:WORLD", category="internacional", reliability=0.8),
    dict(kind="google_news", name="Google News · Deportes", url="topic:SPORTS", category="deportes", reliability=0.8),
    dict(kind="google_news", name="Google News · Entretenimiento", url="topic:ENTERTAINMENT", category="celebridades", reliability=0.8),
    dict(kind="google_news", name="Google News · Ciencia", url="topic:SCIENCE", category="ciencia", reliability=0.8),
    # RSS de medios
    dict(kind="rss", name="RTVE Noticias", url="https://api2.rtve.es/rss/temas_noticias.xml", category="actualidad", reliability=0.9),
    dict(kind="rss", name="El País · Portada", url="https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/portada", category="actualidad", reliability=0.9),
    dict(kind="rss", name="El Mundo · Portada", url="https://e00-elmundo.uecdn.es/elmundo/rss/portada.xml", category="actualidad", reliability=0.85),
    dict(kind="rss", name="20minutos", url="https://www.20minutos.es/rss/", category="actualidad", reliability=0.75),
    dict(kind="rss", name="Europa Press · Nacional", url="https://www.europapress.es/rss/rss.aspx?ch=00066", category="ultima_hora", reliability=0.9),
    dict(kind="rss", name="Xataka", url="https://www.xataka.com/index.xml", category="tecnologia", reliability=0.75),
    dict(kind="rss", name="Marca", url="https://e00-marca.uecdn.es/rss/portada.xml", category="deportes", reliability=0.75),
    dict(kind="rss", name="BBC Mundo", url="https://feeds.bbci.co.uk/mundo/rss.xml", category="internacional", reliability=0.9),
    dict(kind="rss", name="Muy Interesante", url="https://www.muyinteresante.com/feed", category="curiosidades", reliability=0.7),
    # Señales de tendencia (no cuentan como fuente periodística)
    dict(kind="google_trends", name="Google Trends · España", url="ES", category="actualidad", reliability=0.5, is_signal_only=True),
    dict(kind="reddit", name="Reddit r/spain", url="spain", category="actualidad", reliability=0.4, is_signal_only=True),
    dict(kind="reddit", name="Reddit r/worldnews", url="worldnews", category="internacional", reliability=0.4, is_signal_only=True),
    dict(kind="reddit", name="Reddit r/technology", url="technology", category="tecnologia", reliability=0.4, is_signal_only=True),
    dict(kind="reddit", name="Reddit r/nottheonion", url="nottheonion", category="insolito", reliability=0.4, is_signal_only=True),
    dict(kind="youtube_trending", name="YouTube Tendencias ES", url="ES", category="actualidad", reliability=0.4, is_signal_only=True),
    dict(kind="hackernews", name="Hacker News", url="", category="tecnologia", reliability=0.5, is_signal_only=True),
    dict(kind="gdelt", name="GDELT · España (multimedio)", url="sourcecountry:spain", category="actualidad", reliability=0.7),
    dict(kind="newsapi", name="NewsAPI · Titulares ES", url="", category="actualidad", reliability=0.8, enabled=False),
]


def seed_sources(db: Session):
    if db.query(Source).count() == 0:
        for s in DEFAULT_SOURCES:
            db.add(Source(**s))
        db.commit()
