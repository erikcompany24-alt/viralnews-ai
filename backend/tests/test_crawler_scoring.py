"""Rastreo real contra un feed RSS servido localmente: deduplicación, agrupación y puntuación."""
import http.server
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from app.db import SessionLocal, init_db
from app.models import NewsItem, Source, Story
from app.services.crawler.crawler import crawl_all
from app.services.scheduler import daily_times, upcoming_slots
from app.services.text_utils import clean_title, similarity, tokens


def _feed(items):
    now = datetime.now(timezone.utc)
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description><pubDate>{format_datetime(now - timedelta(minutes=m))}</pubDate></item>"
                   for t, u, d, m in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{body}</channel></rss>'.encode()


FEEDS = {
    "/a.xml": _feed([("El Gobierno aprueba la subida del salario mínimo a 1.250 euros - Medio A", "https://a.es/1", "El Consejo de Ministros aprueba la subida del SMI.", 30),
                     ("Un cometa visible a simple vista sorprende a los astrónomos", "https://a.es/2", "Los astrónomos observan un cometa brillante.", 50)]),
    "/b.xml": _feed([("Aprobada la subida del salario mínimo: 1.250 euros al mes", "https://b.es/1", "El SMI subirá a 1.250 euros.", 20),
                     ("Noticia sin relación sobre fútbol y la Liga", "https://b.es/2", "", 10)]),
}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml")
        self.end_headers()
        self.wfile.write(FEEDS.get(self.path, b""))

    def log_message(self, *a):
        pass


def test_crawl_dedup_and_cluster():
    init_db()
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    db = SessionLocal()
    db.query(NewsItem).delete()
    db.query(Story).delete()
    db.query(Source).delete()
    a = Source(kind="rss", name="Medio A", url=f"http://127.0.0.1:{port}/a.xml", category="economia")
    b = Source(kind="rss", name="Medio B", url=f"http://127.0.0.1:{port}/b.xml", category="economia")
    db.add_all([a, b])
    db.commit()
    for s in (a, b):
        crawl_all(db, s.id)
    stories = db.query(Story).all()
    smi = [s for s in stories if "salario" in s.title.lower()]
    assert len(smi) == 1, [s.title for s in stories]
    assert smi[0].source_count == 2
    assert smi[0].score > 0 and "velocity" in smi[0].scores
    assert len(stories) == 3
    # segundo rastreo: no duplica artículos
    crawl_all(db, a.id)
    assert db.query(NewsItem).count() == 4
    srv.shutdown()
    db.close()


def test_text_utils():
    assert clean_title("Titular de prueba largo - El País") == "Titular de prueba largo"
    assert similarity(tokens("Aprobada la subida del salario mínimo"), tokens("El Gobierno aprueba la subida del salario mínimo")) > 0.5


def test_schedule_slots():
    cfg = {"publish_times": ["10:00", "14:00", "18:00", "21:00"], "videos_per_day": 2}
    assert daily_times(cfg) == ["10:00", "18:00"]
    cfg2 = {"publish_times": ["10:00"], "videos_per_day": 3}
    assert len(daily_times(cfg2)) == 3
    assert len(upcoming_slots(cfg, days=2)) >= 4
