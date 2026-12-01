"""Configuración de infraestructura leída de variables de entorno.

Las preferencias editables desde el panel (vídeos diarios, horarios, voz...)
NO viven aquí: se guardan en la base de datos (ver app/settings_store.py).
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Núcleo ---
    app_env: str = "development"
    secret_key: str = "change-me"
    admin_password: str = "admin"
    database_url: str = "postgresql+psycopg://shorts:shorts@localhost:5432/shorts"
    redis_url: str = "redis://localhost:6379/0"
    public_base_url: str = "http://localhost:3000"   # URL del panel (para OAuth)
    api_base_url: str = "http://localhost:8000"      # URL pública del backend
    media_dir: Path = Path("./data/media")
    timezone: str = "Europe/Madrid"

    # --- IA de texto (Anthropic Claude) ---
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-5-5"
    llm_model_fast: str = "claude-opus-5-5"   # cribado masivo; puede usar claude-haiku-5-5 para abaratar

    # --- Voz ---
    elevenlabs_api_key: str = ""
    openai_api_key: str = ""          # TTS de OpenAI y generación de imágenes
    piper_binary: str = "piper"
    piper_model_male: str = ""        # ruta a .onnx (p. ej. es_ES-davefx-medium.onnx)
    piper_model_female: str = ""      # ruta a .onnx (p. ej. es_ES-mls_10246-low.onnx)

    # --- Bancos audiovisuales ---
    pexels_api_key: str = ""
    pixabay_api_key: str = ""
    unsplash_access_key: str = ""
    openai_image_model: str = "gpt-image-1"

    # --- Fuentes de noticias opcionales ---
    newsapi_key: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "shorts-factory/1.0"
    youtube_api_key: str = ""         # clave simple para tendencias (videos.list chart=mostPopular)

    # --- YouTube OAuth ---
    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    youtube_daily_quota: int = 10000
    youtube_quota_cost_insert: int = 1600   # ajústalo si Google cambia el coste de videos.insert
    youtube_upload_lead_minutes: int = 180  # cuánto antes de la hora se sube (como privado + publishAt)

    # --- Almacenamiento cloud (S3 compatible: AWS S3, Cloudflare R2, Backblaze B2, MinIO) ---
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "auto"

    @property
    def youtube_redirect_uri(self) -> str:
        return f"{self.api_base_url.rstrip('/')}/api/youtube/oauth/callback"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.media_dir.mkdir(parents=True, exist_ok=True)
    return s
