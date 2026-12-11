"""Modul Analisis Sentimen menggunakan model siap pakai Hugging Face dengan fallback VADER/Lexicon."""

from dataclasses import dataclass
import re
from typing import Dict, List, Optional

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


ID_POSITIVE_WORDS = {
    "tumbuh", "meningkat", "inovasi", "unggul", "sukses", "peluang", "efisien",
    "positif", "mendukung", "maju", "aman", "optimal", "kolaborasi", "solusi",
    "terbaik", "menguat", "rekor", "manfaat", "cepat", "cerdas", "hemat",
    "apresiasi", "dorong", "stabil", "untung", "cuan", "berhasil", "populer",
    "perkuat", "perluas", "luncurkan", "resmi", "optimalkan", "ciptakan", "tepat",
    "bantu", "membantu", "setara", "persiapan", "kerjasama", "kerja", "hebat",
}

ID_NEGATIVE_WORDS = {
    "bocor", "kebocoran", "retas", "peretasan", "serangan", "bahaya", "risiko",
    "ancaman", "turun", "rugi", "kerugian", "gagal", "krisis", "penipuan", "ilegal",
    "blokir", "diblokir", "phishing", "malware", "ransomware", "korban", "masalah",
    "buruk", "khawatir", "lemah", "lambat", "mahal", "phk", "bangkrut", "terancam",
    "miskin", "amarah", "perlawanan", "dituding", "kematian", "wanti", "celah",
    "rentan", "eksploitasi", "judol", "judi", "pinjol", "kejahatan", "sengketa",
    "kehilangan", "kendali", "hancur", "dampak", "terkena", "kena", "awas",
}

EN_NEWS_POSITIVE_WORDS = {
    "growth", "boost", "breakthrough", "improve", "improved", "efficient",
    "success", "successful", "record", "profit", "innovation", "launch",
    "launched", "fast", "faster", "clean", "best", "solve", "solved", "win",
}

EN_NEWS_NEGATIVE_WORDS = {
    "breach", "leak", "leaked", "attack", "hack", "hacked", "ransomware",
    "malware", "phishing", "vulnerability", "exploit", "exploited", "critical",
    "scam", "fraud", "layoff", "layoffs", "poorer", "death", "harm", "lawsuit",
    "sued", "ban", "banned", "loss", "crash", "outage", "warning", "risk",
    "threat", "fail", "failed", "failure", "crisis", "bankrupt", "below",
}


@dataclass
class SentimentResult:
    """Hasil klasifikasi sentimen untuk satu dokumen."""

    label: str       # "positive", "neutral", atau "negative"
    score: float     # -1.0 (sangat negatif) sampai +1.0 (sangat positif)
    confidence: float
    model_used: str


