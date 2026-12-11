"""CLI utama untuk menjalankan pipeline Big Data (sekali jalan atau mode streaming)."""

import argparse
from datetime import datetime, timezone
import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import settings
from src.ingestion.base import NewsEvent
from src.pipeline.consumer import run_consumer_batch
from src.pipeline.producer import run_producer_cycle
from src.processing import HybridSentimentAnalyzer, preprocess_event_text
from src.storage import AnalyticsWarehouse


def run_once(analyzer: HybridSentimentAnalyzer = None) -> dict:
    """Eksekusi satu siklus penuh Producer -> Broker -> Consumer -> Warehouse."""
    started_at = datetime.now(timezone.utc).isoformat()
    prod_stats = run_producer_cycle()
    cons_stats = run_consumer_batch(analyzer=analyzer)

    warehouse = AnalyticsWarehouse(
        sqlite_path=settings.SQLITE_DB_PATH,
        mariadb_enabled=settings.MARIADB_ENABLED,
        mariadb_config=settings.MARIADB_CONFIG,
    )
    warehouse.log_run(
        started_at=started_at,
        broker_mode=settings.BROKER_MODE,
        acquired_count=prod_stats["fetched_total"],
        published_count=prod_stats["published_to_broker"],
        processed_count=cons_stats["stored"],
        notes="End-to-end pipeline execution",
    )
    return {**prod_stats, **cons_stats}


def reprocess_from_lake(analyzer: HybridSentimentAnalyzer = None) -> dict:
    """Proses ulang seluruh event di Raw Data Lake ke Warehouse tanpa duplikasi."""
    sentiment_engine = analyzer or HybridSentimentAnalyzer(
        hf_model_name=settings.HF_MODEL_NAME,
        use_hf=settings.USE_HUGGINGFACE_MODEL,
    )
    warehouse = AnalyticsWarehouse(
        sqlite_path=settings.SQLITE_DB_PATH,
        mariadb_enabled=settings.MARIADB_ENABLED,
        mariadb_config=settings.MARIADB_CONFIG,
    )

    events_by_id = {}
    for jsonl_file in sorted(settings.RAW_LAKE_DIR.rglob("events.jsonl")):
        for line in jsonl_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = NewsEvent.from_dict(json.loads(line))
            if ev.source == "google_news_id" and ev.author_or_publisher and f" - {ev.author_or_publisher}" in ev.title:
                ev.title = ev.title.rsplit(f" - {ev.author_or_publisher}", 1)[0].strip()
            events_by_id[ev.event_id] = ev

    events = list(events_by_id.values())
    if not events:
        return {"reprocessed": 0}

    cleaned_texts, languages = [], []
    for ev in events:
        cleaned, lang = preprocess_event_text(ev.title, ev.summary, publisher=ev.author_or_publisher)
        cleaned_texts.append(cleaned)
        languages.append(lang)

    sentiments = sentiment_engine.analyze_batch(cleaned_texts, languages)
    processed_at = datetime.now(timezone.utc).isoformat()
    records = [
        {
            "event_id": ev.event_id,
            "source": ev.source,
            "topic_category": ev.topic_category,
            "title": ev.title,
            "cleaned_text": cleaned,
            "url": ev.url,
            "author_or_publisher": ev.author_or_publisher,
            "language": lang,
            "published_at": ev.published_at,
            "acquired_at": ev.acquired_at,
            "processed_at": processed_at,
            "engagement_score": ev.engagement_score,
            "comment_count": ev.comment_count,
            "sentiment_label": sent.label,
            "sentiment_score": sent.score,
            "confidence": sent.confidence,
            "model_used": sent.model_used,
        }
        for ev, cleaned, lang, sent in zip(events, cleaned_texts, languages, sentiments)
    ]
    updated = warehouse.upsert_articles(records)
    warehouse.export_powerbi_csv(settings.EXPORT_DIR / "sentiment_analytics_powerbi.csv")
    return {"reprocessed": updated}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pipeline Akuisisi & Analisis Sentimen Berita Big Data 2026"
    )
    parser.add_argument(
        "--mode",
        choices=["once", "stream", "reprocess"],
        default="once",
        help="once = 1 batch, stream = looping berkala, reprocess = proses ulang data dari Raw Data Lake",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Jeda detik antar siklus pada mode stream",
    )
    parser.add_argument(
        "--cycles",
        type=int,
        default=3,
        help="Jumlah siklus pada mode stream (0 = tanpa batas hingga Ctrl+C)",
    )
    args = parser.parse_args()

    analyzer = HybridSentimentAnalyzer(
        hf_model_name=settings.HF_MODEL_NAME,
        use_hf=settings.USE_HUGGINGFACE_MODEL,
    )

    if args.mode == "once":
        stats = run_once(analyzer=analyzer)
        print("[Pipeline Selesai]", stats)
        return

    if args.mode == "reprocess":
        stats = reprocess_from_lake(analyzer=analyzer)
        print("[Reprocess Selesai]", stats)
        return

    cycle = 0
    try:
        while args.cycles == 0 or cycle < args.cycles:
            cycle += 1
            print(f"[Stream Cycle #{cycle}] Memulai akuisisi & analisis...")
            stats = run_once(analyzer=analyzer)
            print(f"[Stream Cycle #{cycle}] Hasil:", stats)
            if args.cycles != 0 and cycle >= args.cycles:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[Stream] Dihentikan oleh pengguna.")


if __name__ == "__main__":
    main()
