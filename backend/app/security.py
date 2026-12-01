"""Autenticación del panel (contraseña de administrador -> JWT en cookie httpOnly)
y cifrado de secretos guardados en BD (refresh token de YouTube)."""
import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet
from fastapi import Cookie, HTTPException, Request

from app.config import get_settings

COOKIE = "sf_session"


def _fernet() -> Fernet:
    key = hashlib.sha256(get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


def check_password(pw: str) -> bool:
    return hmac.compare_digest(pw.encode(), get_settings().admin_password.encode())


def make_token() -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=14)
    return jwt.encode({"sub": "admin", "exp": exp}, get_settings().secret_key, algorithm="HS256")


def require_auth(request: Request, sf_session: str | None = Cookie(default=None)):
    token = sf_session
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    if not token:
        raise HTTPException(401, "No autenticado")
    try:
        jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesión caducada")
    return True


def sign_state(value: str) -> str:
    sig = hmac.new(get_settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()[:24]
    return f"{value}.{sig}"


def verify_state(state: str) -> bool:
    value, _, sig = state.rpartition(".")
    return bool(value) and hmac.compare_digest(sign_state(value), state)
