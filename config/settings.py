"""Konfigurasi terpusat untuk pipeline akuisisi dan analisis sentimen Big Data."""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_LAKE_DIR = DATA_DIR / "raw_lake"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
EXPORT_DIR = DATA_DIR / "exports"
REPORT_DIR = BASE_DIR / "report" / "output"

for _dir in (RAW_LAKE_DIR, WAREHOUSE_DIR, EXPORT_DIR, REPORT_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# Topik pencarian berita Indonesia (Google News RSS) & filter diskusi teknologi
DEFAULT_TOPICS = {
    "Kecerdasan Buatan (AI)": [
        "kecerdasan buatan",
        "artificial intelligence indonesia",
        "AI Indonesia",
        "teknologi AI generatif",
        "machine learning AI",
    ],
    "Ekonomi Digital & Fintech": [
        "ekonomi digital indonesia",
        "fintech qris bank digital",
        "startup digital indonesia",
        "e-commerce UMKM digital",
        "pembayaran digital QRIS",
    ],
    "Keamanan Siber": [
        "keamanan siber kebocoran data",
        "cybersecurity indonesia",
        "serangan siber ransomware",
        "penipuan digital phishing",
        "perlindungan data pribadi BSSN",
    ],
    "Teknologi Global": [
        "data center cloud indonesia",
        "transformasi digital teknologi",
        "semikonduktor chip teknologi",
    ],
}

# Streaming / Message Broker configuration
# Mode: "local_broker" (SQLite WAL Pub-Sub Queue, zero external dependency)
# atau "kafka" (Apache Kafka / Redpanda via kafka-python-ng)
BROKER_MODE = os.getenv("BIGDATA_BROKER_MODE", "local_broker")
BROKER_DB_PATH = WAREHOUSE_DIR / "event_broker.db"
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092").split(",")
KAFKA_TOPIC_RAW = os.getenv("KAFKA_TOPIC_RAW", "raw_news_events")
CONSUMER_GROUP_ID = os.getenv("KAFKA_CONSUMER_GROUP", "sentiment_processor_group")

# Analytical Data Warehouse configuration
SQLITE_DB_PATH = WAREHOUSE_DIR / "bigdata_analytics.db"

# Opsional MariaDB (jika MariaDB service aktif)
MARIADB_ENABLED = os.getenv("MARIADB_ENABLED", "false").lower() == "true"
MARIADB_CONFIG = {
    "host": os.getenv("MARIADB_HOST", "127.0.0.1"),
    "port": int(os.getenv("MARIADB_PORT", "3306")),
    "user": os.getenv("MARIADB_USER", "root"),
    "password": os.getenv("MARIADB_PASSWORD", ""),
    "database": os.getenv("MARIADB_DATABASE", "bigdata_sentiment"),
}

# Pre-trained Hugging Face Sentiment Model (Multilingual: mendukung Bahasa Indonesia & Inggris)
HF_MODEL_NAME = os.getenv(
    "HF_MODEL_NAME",
    "lxyuan/distilbert-base-multilingual-cased-sentiments-student",
)
# Jika True, coba pakai Hugging Face Transformers terlebih dahulu, fallback ke Lexicon+VADER bila offline/gagal
USE_HUGGINGFACE_MODEL = os.getenv("USE_HUGGINGFACE_MODEL", "true").lower() == "true"

# Batas pengambilan per batch agar dataset representatif dan tetap cepat
MAX_ITEMS_PER_TOPIC_GN = 40
MAX_ITEMS_HACKERNEWS = 100
MAX_ITEMS_DEVTO = 100
