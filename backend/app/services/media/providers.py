"""Búsqueda de material audiovisual con licencia adecuada.

Sólo se usan bancos cuya licencia permite uso comercial en vídeo:
  Pexels (Pexels License), Pixabay (Pixabay Content License), Unsplash (Unsplash License),
  Wikimedia Commons (sólo CC0, dominio público, CC BY y CC BY-SA — con atribución en la descripción).
Nunca se descargan imágenes de los artículos de prensa ni vídeos de otros creadores."""
import re
from dataclasses import dataclass

import httpx

from app.config import get_settings

UA = "ShortsFactory/1.0 (automated news shorts; contact via repository)"


@dataclass
class Candidate:
    kind: str                 # photo | video
    provider: str
    external_id: str
    download_url: str
    source_url: str
    license: str
    license_url: str
    author: str = ""
    attribution_required: bool = False
    width: int = 0
    height: int = 0
    duration: float = 0
    tags: str = ""           # palabras clave / título del banco, para filtrar material no apto (croma, etc.)


def pexels_photos(q: str, n: int = 8) -> list[Candidate]:
    key = get_settings().pexels_api_key
    if not key:
        return []
    r = httpx.get("https://api.pexels.com/v1/search", params={"query": q, "per_page": n, "orientation": "portrait"},
                  headers={"Authorization": key}, timeout=20)
    r.raise_for_status()
    return [Candidate("photo", "pexels", str(p["id"]), p["src"]["large2x"], p["url"], "Pexels License",
                      "https://www.pexels.com/license/", p.get("photographer", ""), False, p["width"], p["height"], 0, f'{p.get("alt", "")} {p["url"]}')
            for p in r.json().get("photos", [])]


def pexels_videos(q: str, n: int = 8) -> list[Candidate]:
    key = get_settings().pexels_api_key
    if not key:
        return []
    r = httpx.get("https://api.pexels.com/videos/search", params={"query": q, "per_page": n, "orientation": "portrait", "size": "medium"},
                  headers={"Authorization": key}, timeout=20)
    r.raise_for_status()
    out = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            continue
        best = min(files, key=lambda f: abs(f["width"] - 1080) + (0 if f["height"] >= f["width"] else 600))
        out.append(Candidate("video", "pexels", str(v["id"]), best["link"], v["url"], "Pexels License",
                             "https://www.pexels.com/license/", (v.get("user") or {}).get("name", ""), False,
                             best["width"], best["height"], v.get("duration", 0), v.get("url", "")))
    return out


def pixabay_photos(q: str, n: int = 8) -> list[Candidate]:
    key = get_settings().pixabay_api_key
    if not key:
        return []
    r = httpx.get("https://pixabay.com/api/", params={"key": key, "q": q, "per_page": max(3, n), "safesearch": "true", "image_type": "photo"}, timeout=20)
    r.raise_for_status()
    return [Candidate("photo", "pixabay", str(h["id"]), h["largeImageURL"], h["pageURL"], "Pixabay Content License",
                      "https://pixabay.com/service/license-summary/", h.get("user", ""), False, h["imageWidth"], h["imageHeight"], 0, h.get("tags", ""))
            for h in r.json().get("hits", [])]


def pixabay_videos(q: str, n: int = 8) -> list[Candidate]:
    key = get_settings().pixabay_api_key
    if not key:
        return []
    r = httpx.get("https://pixabay.com/api/videos/", params={"key": key, "q": q, "per_page": max(3, n), "safesearch": "true"}, timeout=20)
    r.raise_for_status()
    out = []
    for h in r.json().get("hits", []):
        f = h["videos"].get("large") or h["videos"].get("medium")
        if not f or not f.get("url"):
            continue
        out.append(Candidate("video", "pixabay", str(h["id"]), f["url"], h["pageURL"], "Pixabay Content License",
                             "https://pixabay.com/service/license-summary/", h.get("user", ""), False, f["width"], f["height"], h.get("duration", 0), h.get("tags", "")))
    return out


def unsplash_photos(q: str, n: int = 8) -> list[Candidate]:
    key = get_settings().unsplash_access_key
    if not key:
        return []
    r = httpx.get("https://api.unsplash.com/search/photos", params={"query": q, "per_page": n, "orientation": "portrait"},
                  headers={"Authorization": f"Client-ID {key}"}, timeout=20)
    r.raise_for_status()
    out = []
    for p in r.json().get("results", []):
        out.append(Candidate("photo", "unsplash", p["id"], p["urls"]["regular"].split("?")[0] + "?w=1600&q=85", p["links"]["html"],
                             "Unsplash License", "https://unsplash.com/license", p["user"]["name"], True, p["width"], p["height"]))
        out[-1].extra_download = p["links"].get("download_location")  # Unsplash exige notificar la descarga
    return out


ALLOWED_COMMONS = re.compile(r"^(cc0|public domain|pd|cc by(-sa)? ?\d(\.\d)?.*)$", re.I)


def wikimedia_photos(q: str, n: int = 8) -> list[Candidate]:
    r = httpx.get("https://commons.wikimedia.org/w/api.php", headers={"User-Agent": UA}, timeout=20, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6,
        "gsrlimit": n * 2, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1600})
    r.raise_for_status()
    out = []
    for page in (r.json().get("query", {}).get("pages", {}) or {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = (meta.get("LicenseShortName", {}) or {}).get("value", "")
        if not ALLOWED_COMMONS.match(lic.strip()) or ii.get("width", 0) < 800:
            continue
        author = re.sub(r"<[^>]+>", "", (meta.get("Artist", {}) or {}).get("value", ""))[:150]
        out.append(Candidate("photo", "wikimedia", str(page["pageid"]), ii.get("thumburl") or ii["url"], ii["descriptionurl"], lic,
                             (meta.get("LicenseUrl", {}) or {}).get("value", ""), author, not lic.lower().startswith(("cc0", "public", "pd")),
                             ii.get("width", 0), ii.get("height", 0)))
        if len(out) >= n:
            break
    return out


def configured_providers() -> dict:
    s = get_settings()
    return {"pexels": bool(s.pexels_api_key), "pixabay": bool(s.pixabay_api_key), "unsplash": bool(s.unsplash_access_key),
            "wikimedia": True, "ai_images": bool(s.openai_api_key)}


def download(c: Candidate, dest) -> str:
    with httpx.stream("GET", c.download_url, headers={"User-Agent": UA}, timeout=120, follow_redirects=True) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_bytes(1 << 16):
                f.write(chunk)
    dl = getattr(c, "extra_download", None)
    if dl and get_settings().unsplash_access_key:
        try:
            httpx.get(dl, headers={"Authorization": f"Client-ID {get_settings().unsplash_access_key}"}, timeout=10)
        except httpx.HTTPError:
            pass
    return str(dest)
