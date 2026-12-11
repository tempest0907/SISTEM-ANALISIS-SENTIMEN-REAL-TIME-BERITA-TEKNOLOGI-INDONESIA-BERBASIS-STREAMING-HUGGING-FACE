"""Analytical Data Warehouse (SQLite + opsi MariaDB) dan ekspor siap Power BI."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional

import pandas as pd


class AnalyticsWarehouse:
    """Mengelola penyimpanan analitik terstruktur untuk berita/diskusi yang telah dianalisis."""

    def __init__(
        self,
        sqlite_path: Path,
        mariadb_enabled: bool = False,
        mariadb_config: Optional[Dict[str, Any]] = None,
    ):
        self.sqlite_path = Path(sqlite_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.mariadb_enabled = mariadb_enabled
        self.mariadb_config = mariadb_config or {}
        self._init_sqlite()
        if self.mariadb_enabled:
            self._init_mariadb()

    def _connect_sqlite(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.sqlite_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_sqlite(self) -> None:
        with closing(self._connect_sqlite()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analyzed_articles (
                    event_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    topic_category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    cleaned_text TEXT NOT NULL,
                    url TEXT NOT NULL,
                    author_or_publisher TEXT NOT NULL,
                    language TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    acquired_at TEXT NOT NULL,
                    processed_at TEXT NOT NULL,
                    engagement_score INTEGER NOT NULL DEFAULT 0,
                    comment_count INTEGER NOT NULL DEFAULT 0,
                    sentiment_label TEXT NOT NULL,
                    sentiment_score REAL NOT NULL,
                    confidence REAL NOT NULL,
                    model_used TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_articles_topic_sent
                ON analyzed_articles (topic_category, sentiment_label, published_at)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pipeline_runs (
                    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    broker_mode TEXT NOT NULL,
                    acquired_count INTEGER NOT NULL,
                    published_count INTEGER NOT NULL,
                    processed_count INTEGER NOT NULL,
                    notes TEXT
                )
                """
            )

    def _connect_mariadb(self):
        import pymysql

        cfg = dict(self.mariadb_config)
        db_name = cfg.pop("database", "bigdata_sentiment")
        conn = pymysql.connect(**cfg, autocommit=True)
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
            cur.execute(f"USE `{db_name}`")
        return conn

    def _init_mariadb(self) -> None:
        try:
            conn = self._connect_mariadb()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS analyzed_articles (
                        event_id VARCHAR(64) PRIMARY KEY,
                        source VARCHAR(64) NOT NULL,
                        topic_category VARCHAR(128) NOT NULL,
                        title TEXT NOT NULL,
                        cleaned_text TEXT NOT NULL,
                        url TEXT NOT NULL,
                        author_or_publisher VARCHAR(255) NOT NULL,
                        language VARCHAR(16) NOT NULL,
                        published_at VARCHAR(64) NOT NULL,
                        acquired_at VARCHAR(64) NOT NULL,
                        processed_at VARCHAR(64) NOT NULL,
                        engagement_score INT NOT NULL DEFAULT 0,
                        comment_count INT NOT NULL DEFAULT 0,
                        sentiment_label VARCHAR(32) NOT NULL,
                        sentiment_score DOUBLE NOT NULL,
                        confidence DOUBLE NOT NULL,
                        model_used VARCHAR(128) NOT NULL
                    )
                    """
                )
            conn.close()
        except Exception as exc:
            print(f"[Warehouse] Peringatan koneksi MariaDB gagal ({exc}); lanjut dengan SQLite.")
            self.mariadb_enabled = False

    def upsert_articles(self, records: List[Dict[str, Any]]) -> int:
        """Simpan atau perbarui hasil analisis sentimen ke Warehouse."""
        if not records:
            return 0
        sql = """
            INSERT INTO analyzed_articles (
                event_id, source, topic_category, title, cleaned_text, url,
                author_or_publisher, language, published_at, acquired_at, processed_at,
                engagement_score, comment_count, sentiment_label, sentiment_score,
                confidence, model_used
            ) VALUES (
                :event_id, :source, :topic_category, :title, :cleaned_text, :url,
                :author_or_publisher, :language, :published_at, :acquired_at, :processed_at,
                :engagement_score, :comment_count, :sentiment_label, :sentiment_score,
                :confidence, :model_used
            )
            ON CONFLICT(event_id) DO UPDATE SET
                title = excluded.title,
                cleaned_text = excluded.cleaned_text,
                language = excluded.language,
                sentiment_label = excluded.sentiment_label,
                sentiment_score = excluded.sentiment_score,
                confidence = excluded.confidence,
                model_used = excluded.model_used,
                processed_at = excluded.processed_at
        """
        with closing(self._connect_sqlite()) as conn, conn:
            conn.executemany(sql, records)

        if self.mariadb_enabled:
            try:
                mconn = self._connect_mariadb()
                msql = """
                    INSERT INTO analyzed_articles (
                        event_id, source, topic_category, title, cleaned_text, url,
                        author_or_publisher, language, published_at, acquired_at, processed_at,
                        engagement_score, comment_count, sentiment_label, sentiment_score,
                        confidence, model_used
                    ) VALUES (
                        %(event_id)s, %(source)s, %(topic_category)s, %(title)s, %(cleaned_text)s, %(url)s,
                        %(author_or_publisher)s, %(language)s, %(published_at)s, %(acquired_at)s, %(processed_at)s,
                        %(engagement_score)s, %(comment_count)s, %(sentiment_label)s, %(sentiment_score)s,
                        %(confidence)s, %(model_used)s
                    )
                    ON DUPLICATE KEY UPDATE
                        sentiment_label = VALUES(sentiment_label),
                        sentiment_score = VALUES(sentiment_score),
                        confidence = VALUES(confidence),
                        model_used = VALUES(model_used),
                        processed_at = VALUES(processed_at)
                """
                with mconn.cursor() as cur:
                    cur.executemany(msql, records)
                mconn.close()
            except Exception as exc:
                print(f"[Warehouse] Peringatan sync MariaDB dilewati: {exc}")

        return len(records)

    def log_run(
        self,
        started_at: str,
        broker_mode: str,
        acquired_count: int,
        published_count: int,
        processed_count: int,
        notes: str = "",
    ) -> None:
        """Catat riwayat eksekusi pipeline untuk audit dan monitoring."""
        finished_at = datetime.now(timezone.utc).isoformat()
        with closing(self._connect_sqlite()) as conn, conn:
            conn.execute(
                """
                INSERT INTO pipeline_runs (
                    started_at, finished_at, broker_mode, acquired_count,
                    published_count, processed_count, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    started_at,
                    finished_at,
                    broker_mode,
                    acquired_count,
                    published_count,
                    processed_count,
                    notes,
                ),
            )

    def load_articles_df(self) -> pd.DataFrame:
        """Muat seluruh tabel analyzed_articles sebagai Pandas DataFrame."""
        with closing(self._connect_sqlite()) as conn, conn:
            df = pd.read_sql_query(
                "SELECT * FROM analyzed_articles ORDER BY published_at DESC", conn
            )
        return df

    def load_runs_df(self) -> pd.DataFrame:
        """Muat riwayat eksekusi pipeline."""
        with closing(self._connect_sqlite()) as conn, conn:
            return pd.read_sql_query(
                "SELECT * FROM pipeline_runs ORDER BY run_id DESC LIMIT 50", conn
            )

    def export_powerbi_csv(self, output_path: Path) -> Path:
        """Ekspor data terstruktur ke CSV UTF-8 BOM agar siap dibuka langsung di Microsoft Power BI."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df = self.load_articles_df()
        df.to_csv(output_path, index=False, encoding="utf-8-sig")
        return output_path
