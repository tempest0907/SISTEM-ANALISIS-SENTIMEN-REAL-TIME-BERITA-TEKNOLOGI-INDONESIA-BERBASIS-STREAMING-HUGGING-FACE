"""Dashboard Visualisasi Interaktif Big Data (Streamlit + Plotly)."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import streamlit as st

from config import settings
from src.pipeline.run_pipeline import run_once
from src.processing.trend_analyzer import compute_topic_alerts, extract_top_keywords
from src.storage import AnalyticsWarehouse
from src.streaming.broker import LocalEventBroker

st.set_page_config(
    page_title="Big Data Sentiment Radar 2026",
    page_icon="📊",
    layout="wide",
)

SENTIMENT_COLORS = {
    "positive": "#16a34a",
    "neutral": "#64748b",
    "negative": "#dc2626",
}


def load_data():
    warehouse = AnalyticsWarehouse(sqlite_path=settings.SQLITE_DB_PATH)
    df = warehouse.load_articles_df()
    runs_df = warehouse.load_runs_df()
    broker_stats = {}
    if settings.BROKER_MODE == "local_broker":
        broker = LocalEventBroker(settings.BROKER_DB_PATH)
        broker_stats = broker.stats(settings.KAFKA_TOPIC_RAW, settings.CONSUMER_GROUP_ID)
    return df, runs_df, broker_stats


st.title("📊 Radar Sentimen & Tren Berita Teknologi / Ekonomi Digital")
st.caption(
    "Pipeline Big Data End-to-End: Multi-Source API (Google News ID, Hacker News, Dev.to) → "
    "Streaming Broker → Hugging Face Sentiment Model → Data Lake & Warehouse"
)

with st.sidebar:
    st.header("⚙️ Kontrol Pipeline")
    if st.button("🚀 Jalankan Akuisisi & Analisis Live", type="primary", use_container_width=True):
        with st.spinner("Mengakuisisi berita terbaru & menjalankan analisis sentimen AI..."):
            stats = run_once()
        st.success(
            f"Selesai! Diambil: {stats['fetched_total']} | "
            f"Baru: {stats['new_unique_events']} | "
            f"Dianalisis: {stats['stored']}"
        )
        st.rerun()

    st.divider()
    df_all, runs_df, broker_stats = load_data()

    if not df_all.empty:
        topics = ["Semua"] + sorted(df_all["topic_category"].unique().tolist())
        selected_topic = st.selectbox("Filter Topik", topics)

        sources = sorted(df_all["source"].unique().tolist())
        selected_sources = st.multiselect("Sumber Data", sources, default=sources)

        langs = sorted(df_all["language"].unique().tolist())
        selected_langs = st.multiselect("Bahasa", langs, default=langs)

        sentiments = ["positive", "neutral", "negative"]
        selected_sentiments = st.multiselect("Label Sentimen", sentiments, default=sentiments)

        csv_path = settings.EXPORT_DIR / "sentiment_analytics_powerbi.csv"
        if csv_path.exists():
            st.download_button(
                label="📥 Unduh CSV untuk Power BI",
                data=csv_path.read_bytes(),
                file_name="sentiment_analytics_powerbi.csv",
                mime="text/csv",
                use_container_width=True,
            )
    else:
        selected_topic = "Semua"
        selected_sources = []
        selected_langs = []
        selected_sentiments = []

if df_all.empty:
    st.info(
        "Belum ada data di Data Warehouse. Klik tombol **Jalankan Akuisisi & Analisis Live** "
        "di sidebar kiri untuk memulai pengambilan data pertama."
    )
    st.stop()

filtered = df_all.copy()
if selected_topic != "Semua":
    filtered = filtered[filtered["topic_category"] == selected_topic]
if selected_sources:
    filtered = filtered[filtered["source"].isin(selected_sources)]
if selected_langs:
    filtered = filtered[filtered["language"].isin(selected_langs)]
if selected_sentiments:
    filtered = filtered[filtered["sentiment_label"].isin(selected_sentiments)]

# KPI Row
col1, col2, col3, col4, col5 = st.columns(5)
total_articles = len(filtered)
avg_score = filtered["sentiment_score"].mean() if total_articles else 0.0
pos_pct = (filtered["sentiment_label"] == "positive").mean() * 100 if total_articles else 0.0
neg_pct = (filtered["sentiment_label"] == "negative").mean() * 100 if total_articles else 0.0
lag = broker_stats.get("consumer_lag", 0)

col1.metric("Total Artikel Dianalisis", f"{total_articles:,}")
col2.metric("Rata-rata Skor Sentimen", f"{avg_score:+.3f}")
col3.metric("Sentimen Positif", f"{pos_pct:.1f}%")
col4.metric("Sentimen Negatif", f"{neg_pct:.1f}%")
col5.metric("Stream Consumer Lag", f"{lag} msg")

st.divider()

# Row 1 Charts: Distribusi Sentimen & Sentimen per Topik
c1, c2 = st.columns([1, 1.4])

with c1:
    st.subheader("Distribusi Sentimen Keseluruhan")
    sent_counts = (
        filtered["sentiment_label"]
        .value_counts()
        .reindex(["positive", "neutral", "negative"], fill_value=0)
        .reset_index()
    )
    sent_counts.columns = ["sentiment_label", "count"]
    fig_pie = px.pie(
        sent_counts,
        names="sentiment_label",
        values="count",
        hole=0.45,
        color="sentiment_label",
        color_discrete_map=SENTIMENT_COLORS,
    )
    fig_pie.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=330)
    st.plotly_chart(fig_pie, use_container_width=True)

with c2:
    st.subheader("Perbandingan Sentimen per Topik")
    topic_sent = (
        filtered.groupby(["topic_category", "sentiment_label"])
        .size()
        .reset_index(name="jumlah")
    )
    fig_bar = px.bar(
        topic_sent,
        x="topic_category",
        y="jumlah",
        color="sentiment_label",
        barmode="group",
        color_discrete_map=SENTIMENT_COLORS,
    )
    fig_bar.update_layout(
        xaxis_title="",
        yaxis_title="Jumlah Artikel",
        margin=dict(t=10, b=10, l=10, r=10),
        height=330,
    )
    st.plotly_chart(fig_bar, use_container_width=True)

# Row 2 Charts: Time Series & Perbandingan Sumber
c3, c4 = st.columns([1.4, 1])

with c3:
    st.subheader("Tren Volume & Skor Sentimen Harian")
    ts_df = filtered.copy()
    ts_df["published_dt"] = pd.to_datetime(ts_df["published_at"], errors="coerce", utc=True)
    ts_df = ts_df.dropna(subset=["published_dt"])
    if not ts_df.empty:
        ts_df["tanggal"] = ts_df["published_dt"].dt.tz_convert("Asia/Makassar").dt.date
        daily = (
            ts_df.groupby("tanggal")
            .agg(jumlah=("event_id", "count"), rata_skor=("sentiment_score", "mean"))
            .reset_index()
            .sort_values("tanggal")
        )
        fig_line = px.line(
            daily,
            x="tanggal",
            y="rata_skor",
            markers=True,
            hover_data=["jumlah"],
            labels={"tanggal": "Tanggal", "rata_skor": "Rata-rata Skor Sentimen"},
        )
        fig_line.add_hline(y=0, line_dash="dash", line_color="gray")
        fig_line.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=320)
        st.plotly_chart(fig_line, use_container_width=True)
    else:
        st.info("Data timestamp belum cukup untuk grafik time-series.")

with c4:
    st.subheader("Sentimen per Sumber API")
    src_sent = (
        filtered.groupby(["source", "sentiment_label"])
        .size()
        .reset_index(name="jumlah")
    )
    fig_src = px.bar(
        src_sent,
        x="source",
        y="jumlah",
        color="sentiment_label",
        barmode="stack",
        color_discrete_map=SENTIMENT_COLORS,
    )
    fig_src.update_layout(
        xaxis_title="Sumber Akuisisi",
        yaxis_title="Jumlah Item",
        margin=dict(t=10, b=10, l=10, r=10),
        height=320,
    )
    st.plotly_chart(fig_src, use_container_width=True)

# Row 3: Top Keywords TF-IDF & Topic Risk Alerts
c5, c6 = st.columns(2)

with c5:
    st.subheader("🔑 Kata Kunci Dominan (TF-IDF)")
    kw_df = extract_top_keywords(filtered["cleaned_text"].tolist(), top_n=12)
    if not kw_df.empty:
        fig_kw = px.bar(
            kw_df.sort_values("tfidf_score"),
            x="tfidf_score",
            y="keyword",
            orientation="h",
            hover_data=["doc_freq"],
            labels={"tfidf_score": "Skor TF-IDF", "keyword": "Kata / Frasa"},
        )
        fig_kw.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=340)
        st.plotly_chart(fig_kw, use_container_width=True)
    else:
        st.info("Belum cukup dokumen untuk ekstraksi kata kunci.")

with c6:
    st.subheader("🚨 Ringkasan & Deteksi Risiko Topik")
    alert_df = compute_topic_alerts(filtered)
    if not alert_df.empty:
        st.dataframe(alert_df, use_container_width=True, hide_index=True)

st.divider()

tab1, tab2 = st.tabs(["📰 Data Artikel & Hasil Analisis AI", "📜 Riwayat Eksekusi Pipeline"])

with tab1:
    display_cols = [
        "published_at",
        "source",
        "topic_category",
        "language",
        "title",
        "author_or_publisher",
        "sentiment_label",
        "sentiment_score",
        "confidence",
        "model_used",
        "url",
    ]
    st.dataframe(
        filtered[display_cols].head(100),
        use_container_width=True,
        hide_index=True,
        column_config={
            "url": st.column_config.LinkColumn("Tautan Sumber"),
            "sentiment_score": st.column_config.NumberColumn("Skor", format="%.3f"),
            "confidence": st.column_config.NumberColumn("Confidence", format="%.3f"),
        },
    )

with tab2:
    if not runs_df.empty:
        st.dataframe(runs_df, use_container_width=True, hide_index=True)
    else:
        st.info("Belum ada catatan eksekusi pipeline.")
