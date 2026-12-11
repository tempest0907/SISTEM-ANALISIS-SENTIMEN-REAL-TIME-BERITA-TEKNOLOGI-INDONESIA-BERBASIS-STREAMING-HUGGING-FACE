"""Akuisisi diskusi teknologi real-time dari Hacker News Firebase REST API."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import requests

from src.ingestion.base import NewsEvent, make_event_id, utc_now_iso

HN_NEWSTORIES_URL = "https://hacker-news.firebaseio.com/v0/newstories.json"
HN_TOPSTORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{item_id}.json"


def _infer_category(text: str) -> str:
    """Kelompokkan judul diskusi ke kategori topik proyek."""
    lower = text.lower()
    if any(k in lower for k in ("ai", "llm", "gpt", "machine learning", "neural", "model", "agent")):
        return "Kecerdasan Buatan (AI)"
    if any(k in lower for k in ("security", "hack", "breach", "cve", "cyber", "malware", "auth", "privacy")):
        return "Keamanan Siber"
    if any(k in lower for k in ("fintech", "bank", "payment", "crypto", "economy", "startup", "market", "saas")):
        return "Ekonomi Digital & Fintech"
    return "Teknologi Global"


def _fetch_item(item_id: int, timeout: int = 10) -> Optional[Dict]:
    try:
        resp = requests.get(HN_ITEM_URL.format(item_id=item_id), timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else None
    except requests.RequestException:
        return None


def fetch_hackernews(max_items: int = 20, use_top: bool = True, timeout: int = 10) -> List[NewsEvent]:
    """Ambil item cerita/diskusi terbaru dari Hacker News API secara paralel."""
    endpoint = HN_TOPSTORIES_URL if use_top else HN_NEWSTORIES_URL
    try:
        resp = requests.get(endpoint, timeout=timeout)
        resp.raise_for_status()
        story_ids = resp.json()[: max_items * 2]
    except requests.RequestException:
        return []

    events: List[NewsEvent] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(_fetch_item, sid, timeout) for sid in story_ids]
        for fut in as_completed(futures):
            item = fut.result()
            if not item or item.get("type") != "story" or not item.get("title"):
                continue

            title = item["title"].strip()
            url = item.get("url") or f"https://news.ycombinator.com/item?id={item['id']}"
            domain = urlparse(url).netloc or "news.ycombinator.com"
            ts = item.get("time")
            published_at = (
                datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
                if ts
                else utc_now_iso()
            )
            summary = (item.get("text") or "").strip()
            category = _infer_category(f"{title} {summary}")

            events.append(
                NewsEvent(
                    event_id=make_event_id("hackernews", url, title),
                    source="hackernews",
                    topic_category=category,
                    title=title,
                    summary=summary,
                    url=url,
                    author_or_publisher=domain,
                    published_at=published_at,
                    acquired_at=utc_now_iso(),
                    engagement_score=int(item.get("score", 0) or 0),
                    comment_count=int(item.get("descendants", 0) or 0),
                    raw_payload={
                        "hn_id": item.get("id"),
                        "by": item.get("by", ""),
                    },
                )
            )
            if len(events) >= max_items:
                break

    return events
