"""Akuisisi artikel dan diskusi teknologi dari Dev.to Public REST API."""

from typing import List

import requests

from src.ingestion.base import NewsEvent, make_event_id, utc_now_iso
from src.ingestion.hackernews_source import _infer_category

DEVTO_ARTICLES_URL = "https://dev.to/api/articles"


def fetch_devto(max_items: int = 20, timeout: int = 12) -> List[NewsEvent]:
    """Ambil artikel teknologi terkini beserta metrik engagement dari Dev.to API."""
    try:
        resp = requests.get(
            DEVTO_ARTICLES_URL,
            params={"per_page": max_items},
            headers={"User-Agent": "BigDataUnsrat2026/1.0"},
            timeout=timeout,
        )
        resp.raise_for_status()
        articles = resp.json()
    except requests.RequestException:
        return []

    events: List[NewsEvent] = []
    for art in articles:
        title = (art.get("title") or "").strip()
        url = (art.get("url") or "").strip()
        if not title or not url:
            continue

        tags = art.get("tag_list") or []
        tag_text = " ".join(tags) if isinstance(tags, list) else str(tags)
        desc = (art.get("description") or "").strip()
        category = _infer_category(f"{title} {desc} {tag_text}")
        user = art.get("user") or {}
        author = user.get("name") or user.get("username") or "Dev.to Author"

        events.append(
            NewsEvent(
                event_id=make_event_id("devto", url, title),
                source="devto",
                topic_category=category,
                title=title,
                summary=desc,
                url=url,
                author_or_publisher=author,
                published_at=art.get("published_at") or utc_now_iso(),
                acquired_at=utc_now_iso(),
                engagement_score=int(art.get("positive_reactions_count", 0) or 0),
                comment_count=int(art.get("comments_count", 0) or 0),
                raw_payload={
                    "devto_id": art.get("id"),
                    "tags": tags,
                    "reading_time_minutes": art.get("reading_time_minutes", 0),
                },
            )
        )

    return events
