"""Unit test untuk memverifikasi komponen pipeline tanpa bergantung pada jaringan eksternal."""

import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.ingestion.base import NewsEvent, make_event_id, utc_now_iso
from src.processing.preprocessor import preprocess_event_text
from src.processing.sentiment_analyzer import HybridSentimentAnalyzer
from src.processing.trend_analyzer import compute_topic_alerts, extract_top_keywords
from src.storage.datalake import RawDataLake
from src.storage.warehouse import AnalyticsWarehouse
from src.streaming.broker import LocalEventBroker


def test_end_to_end_offline_components():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        lake = RawDataLake(tmp_path / "lake")
        broker = LocalEventBroker(tmp_path / "broker.db")
        warehouse = AnalyticsWarehouse(tmp_path / "analytics.db")

        sample = [
            NewsEvent(
                event_id=make_event_id("google_news_id", "https://example.com/1", "AI Dorong Ekonomi Digital"),
                source="google_news_id",
                topic_category="Kecerdasan Buatan (AI)",
                title="AI Dorong Ekonomi Digital Indonesia Meningkat Pesat",
                summary="<p>Inovasi kecerdasan buatan memberikan peluang besar.</p>",
                url="https://example.com/1",
                author_or_publisher="Media Tech",
                published_at=utc_now_iso(),
                acquired_at=utc_now_iso(),
            ),
            NewsEvent(
                event_id=make_event_id("hackernews", "https://example.com/2", "Major Security Breach"),
                source="hackernews",
                topic_category="Keamanan Siber",
                title="Critical security breach and ransomware attack hits cloud servers",
                summary="Severe vulnerability exploited across networks.",
                url="https://example.com/2",
                author_or_publisher="example.com",
                published_at=utc_now_iso(),
                acquired_at=utc_now_iso(),
                engagement_score=120,
                comment_count=45,
            ),
        ]

        # Test deduplication in Data Lake
        written_1 = lake.write_events(sample)
        assert len(written_1) == 2
        written_2 = lake.write_events(sample)
        assert len(written_2) == 0

        # Test Broker publish & consume
        for ev in written_1:
            broker.publish("raw_news_events", ev.event_id, ev.to_dict())

        msgs = broker.consume("raw_news_events", "test_group", max_messages=10)
        assert len(msgs) == 2

        analyzer = HybridSentimentAnalyzer(use_hf=False)
        cleaned_texts, langs = [], []
        for m in msgs:
            ev = NewsEvent.from_dict(m.value)
            c, l = preprocess_event_text(ev.title, ev.summary, publisher=ev.author_or_publisher)
            cleaned_texts.append(c)
            langs.append(l)

        # Pastikan deduplikasi ringkasan RSS & deteksi bahasa headline singkat akurat
        rss_clean, rss_lang = preprocess_event_text(
            "Semakin Miskin karena AI - Kompas.id",
            "<a href='https://news.google.com/1'>Semakin Miskin karena AI</a> Kompas.id",
            publisher="Kompas.id",
        )
        assert rss_clean == "Semakin Miskin karena AI"
        assert rss_lang == "id"

        assert langs == ["id", "en"]
        sents = analyzer.analyze_batch(cleaned_texts, langs)
        assert sents[0].label == "positive"
        assert sents[1].label == "negative"

        records = []
        for m, c, l, s in zip(msgs, cleaned_texts, langs, sents):
            ev = NewsEvent.from_dict(m.value)
            records.append(
                {
                    "event_id": ev.event_id,
                    "source": ev.source,
                    "topic_category": ev.topic_category,
                    "title": ev.title,
                    "cleaned_text": c,
                    "url": ev.url,
                    "author_or_publisher": ev.author_or_publisher,
                    "language": l,
                    "published_at": ev.published_at,
                    "acquired_at": ev.acquired_at,
                    "processed_at": utc_now_iso(),
                    "engagement_score": ev.engagement_score,
                    "comment_count": ev.comment_count,
                    "sentiment_label": s.label,
                    "sentiment_score": s.score,
                    "confidence": s.confidence,
                    "model_used": s.model_used,
                }
            )

        assert warehouse.upsert_articles(records) == 2
        broker.commit("raw_news_events", "test_group", max(m.offset for m in msgs))
        assert broker.stats("raw_news_events", "test_group")["consumer_lag"] == 0

        df = warehouse.load_articles_df()
        assert len(df) == 2
        kw = extract_top_keywords(df["cleaned_text"].tolist(), top_n=5)
        assert not kw.empty
        alerts = compute_topic_alerts(df)
        assert len(alerts) == 2

        csv_out = warehouse.export_powerbi_csv(tmp_path / "powerbi.csv")
        assert csv_out.exists()
        print("ALL OFFLINE TESTS PASSED!")


if __name__ == "__main__":
    test_end_to_end_offline_components()
