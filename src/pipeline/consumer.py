"""Consumer / Stream Processor: baca Topic Broker -> NLP Hugging Face -> Data Warehouse."""

from datetime import datetime, timezone
from typing import Dict, List

from config import settings
from src.ingestion.base import NewsEvent
from src.processing import HybridSentimentAnalyzer, preprocess_event_text
from src.storage import AnalyticsWarehouse
from src.streaming import get_broker


def run_consumer_batch(
    analyzer: HybridSentimentAnalyzer = None,
    max_messages: int = 2000,
) -> Dict[str, int]:
    """Konsumsi pesan dari topic broker, jalankan analisis sentimen, dan simpan ke warehouse."""
    broker = get_broker(
        mode=settings.BROKER_MODE,
        db_path=settings.BROKER_DB_PATH,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
    )
    messages = broker.consume(
        topic=settings.KAFKA_TOPIC_RAW,
        group_id=settings.CONSUMER_GROUP_ID,
        max_messages=max_messages,
    )

    warehouse = AnalyticsWarehouse(
        sqlite_path=settings.SQLITE_DB_PATH,
        mariadb_enabled=settings.MARIADB_ENABLED,
        mariadb_config=settings.MARIADB_CONFIG,
    )

    if not messages:
        return {"consumed": 0, "stored": 0}

    sentiment_engine = analyzer or HybridSentimentAnalyzer(
        hf_model_name=settings.HF_MODEL_NAME,
        use_hf=settings.USE_HUGGINGFACE_MODEL,
    )

    parsed_events: List[NewsEvent] = []
    cleaned_texts: List[str] = []
    languages: List[str] = []

    for msg in messages:
        event = NewsEvent.from_dict(msg.value)
        cleaned, lang = preprocess_event_text(
            event.title, event.summary, publisher=event.author_or_publisher
        )
        parsed_events.append(event)
        cleaned_texts.append(cleaned)
        languages.append(lang)

    sentiments = sentiment_engine.analyze_batch(cleaned_texts, languages)
    processed_at = datetime.now(timezone.utc).isoformat()

    records = []
    for event, cleaned, lang, sent in zip(parsed_events, cleaned_texts, languages, sentiments):
        records.append(
            {
                "event_id": event.event_id,
                "source": event.source,
                "topic_category": event.topic_category,
                "title": event.title,
                "cleaned_text": cleaned,
                "url": event.url,
                "author_or_publisher": event.author_or_publisher,
                "language": lang,
                "published_at": event.published_at,
                "acquired_at": event.acquired_at,
                "processed_at": processed_at,
                "engagement_score": event.engagement_score,
                "comment_count": event.comment_count,
                "sentiment_label": sent.label,
                "sentiment_score": sent.score,
                "confidence": sent.confidence,
                "model_used": sent.model_used,
            }
        )

    stored_count = warehouse.upsert_articles(records)
    last_offset = max(m.offset for m in messages)
    broker.commit(
        topic=settings.KAFKA_TOPIC_RAW,
        group_id=settings.CONSUMER_GROUP_ID,
        last_offset=last_offset,
    )

    warehouse.export_powerbi_csv(settings.EXPORT_DIR / "sentiment_analytics_powerbi.csv")
    return {"consumed": len(messages), "stored": stored_count}
