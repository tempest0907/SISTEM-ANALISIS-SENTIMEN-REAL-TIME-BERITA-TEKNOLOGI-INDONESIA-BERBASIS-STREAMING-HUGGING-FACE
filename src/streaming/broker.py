"""Abstraksi Message Broker untuk pipeline streaming (Local Event Queue & Apache Kafka)."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional


@dataclass
class BrokerMessage:
    """Satu pesan event yang diambil dari topic broker."""

    topic: str
    partition: int
    offset: int
    key: str
    value: Dict[str, Any]
    published_at: str


class LocalEventBroker:
    """Message broker persisten berbasis SQLite WAL dengan semantik Topic, Partition, dan Consumer Group Offset."""

    def __init__(self, db_path: Path, num_partitions: int = 3):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.num_partitions = num_partitions
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS topic_messages (
                    offset_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    partition_id INTEGER NOT NULL,
                    event_key TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    published_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_topic_offset
                ON topic_messages (topic, offset_id)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS consumer_offsets (
                    topic TEXT NOT NULL,
                    group_id TEXT NOT NULL,
                    last_offset INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (topic, group_id)
                )
                """
            )

    def _partition_for_key(self, key: str) -> int:
        digest = hashlib.md5(key.encode("utf-8")).hexdigest()
        return int(digest, 16) % self.num_partitions

    def publish(self, topic: str, key: str, value: Dict[str, Any]) -> int:
        """Kirim event ke topic dan kembalikan offset_id pesan."""
        now_iso = datetime.now(timezone.utc).isoformat()
        partition_id = self._partition_for_key(key)
        payload_json = json.dumps(value, ensure_ascii=False)
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO topic_messages (topic, partition_id, event_key, payload_json, published_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (topic, partition_id, key, payload_json, now_iso),
            )
            return int(cur.lastrowid)

    def consume(
        self, topic: str, group_id: str, max_messages: int = 200
    ) -> List[BrokerMessage]:
        """Ambil batch pesan yang belum dikomit oleh consumer group."""
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT last_offset FROM consumer_offsets WHERE topic = ? AND group_id = ?",
                (topic, group_id),
            ).fetchone()
            last_offset = int(row["last_offset"]) if row else 0

            rows = conn.execute(
                """
                SELECT offset_id, topic, partition_id, event_key, payload_json, published_at
                FROM topic_messages
                WHERE topic = ? AND offset_id > ?
                ORDER BY offset_id ASC
                LIMIT ?
                """,
                (topic, last_offset, max_messages),
            ).fetchall()

        messages: List[BrokerMessage] = []
        for r in rows:
            messages.append(
                BrokerMessage(
                    topic=r["topic"],
                    partition=int(r["partition_id"]),
                    offset=int(r["offset_id"]),
                    key=r["event_key"],
                    value=json.loads(r["payload_json"]),
                    published_at=r["published_at"],
                )
            )
        return messages

    def commit(self, topic: str, group_id: str, last_offset: int) -> None:
        """Simpan offset terakhir yang sukses diproses consumer group."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO consumer_offsets (topic, group_id, last_offset, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(topic, group_id) DO UPDATE SET
                    last_offset = MAX(consumer_offsets.last_offset, excluded.last_offset),
                    updated_at = excluded.updated_at
                """,
                (topic, group_id, last_offset, now_iso),
            )

    def stats(self, topic: str, group_id: str) -> Dict[str, int]:
        """Statistik antrean topic: total pesan, offset terkirim, dan lag consumer."""
        with closing(self._connect()) as conn, conn:
            total_row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(MAX(offset_id), 0) AS max_off FROM topic_messages WHERE topic = ?",
                (topic,),
            ).fetchone()
            off_row = conn.execute(
                "SELECT last_offset FROM consumer_offsets WHERE topic = ? AND group_id = ?",
                (topic, group_id),
            ).fetchone()
        total_msgs = int(total_row["cnt"])
        max_off = int(total_row["max_off"])
        committed = int(off_row["last_offset"]) if off_row else 0
        return {
            "total_messages": total_msgs,
            "latest_offset": max_off,
            "committed_offset": committed,
            "consumer_lag": max(0, max_off - committed),
        }


class KafkaStreamBroker:
    """Adapter Apache Kafka / Redpanda menggunakan library kafka-python-ng."""

    def __init__(self, bootstrap_servers: List[str]):
        from kafka import KafkaProducer  # lazy import agar opsional

        self.bootstrap_servers = bootstrap_servers
        self._producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            key_serializer=lambda k: k.encode("utf-8"),
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode("utf-8"),
            acks="all",
        )

    def publish(self, topic: str, key: str, value: Dict[str, Any]) -> int:
        future = self._producer.send(topic, key=key, value=value)
        record_metadata = future.get(timeout=10)
        return int(record_metadata.offset)

    def consume(
        self, topic: str, group_id: str, max_messages: int = 200
    ) -> List[BrokerMessage]:
        from kafka import KafkaConsumer

        consumer = KafkaConsumer(
            topic,
            bootstrap_servers=self.bootstrap_servers,
            group_id=group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            consumer_timeout_ms=3000,
            key_deserializer=lambda k: k.decode("utf-8") if k else "",
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        )
        messages: List[BrokerMessage] = []
        try:
            for msg in consumer:
                messages.append(
                    BrokerMessage(
                        topic=msg.topic,
                        partition=int(msg.partition),
                        offset=int(msg.offset),
                        key=msg.key,
                        value=msg.value,
                        published_at=datetime.fromtimestamp(
                            msg.timestamp / 1000.0, tz=timezone.utc
                        ).isoformat(),
                    )
                )
                if len(messages) >= max_messages:
                    break
            consumer.commit()
        finally:
            consumer.close()
        return messages

    def commit(self, topic: str, group_id: str, last_offset: int) -> None:
        # Commit sudah ditangani saat consume() pada KafkaConsumer
        return None


def get_broker(
    mode: str,
    db_path: Optional[Path] = None,
    bootstrap_servers: Optional[List[str]] = None,
):
    """Factory untuk membuat instance broker sesuai konfigurasi."""
    if mode == "kafka":
        return KafkaStreamBroker(bootstrap_servers or ["localhost:9092"])
    if db_path is None:
        raise ValueError("db_path wajib diisi untuk mode local_broker")
    return LocalEventBroker(db_path=db_path)
