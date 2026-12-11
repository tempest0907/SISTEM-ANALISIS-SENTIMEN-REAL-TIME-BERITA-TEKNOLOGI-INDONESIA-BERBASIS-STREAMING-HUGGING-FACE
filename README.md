# Radar Sentimen & Tren Berita Teknologi / Ekonomi Digital Indonesia (Big Data 2026)

Proyek akuisisi dan analisis Big Data end-to-end berbasis Python:
**Multi-Source Public API → Producer & Raw Data Lake → Streaming Broker (Local WAL / Apache Kafka) → Consumer & Hugging Face Sentiment Model → Analytical Data Warehouse (SQLite / MariaDB) → Dashboard Interaktif (Streamlit + Plotly & Ekspor Power BI)**.

## Struktur Folder
- `config/settings.py` — Konfigurasi topik, API, mode broker, storage, dan model AI.
- `src/ingestion/` — Akuisisi data dari Google News RSS Indonesia, Hacker News Firebase API, dan Dev.to REST API.
- `src/streaming/broker.py` — Dual-mode streaming broker (`local_broker` SQLite WAL pub-sub queue dan adapter `kafka`).
- `src/processing/` — Prapemrosesan teks (`BeautifulSoup`), deteksi bahasa (`id`/`en`), analisis sentimen Hugging Face (`lxyuan/distilbert-base-multilingual-cased-sentiments-student`) dengan fallback VADER/Lexicon, serta ekstraksi kata kunci TF-IDF.
- `src/storage/` — Raw Data Lake (JSONL berpartisi `source/date`) dan Data Warehouse (`SQLite` + opsi `MariaDB`) beserta ekspor CSV siap Power BI.
- `src/pipeline/` — `producer.py`, `consumer.py`, dan `run_pipeline.py` (mode `once` dan `stream`).
- `dashboard/app.py` — Dashboard interaktif Streamlit + Plotly.
- `report/diagram_arsitektur.py` — Generator diagram arsitektur sistem PNG.
- `report/generate_report.py` — Generator dokumen laporan Word A4 (`.docx`) sesuai sistematika Bab I–V.

## Cara Menjalankan
1. Jalankan pipeline sekali (batch):
   ```powershell
   & "D:\Software Probstat\python.exe" src\pipeline\run_pipeline.py --mode once
   ```
2. Jalankan pipeline mode streaming (misal 3 siklus, jeda 30 detik):
   ```powershell
   & "D:\Software Probstat\python.exe" src\pipeline\run_pipeline.py --mode stream --interval 30 --cycles 3
   ```
3. Jalankan Dashboard Interaktif:
   ```powershell
   & "D:\Software Probstat\python.exe" -m streamlit run dashboard\app.py
   ```
4. Buat diagram arsitektur dan draft laporan `.docx` (otomatis terisi data & grafik nyata dari warehouse):
   ```powershell
   & "D:\Software Probstat\python.exe" report\diagram_arsitektur.py
   & "D:\Software Probstat\python.exe" report\generate_report.py
   ```
5. File CSV untuk **Microsoft Power BI** otomatis tersimpan di:
   `data/exports/sentiment_analytics_powerbi.csv`