class HybridSentimentAnalyzer:
    """Analisis sentimen berbasis Hugging Face Transformers (DistilBERT Multilingual) + fallback VADER/Lexicon ID."""

    def __init__(
        self,
        hf_model_name: str = "lxyuan/distilbert-base-multilingual-cased-sentiments-student",
        use_hf: bool = True,
    ):
        self.hf_model_name = hf_model_name
        self.use_hf = use_hf
        self._hf_pipeline = None
        self._hf_load_attempted = False
        self._vader = SentimentIntensityAnalyzer()

    def _ensure_hf_pipeline(self) -> Optional[object]:
        if not self.use_hf:
            return None
        if self._hf_load_attempted:
            return self._hf_pipeline
        self._hf_load_attempted = True
        try:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

            try:
                tokenizer = AutoTokenizer.from_pretrained(self.hf_model_name, local_files_only=True)
                model = AutoModelForSequenceClassification.from_pretrained(
                    self.hf_model_name, local_files_only=True
                )
            except Exception:
                tokenizer = AutoTokenizer.from_pretrained(self.hf_model_name)
                model = AutoModelForSequenceClassification.from_pretrained(self.hf_model_name)

            self._hf_pipeline = pipeline(
                "sentiment-analysis",
                model=model,
                tokenizer=tokenizer,
                truncation=True,
                max_length=256,
                top_k=None,
            )
        except Exception as exc:
            print(f"[Sentiment] Hugging Face model tidak dapat dimuat ({exc}); memakai fallback Lexicon+VADER.")
            self._hf_pipeline = None
        return self._hf_pipeline

    @staticmethod
    def _normalize_hf_label(raw_label: str) -> str:
        low = raw_label.lower()
        if "pos" in low or low in {"label_2", "5 stars", "4 stars"}:
            return "positive"
        if "neg" in low or low in {"label_0", "1 star", "2 stars"}:
            return "negative"
        return "neutral"

    @staticmethod
    def _lexicon_adjustment(text: str, language: str) -> float:
        tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
        if language == "id":
            pos_hits = len(tokens & ID_POSITIVE_WORDS)
            neg_hits = len(tokens & ID_NEGATIVE_WORDS)
        else:
            pos_hits = len(tokens & EN_NEWS_POSITIVE_WORDS)
            neg_hits = len(tokens & EN_NEWS_NEGATIVE_WORDS)
        adj = (0.14 * pos_hits) - (0.42 * neg_hits)
        return max(-0.80, min(0.40, adj))

    def _calibrate_hf_scores(self, text: str, language: str, dist: List[Dict]) -> SentimentResult:
        probs = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
        for item in dist:
            norm = self._normalize_hf_label(item["label"])
            probs[norm] = max(probs[norm], float(item["score"]))

        # Model student review cenderung bias positif pada berita netral; koreksi dengan margin & leksikon domain berita
        hf_polarity = probs["positive"] - probs["negative"]
        lex_adj = self._lexicon_adjustment(text, language)
        score = max(-1.0, min(1.0, hf_polarity + lex_adj))

        if score <= -0.10:
            label = "negative"
        elif score >= 0.25 or (score >= 0.14 and probs["positive"] >= 0.56 and lex_adj >= 0):
            label = "positive"
        else:
            label = "neutral"

        conf = max(probs[label], min(0.95, abs(score)))
        return SentimentResult(
            label=label,
            score=round(score, 4),
            confidence=round(conf, 4),
            model_used=f"{self.hf_model_name} (calibrated)",
        )

    def _analyze_lexicon_vader(self, text: str, language: str) -> SentimentResult:
        if language == "id":
            tokens = re.findall(r"[a-zA-Z]+", text.lower())
            pos_hits = sum(1 for t in tokens if t in ID_POSITIVE_WORDS)
            neg_hits = sum(1 for t in tokens if t in ID_NEGATIVE_WORDS)
            if pos_hits > neg_hits:
                score = min(1.0, 0.35 + 0.15 * (pos_hits - neg_hits))
                return SentimentResult("positive", round(score, 4), round(min(0.95, 0.6 + 0.1 * pos_hits), 4), "id-lexicon-fallback")
            if neg_hits > pos_hits:
                score = max(-1.0, -0.35 - 0.15 * (neg_hits - pos_hits))
                return SentimentResult("negative", round(score, 4), round(min(0.95, 0.6 + 0.1 * neg_hits), 4), "id-lexicon-fallback")
            return SentimentResult("neutral", 0.0, 0.65, "id-lexicon-fallback")

        scores = self._vader.polarity_scores(text)
        compound = float(scores["compound"])
        if compound >= 0.05:
            label = "positive"
        elif compound <= -0.05:
            label = "negative"
        else:
            label = "neutral"
        conf = round(max(scores["pos"], scores["neu"], scores["neg"]), 4)
        return SentimentResult(label, round(compound, 4), conf, "vader-fallback")

    def analyze_batch(self, texts: List[str], languages: List[str]) -> List[SentimentResult]:
        """Analisis sentimen secara batch untuk efisiensi throughput."""
        if not texts:
            return []

        pipe = self._ensure_hf_pipeline()
        if pipe is not None:
            try:
                outputs = pipe(texts, batch_size=16)
                results: List[SentimentResult] = []
                for txt, lang, out in zip(texts, languages, outputs):
                    dist = out if isinstance(out, list) else [out]
                    results.append(self._calibrate_hf_scores(txt, lang, dist))
                return results
            except Exception as exc:
                print(f"[Sentiment] Error inferensi Hugging Face ({exc}); beralih ke fallback.")

        return [
            self._analyze_lexicon_vader(txt, lang)
            for txt, lang in zip(texts, languages)
        ]
