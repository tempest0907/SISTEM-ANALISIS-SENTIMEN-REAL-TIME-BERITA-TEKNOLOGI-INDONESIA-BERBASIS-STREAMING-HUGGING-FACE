"""Akuisisi berita berbahasa Indonesia dari Google News RSS API."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List
from urllib.parse import quote_plus

import feedparser
import requests

from src.ingestion.base import NewsEvent, make_event_id, utc_now_iso


GOOGLE_NEWS_RSS_URL = (
    "https://news.google.com/rss/search?q={query}&hl=id&gl=ID&ceid=ID:id"
)


def _parse_pub_date(raw_date: str) -> str:
    """Konversi tanggal RFC-822 RSS ke format ISO-8601 UTC."""
    if not raw_date:
        return utc_now_iso()
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        return utc_now_iso()


def fetch_google_news(
    topics: Dict[str, List[str]],
    max_per_query: int = 15,
    timeout: int = 15,
) -> List[NewsEvent]:
    """Ambil berita terkini Indonesia berdasarkan daftar topik dan kata kunci."""
    events: List[NewsEvent] = []
    seen_ids = set()
    headers = {"User-Agent": "BigDataUnsrat2026/1.0"}

    for category, queries in topics.items():
        for query in queries:
            url = GOOGLE_NEWS_RSS_URL.format(query=quote_plus(query))
            try:
                resp = requests.get(url, headers=headers, timeout=timeout)
                resp.raise_for_status()
                feed = feedparser.parse(resp.content)
            except requests.RequestException:
                continue

            for entry in feed.entries[:max_per_query]:
                title = (entry.get("title") or "").strip()
                link = (entry.get("link") or "").strip()
                if not title or not link:
                    continue

                source_info = entry.get("source")
                publisher = "Google News"
                if isinstance(source_info, dict) and source_info.get("title"):
                    publisher = source_info["title"].strip()

                if " - " in title:
                    parts = title.rsplit(" - ", 1)
                    if len(parts) == 2 and len(parts[1]) <= 60:
                        if publisher == "Google News" or parts[1].strip().lower() == publisher.lower():
                            title = parts[0].strip()
                            if publisher == "Google News":
                                publisher = parts[1].strip()

                event_id = make_event_id("google_news_id", link, title)
                if event_id in seen_ids:
                    continue
                seen_ids.add(event_id)

                events.append(
                    NewsEvent(
                        event_id=event_id,
                        source="google_news_id",
                        topic_category=category,
                        title=title,
                        summary=(entry.get("summary") or "").strip(),
                        url=link,
                        author_or_publisher=publisher,
                        published_at=_parse_pub_date(entry.get("published", "")),
                        acquired_at=utc_now_iso(),
                        engagement_score=0,
                        comment_count=0,
                        raw_payload={
                            "query": query,
                            "published_raw": entry.get("published", ""),
                        },
                    )
                )

    return events
