"""Analisis kata kunci dominan (TF-IDF) dan deteksi anomali/lonjakan sentimen per topik."""

from typing import List

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

STOPWORDS_COMBINED = {
    # Indonesia
    "yang", "dan", "di", "ke", "dari", "untuk", "pada", "dengan", "ini", "itu",
    "dalam", "adalah", "tidak", "akan", "atau", "juga", "oleh", "bisa", "lebih",
    "dalam", "atas", "para", "saat", "jadi", "karena", "ada", "sudah", "tahun",
    "akan", "telah", "masih", "dapat", "agar", "secara", "melalui", "serta",
    "kata", "hingga", "tentang", "antara", "sebagai", "tersebut", "baru",
    # Inggris
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "how", "why", "what",
    "when", "into", "about", "using", "new", "more", "than", "can", "will",
    # Artefak RSS/Media
    "google", "news", "com", "www", "http", "https", "quot", "amp",
    "kompas", "cnbc", "detik", "20detik", "tribun", "antara", "kontan",
    "tempo", "jurnas", "tirto", "republika", "okezone", "liputan6",
    "idnfinancials", "jawa", "pos", "rri", "bbc", "bisnis",
}


def extract_top_keywords(texts: List[str], top_n: int = 15) -> pd.DataFrame:
    """Ekstrak kata kunci / frasa paling penting berbasis skor TF-IDF."""
    clean_docs = [t for t in texts if isinstance(t, str) and len(t.strip()) > 3]
    if len(clean_docs) < 2:
        return pd.DataFrame(columns=["keyword", "tfidf_score", "doc_freq"])

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        stop_words=list(STOPWORDS_COMBINED),
        max_features=300,
        token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9]{2,}\b",
    )
    try:
        matrix = vectorizer.fit_transform(clean_docs)
    except ValueError:
        return pd.DataFrame(columns=["keyword", "tfidf_score", "doc_freq"])

    terms = vectorizer.get_feature_names_out()
    mean_scores = matrix.mean(axis=0).A1
    doc_freq = (matrix > 0).sum(axis=0).A1

    df = pd.DataFrame(
        {
            "keyword": terms,
            "tfidf_score": mean_scores.round(4),
            "doc_freq": doc_freq.astype(int),
        }
    )
    return df.sort_values(by=["tfidf_score", "doc_freq"], ascending=False).head(top_n).reset_index(drop=True)


def compute_topic_alerts(df: pd.DataFrame) -> pd.DataFrame:
    """Ringkas metrik sentimen per topik dan tandai topik dengan sentimen negatif tinggi."""
    if df.empty:
        return pd.DataFrame()

    grouped = (
        df.groupby("topic_category")
        .agg(
            total_artikel=("event_id", "count"),
            rata_skor_sentimen=("sentiment_score", "mean"),
            persen_positif=("sentiment_label", lambda s: (s == "positive").mean() * 100),
            persen_negatif=("sentiment_label", lambda s: (s == "negative").mean() * 100),
            total_engagement=("engagement_score", "sum"),
        )
        .reset_index()
    )
    grouped["rata_skor_sentimen"] = grouped["rata_skor_sentimen"].round(3)
    grouped["persen_positif"] = grouped["persen_positif"].round(1)
    grouped["persen_negatif"] = grouped["persen_negatif"].round(1)
    grouped["status_risiko"] = grouped["persen_negatif"].apply(
        lambda p: "Waspada (Negatif Tinggi)" if p >= 40.0 else "Normal"
    )
    return grouped.sort_values("total_artikel", ascending=False).reset_index(drop=True)
