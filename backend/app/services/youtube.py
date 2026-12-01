"""Integración real con YouTube Data API v3 + YouTube Analytics API (OAuth 2.0).

Importante: los proyectos de Google Cloud no verificados sólo pueden subir vídeos en modo PRIVADO
hasta superar la auditoría de la YouTube API (ver docs/API_KEYS.md)."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import QuotaUsage, Video, VideoStats, YouTubeAccount
from app.security import decrypt, encrypt

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",           # necesario para borrar vídeos rechazados
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
COST = {"list": 1, "thumbnail": 50}


class YouTubeNotConfigured(Exception):
    pass


class QuotaExceeded(Exception):
    pass


def oauth_configured() -> bool:
    s = get_settings()
    return bool(s.youtube_client_id and s.youtube_client_secret)


def _flow() -> Flow:
    s = get_settings()
    if not oauth_configured():
        raise YouTubeNotConfigured("YouTube pendiente de configuración: faltan YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET")
    cfg = {"web": {"client_id": s.youtube_client_id, "client_secret": s.youtube_client_secret,
                   "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
                   "redirect_uris": [s.youtube_redirect_uri]}}
    return Flow.from_client_config(cfg, scopes=SCOPES, redirect_uri=s.youtube_redirect_uri, autogenerate_code_verifier=False)


def auth_url(state: str) -> str:
    url, _ = _flow().authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true", state=state)
    return url


def handle_callback(db: Session, code: str) -> YouTubeAccount:
    flow = _flow()
    flow.fetch_token(code=code)
    creds = flow.credentials
    if not creds.refresh_token:
        raise RuntimeError("Google no devolvió refresh_token. Revoca el acceso en myaccount.google.com/permissions y reintenta.")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    ch = yt.channels().list(part="snippet,statistics", mine=True).execute()
    if not ch.get("items"):
        raise RuntimeError("La cuenta de Google no tiene canal de YouTube")
    item = ch["items"][0]
    for old in db.scalars(select(YouTubeAccount)).all():
        db.delete(old)
    acc = YouTubeAccount(channel_id=item["id"], channel_title=item["snippet"]["title"],
                         thumbnail_url=item["snippet"]["thumbnails"].get("default", {}).get("url", ""),
                         refresh_token_enc=encrypt(creds.refresh_token), scopes=list(creds.scopes or SCOPES))
    _apply_channel_stats(acc, item)
    db.add(acc)
    db.commit()
    return acc


def _apply_channel_stats(acc: YouTubeAccount, item: dict):
    st = item.get("statistics", {})
    acc.subscriber_count = int(st.get("subscriberCount", 0))
    acc.view_count = int(st.get("viewCount", 0))
    acc.video_count = int(st.get("videoCount", 0))


def account(db: Session) -> YouTubeAccount | None:
    return db.scalars(select(YouTubeAccount)).first()


def _creds(acc: YouTubeAccount) -> Credentials:
    s = get_settings()
    return Credentials(None, refresh_token=decrypt(acc.refresh_token_enc), token_uri="https://oauth2.googleapis.com/token",
                       client_id=s.youtube_client_id, client_secret=s.youtube_client_secret, scopes=acc.scopes or SCOPES)


def client(db: Session, api: str = "youtube"):
    acc = account(db)
    if not acc:
        raise YouTubeNotConfigured("Canal de YouTube no conectado")
    if api == "analytics":
        return build("youtubeAnalytics", "v2", credentials=_creds(acc), cache_discovery=False)
    return build("youtube", "v3", credentials=_creds(acc), cache_discovery=False)


# ---------- cuota ----------
def _quota_day() -> str:
    return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def quota_used(db: Session) -> int:
    row = db.scalars(select(QuotaUsage).where(QuotaUsage.day == _quota_day())).first()
    return row.units if row else 0


def spend(db: Session, units: int, check: bool = True):
    s = get_settings()
    day = _quota_day()
    row = db.scalars(select(QuotaUsage).where(QuotaUsage.day == day)).first()
    if not row:
        row = QuotaUsage(day=day, units=0)
        db.add(row)
    if check and row.units + units > s.youtube_daily_quota:
        raise QuotaExceeded(f"Cuota diaria de YouTube agotada ({row.units}/{s.youtube_daily_quota}). Se reintentará tras el reinicio (medianoche hora del Pacífico).")
    row.units += units
    db.commit()


def uploads_left_today(db: Session) -> int:
    s = get_settings()
    return max(0, (s.youtube_daily_quota - quota_used(db)) // s.youtube_quota_cost_insert)


# ---------- subida ----------
def build_description(video: Video) -> str:
    story = video.story
    lines = [video.description.strip(), ""]
    press = [i for i in story.items if not i.is_signal][:5]
    if press:
        lines.append("📰 Fuentes:")
        lines += [f"• {i.source_name}: {i.url}" for i in press]
    credits = [a for a in video.assets if a.attribution_required or a.provider in ("pexels", "pixabay", "unsplash", "wikimedia")]
    if credits:
        lines.append("")
        lines.append("📷 Imágenes y vídeos:")
        seen = set()
        for a in credits:
            k = (a.provider, a.author)
            if k in seen:
                continue
            seen.add(k)
            lines.append(f"• {a.author or 'Autor'} / {a.provider.capitalize()} ({a.license}) {a.source_url if a.attribution_required else ''}".rstrip())
    if video.contains_ai_media:
        lines += ["", "⚠️ Algunas escenas son recreaciones generadas con IA y se indican en pantalla; no son imágenes reales del suceso."]
    mt = video.script and video.script.get("music_credit")
    if mt:
        lines += ["", f"🎵 Música: {mt}"]
    lines += ["", " ".join(video.hashtags)]
    text = "\n".join(lines).replace("<", "‹").replace(">", "›")
    return text[:4900]


def upload(db: Session, video: Video, publish_at: datetime | None, privacy_after: str, made_for_kids: bool, category_id: str) -> str:
    s = get_settings()
    spend(db, s.youtube_quota_cost_insert)
    yt = client(db)
    now = datetime.now(timezone.utc)
    status = {"selfDeclaredMadeForKids": made_for_kids, "containsSyntheticMedia": bool(video.contains_ai_media)}
    if publish_at and publish_at > now + timedelta(minutes=15):
        status.update(privacyStatus="private", publishAt=publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    else:
        status["privacyStatus"] = privacy_after
    title = video.title[:100].replace("<", "").replace(">", "")
    body = {"snippet": {"title": title, "description": build_description(video), "tags": (video.tags or [])[:25],
                        "categoryId": category_id, "defaultLanguage": "es", "defaultAudioLanguage": "es"},
            "status": status}
    media = MediaFileUpload(video.file_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=True)
    response, retries = None, 0
    while response is None:
        try:
            _, response = req.next_chunk()
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                import time
                time.sleep(2 ** retries)
                continue
            raise
    return response["id"]


def video_status(db: Session, yt_ids: list[str]) -> dict:
    if not yt_ids:
        return {}
    spend(db, COST["list"])
    res = client(db).videos().list(part="status", id=",".join(yt_ids[:50])).execute()
    return {i["id"]: i["status"] for i in res.get("items", [])}


def refresh_stats(db: Session) -> int:
    """Estadísticas públicas (Data API) + métricas de retención (Analytics API)."""
    acc = account(db)
    if not acc:
        raise YouTubeNotConfigured("Canal de YouTube no conectado")
    vids = db.scalars(select(Video).where(Video.youtube_video_id.isnot(None), Video.status.in_(["uploaded", "published"]))).all()
    by_yt = {v.youtube_video_id: v for v in vids}
    yt = client(db)
    spend(db, 1)
    ch = yt.channels().list(part="statistics", mine=True).execute()
    if ch.get("items"):
        _apply_channel_stats(acc, ch["items"][0])
    stats: dict[str, dict] = {}
    ids = list(by_yt)
    for i in range(0, len(ids), 50):
        spend(db, 1)
        res = yt.videos().list(part="statistics", id=",".join(ids[i:i + 50])).execute()
        for it in res.get("items", []):
            st = it.get("statistics", {})
            stats[it["id"]] = {"views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                               "comments": int(st.get("commentCount", 0))}
    # Analytics API (no consume cuota de Data API). engagedViews puede no estar disponible en todas las cuentas.
    try:
        ya = client(db, "analytics")
        start = min((v.published_at or v.uploaded_at or v.created_at) for v in vids).date().isoformat() if vids else date.today().isoformat()
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            for metrics in ("views,averageViewDuration,averageViewPercentage,subscribersGained,engagedViews",
                            "views,averageViewDuration,averageViewPercentage,subscribersGained"):
                try:
                    rep = ya.reports().query(ids="channel==MINE", startDate=start, endDate=date.today().isoformat(),
                                             metrics=metrics, dimensions="video", filters="video==" + ",".join(chunk),
                                             maxResults=200).execute()
                    break
                except HttpError:
                    rep = None
            if not rep:
                continue
            cols = [c["name"] for c in rep.get("columnHeaders", [])]
            for row in rep.get("rows", []):
                d = dict(zip(cols, row))
                s = stats.setdefault(d["video"], {})
                s.update(avg_view_duration=d.get("averageViewDuration"), avg_view_percentage=d.get("averageViewPercentage"),
                         subscribers_gained=d.get("subscribersGained"), engaged_views=d.get("engagedViews"))
    except HttpError:
        pass
    for yid, s in stats.items():
        db.add(VideoStats(video_id=by_yt[yid].id, **s))
    db.commit()
    return len(stats)


class NeedsReconnect(Exception):
    pass


def delete_video(db: Session, yt_id: str) -> None:
    """Borra un vídeo del canal (cuesta 50 unidades de cuota). Si ya no existe en YouTube, no es error."""
    spend(db, 50, check=False)
    try:
        client(db).videos().delete(id=yt_id).execute()
    except HttpError as e:
        if e.resp.status == 404:
            return
        if e.resp.status in (401, 403) and ("insufficient" in str(e).lower() or "scope" in str(e).lower() or "permission" in str(e).lower()):
            raise NeedsReconnect("Para borrar vídeos de YouTube, vuelve a conectar el canal (Integraciones → Desconectar → Conectar mi canal) y acepta el nuevo permiso.")
        raise
