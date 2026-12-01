"""Cálculo de huecos de publicación según vídeos/día y horarios configurados."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Video

OCCUPYING = ("scheduled", "uploading", "uploaded", "published")


def daily_times(config: dict) -> list[str]:
    times = sorted(set(config.get("publish_times") or []))
    n = int(config.get("videos_per_day", 3))
    if len(times) >= n:
        # repartir: si hay más horas que vídeos, coger horas espaciadas
        if len(times) == n:
            return times
        step = len(times) / n
        return [times[int(i * step)] for i in range(n)]
    # faltan horas: completar uniformemente entre 09:00 y 23:00
    extra = n - len(times)
    start, end = 9 * 60, 23 * 60
    gen = [f"{(start + int((end - start) * (i + 0.5) / extra)) // 60:02d}:{(start + int((end - start) * (i + 0.5) / extra)) % 60:02d}" for i in range(extra)]
    return sorted(set(times + gen))


def upcoming_slots(config: dict, days: int = 3, after: datetime | None = None) -> list[datetime]:
    tz = ZoneInfo(get_settings().timezone)
    now = after or datetime.now(timezone.utc)
    local_today = now.astimezone(tz).date()
    out = []
    for d in range(days + 1):
        day = local_today + timedelta(days=d)
        for t in daily_times(config):
            h, m = map(int, t.split(":"))
            dt = datetime(day.year, day.month, day.day, h, m, tzinfo=tz).astimezone(timezone.utc)
            if dt > now:
                out.append(dt)
    return sorted(out)


def taken_slots(db: Session) -> set[datetime]:
    rows = db.scalars(select(Video.scheduled_at).where(Video.status.in_(OCCUPYING), Video.scheduled_at.isnot(None))).all()
    return {r if r.tzinfo else r.replace(tzinfo=timezone.utc) for r in rows}


def next_free_slot(db: Session, config: dict, min_lead_minutes: int = 20) -> datetime | None:
    after = datetime.now(timezone.utc) + timedelta(minutes=min_lead_minutes)
    taken = {t.replace(second=0, microsecond=0) for t in taken_slots(db)}
    for s in upcoming_slots(config, days=7, after=after):
        if s.replace(second=0, microsecond=0) not in taken:
            return s
    return None


def free_slots_within(db: Session, config: dict, hours: int) -> int:
    limit = datetime.now(timezone.utc) + timedelta(hours=hours)
    taken = {t.replace(second=0, microsecond=0) for t in taken_slots(db)}
    return sum(1 for s in upcoming_slots(config, days=3) if s <= limit and s.replace(second=0, microsecond=0) not in taken)
