"""Conectores de fuentes. Cada uno devuelve una lista de FetchedItem.

Sólo se usan endpoints públicos u oficiales. Las fuentes que requieren clave
(NewsAPI, YouTube) se saltan con un aviso 'pendiente de configuración'."""
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import feedparser
import httpx

from app.config import get_settings
from app.services.text_utils import clean_title, domain_of, strip_html

UA = "Mozilla/5.0 (compatible; ShortsFactoryBot/1.0; +https://github.com/)"


class NotConfigured(Exception):
    pass


@dataclass
class FetchedItem:
    title: str
    url: str
    source_name: str
    summary: str = ""
    published_at: datetime | None = None
    engagement: float = 0.0
    domain: str = ""
    extra: dict = field(default_factory=dict)


def _client() -> httpx.Client:
    return httpx.Client(timeout=20, headers={"User-Agent": UA}, follow_redirects=True)


def _dt_from_struct(st) -> datetime | None:
    if not st:
        return None
    return datetime.fromtimestamp(time.mktime(st), tz=timezone.utc)


def fetch_rss(url: str, name: str) -> list[FetchedItem]:
    with _client() as c:
        r = c.get(url)
        r.raise_for_status()
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries[:60]:
        link = e.get("link")
        if not link or not e.get("title"):
            continue
        src_name = name
        dom = domain_of(link)
        # Google News: el medio real viene en <source>
        if e.get("source") and getattr(e.source, "title", None):
            src_name = e.source.title
            dom = domain_of(e.source.get("href", "")) or dom
        out.append(FetchedItem(
            title=clean_title(e.title), url=link, source_name=src_name,
            summary=strip_html(e.get("summary", ""))[:1200],
            published_at=_dt_from_struct(e.get("published_parsed") or e.get("updated_parsed")),
            domain=dom,
        ))
    return out


def fetch_google_news(spec: str, country: str, language: str) -> list[FetchedItem]:
    hl = f"{language}-{country}" if language == "es" else language
    ceid = f"{country}:{language}"
    base = "https://news.google.com/rss"
    if spec.startswith("topic:"):
        url = f"{base}/headlines/section/topic/{spec[6:]}?hl={hl}&gl={country}&ceid={ceid}"
    elif spec.startswith("q:"):
        url = f"{base}/search?q={quote_plus(spec[2:])}+when:1d&hl={hl}&gl={country}&ceid={ceid}"
    else:
        url = f"{base}?hl={hl}&gl={country}&ceid={ceid}"
    return fetch_rss(url, "Google News")


def fetch_google_trends(geo: str) -> list[FetchedItem]:
    """Búsquedas en tendencia (RSS oficial de Google Trends). Señal de interés, no fuente."""
    with _client() as c:
        r = c.get(f"https://trends.google.com/trending/rss?geo={geo or 'ES'}")
        r.raise_for_status()
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries[:40]:
        traffic = str(e.get("ht_approx_traffic", "0")).replace("+", "").replace(",", "").replace(".", "")
        try:
            eng = float(traffic)
        except ValueError:
            eng = 0
        news_titles = [strip_html(v) for k, v in e.items() if k.startswith("ht_news_item_title")]
        out.append(FetchedItem(title=e.title, url=f"https://trends.google.com/trends/explore?geo={geo}&q={quote_plus(e.title)}",
                               source_name="Google Trends", summary=" | ".join(news_titles)[:600], engagement=eng,
                               published_at=_dt_from_struct(e.get("published_parsed")), domain="trends.google.com"))
    return out


def _reddit_token(c: httpx.Client) -> str | None:
    s = get_settings()
    if not (s.reddit_client_id and s.reddit_client_secret):
        return None
    r = c.post("https://www.reddit.com/api/v1/access_token", data={"grant_type": "client_credentials"},
               auth=(s.reddit_client_id, s.reddit_client_secret), headers={"User-Agent": s.reddit_user_agent})
    r.raise_for_status()
    return r.json()["access_token"]


def fetch_reddit(subreddit: str) -> list[FetchedItem]:
    """API oficial de Reddit (OAuth 'application only'). Sin credenciales se marca pendiente."""
    s = get_settings()
    with _client() as c:
        token = _reddit_token(c)
        if not token:
            raise NotConfigured("Reddit: faltan REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET")
        r = c.get(f"https://oauth.reddit.com/r/{subreddit}/rising?limit=50",
                  headers={"Authorization": f"bearer {token}", "User-Agent": s.reddit_user_agent})
        r.raise_for_status()
        data = r.json()
    out = []
    for ch in data.get("data", {}).get("children", []):
        p = ch["data"]
        if p.get("stickied") or p.get("over_18"):
            continue
        age_h = max(0.25, (time.time() - p["created_utc"]) / 3600)
        out.append(FetchedItem(
            title=p["title"], url=p.get("url_overridden_by_dest") or f"https://reddit.com{p['permalink']}",
            source_name=f"r/{subreddit}", engagement=(p.get("score", 0) + 2 * p.get("num_comments", 0)) / age_h,
            published_at=datetime.fromtimestamp(p["created_utc"], tz=timezone.utc), domain="reddit.com",
            extra={"permalink": f"https://reddit.com{p['permalink']}"}))
    return out


