from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AppSettings(Base):
    """Fila única (id=1) con la configuración editable desde el panel."""
    __tablename__ = "app_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    automation_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    learned: Mapped[dict] = mapped_column(JSON, default=dict)   # conclusiones del optimizador
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))          # rss | google_news | google_trends | reddit | youtube_trending | hackernews | newsapi | gdelt
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text, default="")     # feed URL, subreddit, query...
    category: Mapped[str] = mapped_column(String(40), default="actualidad")
    country: Mapped[str] = mapped_column(String(8), default="ES")
    language: Mapped[str] = mapped_column(String(8), default="es")
    reliability: Mapped[float] = mapped_column(Float, default=0.7)  # 0-1
    is_signal_only: Mapped[bool] = mapped_column(Boolean, default=False)  # tendencias: suman interés, no cuentan como fuente periodística
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    items_last_fetch: Mapped[int] = mapped_column(Integer, default=0)


class Story(Base):
    """Una noticia agrupada (cluster de artículos que hablan de lo mismo)."""
    __tablename__ = "stories"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    fingerprint: Mapped[str] = mapped_column(Text, default="")   # tokens normalizados para deduplicar
    category: Mapped[str] = mapped_column(String(40), default="actualidad")
    country: Mapped[str] = mapped_column(String(8), default="ES")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    earliest_published: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # detected | analyzed | selected | discarded | in_production | done
    status: Mapped[str] = mapped_column(String(24), default="detected", index=True)
    source_count: Mapped[int] = mapped_column(Integer, default=0)       # medios periodísticos distintos
    trend_signals: Mapped[int] = mapped_column(Integer, default=0)      # coincidencias con tendencias
    engagement: Mapped[float] = mapped_column(Float, default=0)         # upvotes, vistas... normalizado
    snapshots: Mapped[list] = mapped_column(JSON, default=list)         # [{t, sources, engagement}]
    scores: Mapped[dict] = mapped_column(JSON, default=dict)            # desglose
    score: Mapped[float] = mapped_column(Float, default=0, index=True)   # puntuación total 0-100
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_analysis: Mapped[dict | None] = mapped_column(JSON)
    discard_reason: Mapped[str | None] = mapped_column(Text)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items: Mapped[list["NewsItem"]] = relationship(back_populates="story", order_by="NewsItem.published_at")
    videos: Mapped[list["Video"]] = relationship(back_populates="story")


class NewsItem(Base):
    __tablename__ = "news_items"
    __table_args__ = (UniqueConstraint("url", name="uq_news_url"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    source_name: Mapped[str] = mapped_column(String(200))
    domain: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    engagement: Mapped[float] = mapped_column(Float, default=0)
    is_signal: Mapped[bool] = mapped_column(Boolean, default=False)
    story_id: Mapped[int | None] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    story: Mapped[Story | None] = relationship(back_populates="items")


class Video(Base):
    __tablename__ = "videos"
    id: Mapped[int] = mapped_column(primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    story: Mapped[Story] = relationship(back_populates="videos")
    # queued | scripting | assets | voice | rendering | qc | pending_review | approved | scheduled
    # | uploading | uploaded | published | failed | rejected
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    stage_detail: Mapped[str] = mapped_column(String(200), default="")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    target_duration: Mapped[int] = mapped_column(Integer, default=45)
    script: Mapped[dict | None] = mapped_column(JSON)
    script_review: Mapped[dict | None] = mapped_column(JSON)
    voice: Mapped[dict | None] = mapped_column(JSON)          # {provider, voice_id, gender}
    style: Mapped[dict | None] = mapped_column(JSON)          # estilo visual elegido
    music_track_id: Mapped[int | None] = mapped_column(ForeignKey("music_tracks.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    audio_path: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    thumbnail_path: Mapped[str | None] = mapped_column(Text)
    storage_url: Mapped[str | None] = mapped_column(Text)
    duration: Mapped[float | None] = mapped_column(Float)
    contains_ai_media: Mapped[bool] = mapped_column(Boolean, default=False)
    qc_report: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    youtube_video_id: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    assets: Mapped[list["Asset"]] = relationship(back_populates="video", cascade="all, delete-orphan", order_by="Asset.scene_index")
    stats: Mapped[list["VideoStats"]] = relationship(back_populates="video", cascade="all, delete-orphan", order_by="VideoStats.fetched_at")


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    video: Mapped[Video] = relationship(back_populates="assets")
    scene_index: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(16))   # photo | video | ai_image | graphic
    provider: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(200), default="")
    source_url: Mapped[str] = mapped_column(Text, default="")
    local_path: Mapped[str] = mapped_column(Text, default="")
    license: Mapped[str] = mapped_column(String(120))
    license_url: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(200), default="")
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    query: Mapped[str] = mapped_column(Text, default="")


class MusicTrack(Base):
    __tablename__ = "music_tracks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    artist: Mapped[str] = mapped_column(String(200), default="")
    file_path: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(200))
    license_url: Mapped[str] = mapped_column(Text, default="")
    attribution: Mapped[str] = mapped_column(Text, default="")
    mood: Mapped[str] = mapped_column(String(40), default="neutral")   # tension | neutral | upbeat | emotional | epic
    duration: Mapped[float] = mapped_column(Float, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class YouTubeAccount(Base):
    __tablename__ = "youtube_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[str] = mapped_column(String(64))
    channel_title: Mapped[str] = mapped_column(String(200))
    thumbnail_url: Mapped[str] = mapped_column(Text, default="")
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    subscriber_count: Mapped[int] = mapped_column(Integer, default=0)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    video_count: Mapped[int] = mapped_column(Integer, default=0)


class QuotaUsage(Base):
    """Unidades consumidas de la YouTube Data API por día del Pacífico (así resetea Google)."""
    __tablename__ = "quota_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[str] = mapped_column(String(10), unique=True)
    units: Mapped[int] = mapped_column(Integer, default=0)


class VideoStats(Base):
    __tablename__ = "video_stats"
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    video: Mapped[Video] = relationship(back_populates="stats")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    avg_view_duration: Mapped[float | None] = mapped_column(Float)
    avg_view_percentage: Mapped[float | None] = mapped_column(Float)
    subscribers_gained: Mapped[int | None] = mapped_column(Integer)
    engaged_views: Mapped[int | None] = mapped_column(Integer)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(10), default="info")   # info | warning | error
    component: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    story_id: Mapped[int | None] = mapped_column(Integer)
    video_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict | None] = mapped_column(JSON)


class StoredSecret(Base):
    __tablename__ = "stored_secrets"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_enc: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
