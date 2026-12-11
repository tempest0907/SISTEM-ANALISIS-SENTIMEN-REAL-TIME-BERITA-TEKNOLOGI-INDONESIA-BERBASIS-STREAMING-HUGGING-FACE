"""Model data standar untuk event akuisisi berita dan diskusi teknologi."""

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
from typing import Any, Dict


@dataclass
class NewsEvent:
    """Representasi terstandarisasi dari satu item berita atau diskusi yang diakuisisi."""

    event_id: str
    source: str
    topic_category: str
    title: str
    summary: str
    url: str
    author_or_publisher: str
    published_at: str
    acquired_at: str
    engagement_score: int = 0
    comment_count: int = 0
    raw_payload: Dict[str, Any] = None

    def to_dict(self) -> Dict[str, Any]:
        """Konversi dataclass menjadi dictionary serializable."""
        data = asdict(self)
        if data["raw_payload"] is None:
            data["raw_payload"] = {}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NewsEvent":
        """Bangun kembali NewsEvent dari dictionary JSON."""
        return cls(
            event_id=data["event_id"],
            source=data["source"],
            topic_category=data["topic_category"],
            title=data["title"],
            summary=data.get("summary", ""),
            url=data.get("url", ""),
            author_or_publisher=data.get("author_or_publisher", "Unknown"),
            published_at=data.get("published_at", ""),
            acquired_at=data.get("acquired_at", utc_now_iso()),
            engagement_score=int(data.get("engagement_score", 0) or 0),
            comment_count=int(data.get("comment_count", 0) or 0),
            raw_payload=data.get("raw_payload", {}),
        )


def make_event_id(source: str, url: str, title: str) -> str:
    """Hasilkan ID unik deterministik berbasis SHA-256 untuk deduplikasi."""
    key = f"{source.strip().lower()}|{url.strip()}|{title.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def utc_now_iso() -> str:
    """Timestamp UTC saat ini dalam format ISO-8601."""
    return datetime.now(timezone.utc).isoformat()
