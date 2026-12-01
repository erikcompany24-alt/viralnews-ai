"""Claves de API configurables desde el panel.

Se guardan cifradas en la base de datos y se superponen a las variables de entorno,
así el usuario no tiene que tocar archivos ni reiniciar el servidor."""
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import StoredSecret
from app.security import decrypt, encrypt

# clave -> (etiqueta, ¿es secreta?, enlace para conseguirla)
EDITABLE: dict[str, tuple[str, bool, str]] = {
    "gemini_api_key": ("Clave de Google Gemini (gratis)", True, "https://aistudio.google.com/app/apikey"),
    "groq_api_key": ("Clave de Groq (gratis, reserva)", True, "https://console.groq.com/keys"),
    "anthropic_api_key": ("Clave de Claude (de pago, opcional)", True, "https://console.anthropic.com/settings/keys"),
    "llm_provider": ("Proveedor de IA (auto, gemini, groq, anthropic)", False, ""),
    "gemini_model": ("Modelo de Gemini", False, "https://ai.google.dev/gemini-api/docs/models"),
    "groq_model": ("Modelo de Groq", False, "https://console.groq.com/docs/models"),
    "llm_model": ("Modelo de Claude (guiones)", False, ""),
    "llm_model_fast": ("Modelo de Claude (cribado)", False, ""),
    "youtube_client_id": ("ID de cliente OAuth de Google", False, "https://console.cloud.google.com/apis/credentials"),
    "youtube_client_secret": ("Secreto de cliente OAuth de Google", True, "https://console.cloud.google.com/apis/credentials"),
    "youtube_api_key": ("Clave de API de YouTube (tendencias)", True, "https://console.cloud.google.com/apis/credentials"),
    "elevenlabs_api_key": ("Clave de ElevenLabs", True, "https://elevenlabs.io/app/settings/api-keys"),
    "openai_api_key": ("Clave de OpenAI", True, "https://platform.openai.com/api-keys"),
    "pexels_api_key": ("Clave de Pexels", True, "https://www.pexels.com/api/"),
    "pixabay_api_key": ("Clave de Pixabay", True, "https://pixabay.com/api/docs/"),
    "unsplash_access_key": ("Access Key de Unsplash", True, "https://unsplash.com/oauth/applications"),
    "reddit_client_id": ("Client ID de Reddit", False, "https://www.reddit.com/prefs/apps"),
    "reddit_client_secret": ("Secret de Reddit", True, "https://www.reddit.com/prefs/apps"),
    "newsapi_key": ("Clave de NewsAPI", True, "https://newsapi.org/register"),
    "s3_bucket": ("Bucket S3/R2", False, ""),
    "s3_endpoint_url": ("Endpoint S3/R2", False, ""),
    "s3_access_key_id": ("Access key S3/R2", False, ""),
    "s3_secret_access_key": ("Secret key S3/R2", True, ""),
}

_env_baseline: dict[str, str] = {}
_last_load = 0.0


def apply(force: bool = False, db: Session | None = None):
    """Carga las claves guardadas en BD sobre la configuración en memoria (como mucho cada 15 s)."""
    global _last_load
    if not force and time.time() - _last_load < 15:
        return
    s = get_settings()
    if not _env_baseline:
        _env_baseline.update({k: getattr(s, k) for k in EDITABLE})
    own = db is None
    db = db or SessionLocal()
    try:
        stored = {r.key: r.value_enc for r in db.scalars(select(StoredSecret)).all()}
    except Exception:  # tabla aún no creada
        stored = {}
    finally:
        if own:
            db.close()
    for k in EDITABLE:
        if k in stored:
            try:
                setattr(s, k, decrypt(stored[k]))
            except Exception:  # noqa: BLE001
                setattr(s, k, _env_baseline[k])
        else:
            setattr(s, k, _env_baseline[k])
    _last_load = time.time()


def update(db: Session, values: dict[str, str | None]):
    for k, v in values.items():
        if k not in EDITABLE:
            continue
        row = db.get(StoredSecret, k)
        if v is None or v == "":
            if row:
                db.delete(row)
            continue
        if row:
            row.value_enc = encrypt(v.strip())
        else:
            db.add(StoredSecret(key=k, value_enc=encrypt(v.strip())))
    db.commit()
    apply(force=True, db=db)


def describe(db: Session) -> list[dict]:
    apply(db=db)
    s = get_settings()
    stored = {r.key for r in db.scalars(select(StoredSecret)).all()}
    out = []
    for k, (label, secret, link) in EDITABLE.items():
        val = getattr(s, k) or ""
        shown = (val[:4] + "…" + val[-4:] if len(val) > 12 else "••••") if secret and val else val
        out.append({"key": k, "label": label, "secret": secret, "link": link, "set": bool(val), "value": shown,
                    "source": "panel" if k in stored else ("entorno" if val else None)})
    return out
