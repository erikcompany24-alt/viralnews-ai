from app.models import Asset, NewsItem, Story, Video


def dt(x):
    return x.isoformat() if x else None


def story_brief(s: Story) -> dict:
    return {"id": s.id, "title": s.title, "summary": (s.summary or "")[:400], "category": s.category, "status": s.status,
            "score": s.score, "scores": s.scores or {}, "source_count": s.source_count, "trend_signals": s.trend_signals,
            "verified": s.verified, "first_seen": dt(s.first_seen), "earliest_published": dt(s.earliest_published),
            "discard_reason": s.discard_reason, "ai": s.ai_analysis, "video_ids": [v.id for v in s.videos]}


def item(i: NewsItem) -> dict:
    return {"id": i.id, "source": i.source_name, "domain": i.domain, "title": i.title, "url": i.url, "summary": i.summary,
            "published_at": dt(i.published_at), "is_signal": i.is_signal, "engagement": i.engagement}


def story_full(s: Story) -> dict:
    return {**story_brief(s), "summary": s.summary, "snapshots": s.snapshots, "items": [item(i) for i in s.items]}


def asset(a: Asset) -> dict:
    return {"id": a.id, "scene_index": a.scene_index, "kind": a.kind, "provider": a.provider, "source_url": a.source_url,
            "license": a.license, "license_url": a.license_url, "author": a.author, "is_ai": a.is_ai, "query": a.query,
            "attribution_required": a.attribution_required}


def video_brief(v: Video) -> dict:
    last = v.stats[-1] if v.stats else None
    return {"id": v.id, "story_id": v.story_id, "story_title": v.story.title if v.story else "", "category": v.story.category if v.story else "",
            "status": v.status, "stage_detail": v.stage_detail, "progress": v.progress, "title": v.title or (v.story.title if v.story else ""),
            "duration": v.duration, "target_duration": v.target_duration, "has_file": bool(v.file_path),
            "has_thumbnail": bool(v.thumbnail_path), "scheduled_at": dt(v.scheduled_at), "published_at": dt(v.published_at),
            "uploaded_at": dt(v.uploaded_at), "youtube_video_id": v.youtube_video_id, "error": v.error,
            "contains_ai_media": v.contains_ai_media, "created_at": dt(v.created_at), "updated_at": dt(v.updated_at),
            "qc_passed": (v.qc_report or {}).get("passed"), "style": (v.style or {}).get("name"),
            "views": last.views if last else None}


def video_full(v: Video) -> dict:
    words = (v.voice or {}).get("words")
    return {**video_brief(v), "script": v.script, "script_review": v.script_review, "description": v.description,
            "tags": v.tags, "hashtags": v.hashtags, "voice": {k: x for k, x in (v.voice or {}).items() if k not in ("words", "plan")},
            "word_count": len(words) if words else 0, "style_full": v.style, "qc_report": v.qc_report,
            "assets": [asset(a) for a in v.assets], "attempts": v.attempts, "story": story_full(v.story) if v.story else None,
            "stats": [{"t": dt(s.fetched_at), "views": s.views, "likes": s.likes, "comments": s.comments,
                       "avg_view_percentage": s.avg_view_percentage, "avg_view_duration": s.avg_view_duration,
                       "subscribers_gained": s.subscribers_gained, "engaged_views": s.engaged_views} for s in v.stats]}
