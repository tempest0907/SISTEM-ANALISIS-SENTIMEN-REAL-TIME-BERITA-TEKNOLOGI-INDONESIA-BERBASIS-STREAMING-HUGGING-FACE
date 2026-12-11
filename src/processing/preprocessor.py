"""Prapemrosesan teks dan deteksi bahasa (Indonesia / Inggris)."""

import html
import re
from typing import Tuple

from bs4 import BeautifulSoup

ID_MARKERS = {
    "yang", "dan", "di", "ke", "dari", "untuk", "pada", "dengan", "ini", "itu",
    "dalam", "adalah", "tidak", "akan", "atau", "juga", "oleh", "bisa", "lebih",
    "indonesia", "pemerintah", "ekonomi", "teknologi", "kecerdasan", "buatan",
    "karena", "semakin", "miskin", "harus", "pakai", "bikin", "kena", "masih",
    "jadi", "bukan", "cuma", "hingga", "bantu", "dorong", "perkuat", "waspada",
    "bocor", "kebocoran", "serangan", "keamanan", "siber", "peretasan", "penipuan",
    "ancaman", "juta", "miliar", "triliun", "rupiah", "daerah", "pelosok",
    "layanan", "pengguna", "masyarakat", "perusahaan", "tahun", "baru", "saat",
    "melalui", "serta", "menjadi", "sebagai", "tersebut", "tentang", "antara",
    "masuk", "keluar", "wajib", "resmi", "cegah", "pantau", "ciptakan", "manfaatkan",
}

EN_MARKERS = {
    "the", "and", "of", "to", "in", "for", "is", "on", "that", "with", "as",
    "are", "be", "this", "from", "by", "an", "how", "why", "what", "using",
    "about", "more", "new", "over", "after", "before", "into", "your", "its",
    "can", "will", "has", "have", "was", "were", "been", "they", "their",
    "should", "could", "hits", "exits", "below", "critical", "security",
    "breach", "attack", "getting", "poorer", "because", "ransomware", "servers",
}


def clean_text(raw_text: str) -> str:
    """Bersihkan tag HTML, entitas karakter, URL, dan spasi berlebih."""
    if not raw_text:
        return ""
    unescaped = html.unescape(raw_text)
    soup = BeautifulSoup(unescaped, "html.parser")
    text = soup.get_text(separator=" ")
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _strip_publisher_suffix(text: str, publisher: str = "") -> str:
    """Hilangkan akhiran nama media/penerbit yang sering menempel di feed RSS."""
    cleaned = text.strip()
    if publisher:
        pub = publisher.strip()
        for sep in (" - ", " | ", " "):
            suffix = f"{sep}{pub}"
            if cleaned.lower().endswith(suffix.lower()) and len(cleaned) > len(suffix) + 8:
                cleaned = cleaned[: -len(suffix)].strip()
                break
    return cleaned


def detect_language(text: str) -> str:
    """Deteksi cepat apakah teks dominan berbahasa Indonesia ('id') atau Inggris ('en')."""
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    id_hits = len(tokens & ID_MARKERS)
    en_hits = len(tokens & EN_MARKERS)
    if id_hits > en_hits:
        return "id"
    if en_hits > id_hits:
        return "en"
    return "id" if id_hits > 0 else "en"


def preprocess_event_text(title: str, summary: str, publisher: str = "") -> Tuple[str, str]:
    """Gabungkan judul dan ringkasan, bersihkan, serta tentukan bahasanya."""
    clean_title = _strip_publisher_suffix(clean_text(title), publisher)
    clean_summary = _strip_publisher_suffix(clean_text(summary), publisher)
    if clean_summary and clean_summary.lower() != clean_title.lower():
        # Hindari duplikasi judul yang sering muncul di RSS feed
        if clean_summary.lower().startswith(clean_title.lower()):
            combined = clean_summary
        elif clean_title.lower().startswith(clean_summary.lower()):
            combined = clean_title
        else:
            combined = f"{clean_title}. {clean_summary}"
    else:
        combined = clean_title
    lang = detect_language(combined)
    return combined[:1000], lang
