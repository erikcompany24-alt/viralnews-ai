import html
import re
import unicodedata
from urllib.parse import urlparse

STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando de del desde donde dos e el ella ellas ellos en entre era es esa
ese eso esta este esto estos fue fueron ha han hasta hay la las le les lo los mas me mi muy no nos o otra otro para pero por porque
que quien se ser si sin sobre son su sus tambien te tiene tras un una uno unos y ya ademas asi segun cada hace hoy ayer mañana manana
the of and to in for on with at by from is are was be as an it its this that after over new says say about into will has have
video ultima hora directo vivo noticias noticia
""".split())


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9ñ ]+", " ", text)


def clean_title(title: str) -> str:
    """Quita el ' - Medio' final que añade Google News y similares."""
    t = strip_html(title)
    t = re.sub(r"\s+[-|–—]\s+[^-|–—]{2,40}$", "", t)
    return t.strip()


def tokens(text: str) -> set[str]:
    return {w for w in normalize(text).split() if len(w) > 2 and w not in STOPWORDS}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def overlap(a: set, b: set) -> float:
    """Coeficiente de solapamiento: robusto cuando un titular es mucho más corto."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def similarity(a: set, b: set) -> float:
    return max(jaccard(a, b), 0.85 * overlap(a, b) if min(len(a), len(b)) >= 4 else 0)


def domain_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


EMOTION_WORDS = {
    "alto": ["muere", "muerto", "muertos", "tragedia", "explosion", "ataque", "guerra", "escandalo", "polemica", "detenido",
              "historico", "record", "brutal", "insolito", "increible", "impactante", "alerta", "dimite", "dimision",
              "terremoto", "incendio", "asesinato", "rescate", "colapso", "prohibe", "despide", "millones", "viral",
              "sorprende", "estalla", "caos", "secreto", "revela", "filtrado", "denuncia"],
    "medio": ["sube", "baja", "anuncia", "lanza", "nuevo", "nueva", "cambio", "crisis", "acuerdo", "subida", "precio",
              "investigacion", "cientificos", "descubren", "estudio", "inteligencia", "artificial", "gana", "pierde"],
}


def emotion_lexicon_score(text: str) -> float:
    toks = set(normalize(text).split())
    hi = len(toks & set(EMOTION_WORDS["alto"]))
    mid = len(toks & set(EMOTION_WORDS["medio"]))
    return min(1.0, 0.35 * hi + 0.12 * mid)
