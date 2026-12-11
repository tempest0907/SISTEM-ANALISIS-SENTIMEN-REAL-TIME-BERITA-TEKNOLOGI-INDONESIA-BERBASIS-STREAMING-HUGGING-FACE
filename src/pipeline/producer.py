"""Listener / Producer: akuisisi multi-sumber -> Raw Data Lake -> Topic Broker."""

from typing import Dict, List

from config import settings
from src.ingestion import fetch_devto, fetch_google_news, fetch_hackernews
from src.ingestion.base import NewsEvent
from src.storage import RawDataLake
from src.streaming import get_broker


def run_producer_cycle(
    topics: Dict[str, List[str]] = None,
    use_google_news: bool = True,
    use_hackernews: bool = True,
    use_devto: bool = True,
) -> Dict[str, int]:
    """Jalankan satu siklus akuisisi API dan publikasi event ke message broker."""
    active_topics = topics or settings.DEFAULT_TOPICS
    all_events: List[NewsEvent] = []

    if use_google_news:
        all_events.extend(
            fetch_google_news(active_topics, max_per_query=settings.MAX_ITEMS_PER_TOPIC_GN)
        )
    if use_hackernews:
        all_events.extend(fetch_hackernews(max_items=settings.MAX_ITEMS_HACKERNEWS))
    if use_devto:
        all_events.extend(fetch_devto(max_items=settings.MAX_ITEMS_DEVTO))

    lake = RawDataLake(settings.RAW_LAKE_DIR)
    new_events = lake.write_events(all_events)

    broker = get_broker(
        mode=settings.BROKER_MODE,
        db_path=settings.BROKER_DB_PATH,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
    )

    published_count = 0
    for event in new_events:
        broker.publish(
            topic=settings.KAFKA_TOPIC_RAW,
            key=event.event_id,
            value=event.to_dict(),
        )
        published_count += 1

    return {
        "fetched_total": len(all_events),
        "new_unique_events": len(new_events),
        "published_to_broker": published_count,
    }