def fetch_youtube_trending(region: str) -> list[FetchedItem]:
    """videos.list chart=mostPopular (1 unidad de cuota). Señal de tendencia."""
    key = get_settings().youtube_api_key
    if not key:
        raise NotConfigured("YouTube Tendencias: falta YOUTUBE_API_KEY")
    with _client() as c:
        r = c.get("https://www.googleapis.com/youtube/v3/videos", params={
            "part": "snippet,statistics", "chart": "mostPopular", "regionCode": region or "ES",
            "videoCategoryId": "25", "maxResults": 50, "key": key})
        if r.status_code == 400:  # la categoría 25 no existe en algunas regiones: sin filtro
            r = c.get("https://www.googleapis.com/youtube/v3/videos", params={
                "part": "snippet,statistics", "chart": "mostPopular", "regionCode": region or "ES", "maxResults": 50, "key": key})
        r.raise_for_status()
    out = []
    for v in r.json().get("items", []):
        sn = v["snippet"]
        pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        age_h = max(0.5, (datetime.now(timezone.utc) - pub).total_seconds() / 3600)
        out.append(FetchedItem(title=sn["title"], url=f"https://www.youtube.com/watch?v={v['id']}", source_name="YouTube",
                               summary=sn.get("description", "")[:400], published_at=pub, domain="youtube.com",
                               engagement=int(v.get("statistics", {}).get("viewCount", 0)) / age_h / 100))
    return out


def fetch_hackernews() -> list[FetchedItem]:
    with _client() as c:
        ids = c.get("https://hacker-news.firebaseio.com/v0/topstories.json").json()[:30]
        out = []
        for i in ids:
            it = c.get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json").json() or {}
            if not it.get("title"):
                continue
            age_h = max(0.25, (time.time() - it.get("time", time.time())) / 3600)
            out.append(FetchedItem(title=it["title"], url=it.get("url") or f"https://news.ycombinator.com/item?id={i}",
                                   source_name="Hacker News", engagement=it.get("score", 0) / age_h,
                                   published_at=datetime.fromtimestamp(it.get("time", time.time()), tz=timezone.utc),
                                   domain="news.ycombinator.com"))
    return out


def fetch_newsapi(country: str, query: str = "") -> list[FetchedItem]:
    key = get_settings().newsapi_key
    if not key:
        raise NotConfigured("NewsAPI: falta NEWSAPI_KEY")
    with _client() as c:
        if query:
            r = c.get("https://newsapi.org/v2/everything", params={"q": query, "language": "es", "sortBy": "publishedAt", "pageSize": 50, "apiKey": key})
        else:
            r = c.get("https://newsapi.org/v2/top-headlines", params={"country": country.lower(), "pageSize": 50, "apiKey": key})
        r.raise_for_status()
    out = []
    for a in r.json().get("articles", []):
        if not a.get("url") or not a.get("title"):
            continue
        out.append(FetchedItem(title=clean_title(a["title"]), url=a["url"], source_name=(a.get("source") or {}).get("name") or "NewsAPI",
                               summary=a.get("description") or "", domain=domain_of(a["url"]),
                               published_at=datetime.fromisoformat(a["publishedAt"].replace("Z", "+00:00")) if a.get("publishedAt") else None))
    return out


def fetch_gdelt(query: str) -> list[FetchedItem]:
    """GDELT DOC 2.0 API (gratuita): artículos de miles de medios en las últimas horas."""
    with _client() as c:
        r = c.get("https://api.gdeltproject.org/api/v2/doc/doc", params={
            "query": f"{query} sourcelang:spanish" if "sourcelang" not in query else query,
            "mode": "artlist", "format": "json", "maxrecords": 75, "timespan": "6h", "sort": "datedesc"})
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError:
            return []
    out = []
    for a in data.get("articles", []):
        try:
            pub = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            pub = None
        out.append(FetchedItem(title=clean_title(a.get("title", "")), url=a["url"], source_name=a.get("domain", "GDELT"),
                               domain=domain_of(a["url"]), published_at=pub))
    return out


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
