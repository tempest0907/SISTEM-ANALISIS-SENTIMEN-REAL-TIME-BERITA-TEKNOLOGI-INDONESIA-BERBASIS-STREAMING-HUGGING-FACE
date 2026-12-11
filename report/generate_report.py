"""Generator Laporan Project Big Data 2026 (DOCX ukuran A4 siap ekspor PDF)."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

from config import settings
from report.diagram_arsitektur import build_diagram
from src.processing.trend_analyzer import compute_topic_alerts, extract_top_keywords
from src.storage import AnalyticsWarehouse
from src.streaming.broker import LocalEventBroker


OUT_DOCX = settings.REPORT_DIR / "Laporan_Project_Big_Data_2026.docx"

TEAM_MEMBERS = [
    ("Nathan Senduk", "250211060100"),
    ("Febrian Sijadi", "250211060057"),
]


def _set_a4_page(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(6)

    # Tambahkan nomor halaman otomatis di footer (kecuali halaman sampul)
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run_label = fp.add_run("Tugas Project Big Data 2026  |  Halaman ")
    run_label.font.name = "Calibri"
    run_label.font.size = Pt(9)
    run_label.font.color.rgb = RGBColor(100, 116, 139)

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r_page = fp.add_run()
    r_page.font.name = "Calibri"
    r_page.font.size = Pt(9)
    r_page.font.color.rgb = RGBColor(100, 116, 139)
    r_page._r.append(fld_begin)
    r_page._r.append(instr)
    r_page._r.append(fld_sep)
    r_page._r.append(fld_end)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Calibri"
        run.font.color.rgb = RGBColor(11, 46, 47)


def _add_styled_title_paragraph(doc: Document, text: str) -> None:
    """Heading non-TOC agar halaman Tautan & Daftar Isi tidak mengotori TOC utama."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(15)
    run.font.color.rgb = RGBColor(11, 46, 47)


def _add_toc_field(doc: Document) -> None:
    """Sisipkan field Daftar Isi otomatis Word (Heading 1-2)."""
    p = doc.add_paragraph()
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "Klik kanan -> Update Field untuk memperbarui Daftar Isi otomatis."
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(placeholder)
    run._r.append(fld_end)


def _add_code_block(doc: Document, code_text: str, font_size: float = 8.2) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.right_indent = Cm(0.2)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.05
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>')
    p._p.get_or_add_pPr().append(shading)
    run = p.add_run(code_text.rstrip())
    run.font.name = "Consolas"
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor(30, 41, 59)


def _add_table(doc: Document, headers, rows) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = str(h)
        for p in hdr_cells[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9.5)
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = str(val)
            for p in cells[i].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9.2)
    doc.add_paragraph()


def _generate_result_charts(df: pd.DataFrame) -> dict:
    charts = {}
    if df.empty:
        return charts

    # Chart 1: Distribusi Sentimen per Topik
    ctab = pd.crosstab(df["topic_category"], df["sentiment_label"])
    for col in ["positive", "neutral", "negative"]:
        if col not in ctab.columns:
            ctab[col] = 0
    ctab = ctab[["positive", "neutral", "negative"]]

    fig, ax = plt.subplots(figsize=(8.2, 4.2), dpi=200)
    ctab.plot(kind="bar", ax=ax, color=["#16a34a", "#64748b", "#dc2626"])
    ax.set_title("Distribusi Sentimen Berdasarkan Kategori Topik")
    ax.set_xlabel("Kategori Topik")
    ax.set_ylabel("Jumlah Artikel")
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    c1 = settings.REPORT_DIR / "chart_sentimen_topik.png"
    fig.savefig(c1, dpi=200)
    plt.close(fig)
    charts["sentimen_topik"] = c1

    # Chart 2: Top Keywords TF-IDF
    kw_df = extract_top_keywords(df["cleaned_text"].tolist(), top_n=10)
    if not kw_df.empty:
        fig, ax = plt.subplots(figsize=(8.0, 4.0), dpi=200)
        kw_sorted = kw_df.sort_values("tfidf_score", ascending=True)
        ax.barh(kw_sorted["keyword"], kw_sorted["tfidf_score"], color="#0f766e")
        ax.set_title("10 Kata Kunci Dominan (Skor TF-IDF)")
        ax.set_xlabel("Rata-rata Skor TF-IDF")
        plt.tight_layout()
        c2 = settings.REPORT_DIR / "chart_keywords_tfidf.png"
        fig.savefig(c2, dpi=200)
        plt.close(fig)
        charts["keywords"] = c2

    # Chart 3: Distribusi Sentimen per Sumber API
    stab = pd.crosstab(df["source"], df["sentiment_label"])
    for col in ["positive", "neutral", "negative"]:
        if col not in stab.columns:
            stab[col] = 0
    stab = stab[["positive", "neutral", "negative"]]

    fig, ax = plt.subplots(figsize=(7.6, 3.8), dpi=200)
    stab.plot(kind="bar", stacked=True, ax=ax, color=["#16a34a", "#64748b", "#dc2626"])
    ax.set_title("Perbandingan Jumlah Artikel & Sentimen per Sumber API")
    ax.set_xlabel("Sumber Data API")
    ax.set_ylabel("Jumlah Artikel")
    plt.xticks(rotation=0)
    plt.tight_layout()
    c3 = settings.REPORT_DIR / "chart_sumber_sentimen.png"
    fig.savefig(c3, dpi=200)
    plt.close(fig)
    charts["sumber_sentimen"] = c3

    return charts


def generate_docx() -> Path:
    diagram_path = build_diagram()
    warehouse = AnalyticsWarehouse(sqlite_path=settings.SQLITE_DB_PATH)
    df = warehouse.load_articles_df()
    runs_df = warehouse.load_runs_df()
    broker_stats = LocalEventBroker(settings.BROKER_DB_PATH).stats(
        settings.KAFKA_TOPIC_RAW, settings.CONSUMER_GROUP_ID
    )
    charts = _generate_result_charts(df)

    doc = Document()
    _set_a4_page(doc)

    # ==================== HALAMAN SAMPUL ====================
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(32)
    r1 = p_top.add_run("LAPORAN TUGAS PROJECT BIG DATA\n")
    r1.bold = True
    r1.font.size = Pt(18)
    r1.font.color.rgb = RGBColor(11, 46, 47)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(24)
    p_title.paragraph_format.space_after = Pt(28)
    rt = p_title.add_run(
        "SISTEM AKUISISI DAN ANALISIS SENTIMEN BERITA SERTA DISKUSI\n"
        "TEKNOLOGI & EKONOMI DIGITAL INDONESIA SECARA REAL-TIME\n"
        "BERBASIS STREAMING PIPELINE DAN HUGGING FACE NLP"
    )
    rt.bold = True
    rt.font.size = Pt(14)
    rt.font.color.rgb = RGBColor(15, 23, 42)

    p_course = doc.add_paragraph()
    p_course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_course.add_run("Mata Kuliah: Big Data\n\n\n").bold = True
    member_lines = "\n".join(
        f"{idx}. {name} — {nim}" for idx, (name, nim) in enumerate(TEAM_MEMBERS, start=1)
    )
    p_course.add_run(
        f"Disusun Oleh:\n"
        f"{member_lines}\n\n\n\n"
        "PROGRAM STUDI TEKNIK INFORMATIKA\n"
        "FAKULTAS TEKNIK — UNIVERSITAS SAM RATULANGI\n"
        "MANADO\n"
        "2026"
    )

    doc.add_page_break()

    # ==================== HALAMAN TAUTAN (WAJIB SESUAI SLIDE 4 & 8) ====================
    _add_styled_title_paragraph(doc, "Tautan Video Presentasi dan Source Code")
    doc.add_paragraph(
        "Sesuai ketentuan pengumpulan Tugas Project Big Data 2026, tautan video presentasi demo "
        "dan repositori source code lengkap dicantumkan pada halaman setelah sampul dan dipastikan "
        "dapat diakses menggunakan akun Google Workspace Universitas Sam Ratulangi (@unsrat.ac.id)."
    )
    _add_table(
        doc,
        ["Komponen", "Tautan (URL)", "Keterangan Akses"],
        [
            [
                "Video Presentasi & Demo Pipeline",
                "[TEMPEL LINK GOOGLE DRIVE / YOUTUBE UNLISTED]",
                "Dapat diakses akun @unsrat.ac.id",
            ],
            [
                "Source Code Lengkap",
                "[TEMPEL LINK GITHUB / GOOGLE DRIVE SOURCE CODE]",
                "Dapat diakses akun @unsrat.ac.id",
            ],
        ],
    )

    # ==================== DAFTAR ISI ====================
    _add_styled_title_paragraph(doc, "Daftar Isi")
    _add_toc_field(doc)

    doc.add_page_break()

    # ==================== BAB I ====================
    _add_heading(doc, "Bab I — Pendahuluan", level=1)
    _add_heading(doc, "1.1 Latar Belakang dan Alasan Pemilihan Topik", level=2)
    doc.add_paragraph(
        "Perkembangan pesat ekosistem teknologi dan ekonomi digital di Indonesia—khususnya pada topik "
        "kecerdasan buatan (Artificial Intelligence), layanan finansial digital (fintech/QRIS), dan isu "
        "keamanan siber—menghasilkan arus informasi berita dan diskusi publik yang terus bertambah setiap jam. "
        "Volume data tekstual tidak terstruktur yang tersebar di berbagai kanal berita maupun forum teknologi "
        "membuat pemantauan opini publik secara manual tidak lagi efektif.\n\n"
        "Oleh karena itu, kelompok memilih topik pembangunan pipeline akuisisi dan analisis sentimen berita "
        "serta diskusi teknologi/ekonomi digital secara real-time. Topik ini dipilih karena merepresentasikan "
        "karakteristik Big Data (Volume, Velocity, Variety, dan Veracity), memanfaatkan API publik terbuka "
        "tanpa hambatan kredensial berbayar, serta dapat dianalisis menggunakan model kecerdasan buatan "
        "siap pakai dari Hugging Face untuk menghasilkan insight visual pada Dashboard Streamlit dan Microsoft Power BI."
    )

    _add_heading(doc, "1.2 Rumusan Masalah", level=2)
    for q in [
        "1. Bagaimana merancang pipeline akuisisi data real-time dari berbagai API publik yang heterogen (berita Indonesia dan diskusi teknologi global) secara terotomatisasi dan bebas duplikasi?",
        "2. Bagaimana menerapkan mekanisme streaming message broker dan penyimpanan berlapis (Data Lake mentah serta Analytical Data Warehouse) untuk menampung data hasil akuisisi?",
        "3. Bagaimana distribusi sentimen publik (positif, netral, negatif) terhadap topik Kecerdasan Buatan, Ekonomi Digital & Fintech, Keamanan Siber, dan Teknologi Global menggunakan model NLP siap pakai?",
        "4. Topik atau kata kunci apa yang paling dominan muncul serta topik mana yang memiliki indikasi lonjakan sentimen negatif tinggi (status Waspada)?",
    ]:
        doc.add_paragraph(q)

    _add_heading(doc, "1.3 Tujuan dan Batasan Pembahasan", level=2)
    doc.add_paragraph(
        "Tujuan project ini adalah membangun sistem Big Data end-to-end mulai dari akuisisi multi-sumber, "
        "penyaluran event melalui streaming broker, penyimpanan di Data Lake dan Data Warehouse, analisis "
        "sentimen otomatis berbasis Hugging Face dan TF-IDF, hingga penyajian visualisasi interaktif pada "
        "Dashboard Streamlit serta file CSV siap olah untuk Microsoft Power BI.\n\n"
        "Batasan pembahasan meliputi: (a) sumber data berasal dari tiga API publik gratis yaitu Google News RSS "
        "Indonesia, Hacker News Firebase API, dan Dev.to REST API; (b) analisis sentimen berfokus pada judul dan "
        "ringkasan artikel berbahasa Indonesia maupun Inggris menggunakan model DistilBERT Multilingual siap pakai "
        "dengan kalibrasi domain berita."
    )

    # ==================== BAB II ====================
    _add_heading(doc, "Bab II — Rancangan Pipeline", level=1)
    _add_heading(doc, "2.1 Arsitektur Sistem End-to-End", level=2)
    doc.add_paragraph(
        "Sistem dirancang mengikuti pola arsitektur streaming modern yang memisahkan tahap produsen data "
        "(Listener/Producer), antrean pesan (Streaming Broker), pemroses analitik (Consumer + AI NLP), "
        "media penyimpanan berlapis (Data Lake & Data Warehouse), serta lapisan visualisasi Dashboard BI."
    )
    if diagram_path.exists():
        doc.add_picture(str(diagram_path), width=Inches(6.2))
        cap = doc.add_paragraph("Gambar 2.1 Rancangan Arsitektur Sistem Akuisisi dan Analisis Sentimen Big Data")
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    _add_heading(doc, "2.2 Proses, Input, dan Output Setiap Komponen", level=2)
    _add_table(
        doc,
        ["Komponen", "Input", "Proses Utama", "Output"],
        [
            [
                "API Ingestion (Google News RSS, HN, Dev.to)",
                "Kata kunci topik & endpoint REST/RSS",
                "Fetch HTTP paralel, parsing XML/JSON, pembersihan akhiran media, normalisasi NewsEvent, hash SHA-256",
                "Daftar objek NewsEvent terstandar",
            ],
            [
                "Raw Data Lake (datalake.py)",
                "Objek NewsEvent mentah",
                "Cek indeks deduplikasi event_id (_seen_ids.txt) & simpan log mentah JSONL berpartisi sumber/tanggal",
                "File JSONL terpartisi + daftar event unik baru",
            ],
            [
                "Streaming Broker (broker.py)",
                "Event unik baru (key + JSON payload)",
                "Partisi konsisten berbasis hash MD5, antrean topic raw_news_events, manajemen offset consumer group",
                "Stream pesan BrokerMessage berurut",
            ],
            [
                "Consumer & AI Processor (preprocessor, sentiment_analyzer, trend_analyzer)",
                "BrokerMessage dari topic",
                "Cleaning HTML & deduplikasi judul RSS, deteksi bahasa ID/EN, inferensi Hugging Face DistilBERT terkalibrasi, TF-IDF",
                "Skor & label sentimen, confidence, topik risiko",
            ],
            [
                "Analytical Data Warehouse (warehouse.py)",
                "Record hasil analisis sentimen",
                "Upsert ke tabel SQLite WAL (opsi MariaDB), pencatatan pipeline_runs, ekspor CSV UTF-8 BOM",
                "Tabel terindeks & CSV siap Power BI",
            ],
            [
                "Dashboard BI (dashboard/app.py & Power BI)",
                "Data Warehouse & CSV ekspor",
                "Agregasi KPI, grafik distribusi, tren harian, perbandingan sumber, TF-IDF, filter interaktif",
                "Visualisasi interaktif & insight kasus",
            ],
        ],
    )

    _add_heading(doc, "2.3 Karakteristik Data dan Pemilihan Metode", level=2)
    doc.add_paragraph(
        "• Volume & Velocity: Berita dan diskusi teknologi bertambah secara berkelanjutan setiap jam; pipeline "
        "mendukung mode batch (--mode once) maupun streaming loop (--mode stream) dengan pelacakan offset consumer.\n"
        "• Variety: Menggabungkan format XML/RSS (Google News Indonesia) dan JSON (Hacker News & Dev.to) lintas bahasa (Indonesia dan Inggris).\n"
        "• Veracity: Deduplikasi deterministik berbasis SHA-256, pembersihan tag HTML, penghapusan duplikasi judul-penerbit RSS, "
        "serta normalisasi tanda baca mencegah pencatatan ganda dan noise pada analisis teks.\n"
        "• Alasan Pemilihan Teknologi: Python dipilih karena ekosistem HTTP, NLP, dan data science yang matang; pola Publish-Subscribe "
        "Broker (mendukung Local WAL Queue sekaligus adapter Apache Kafka) menjaga decoupling antara akuisisi dan pemrosesan AI; "
        "SQLite WAL + opsi MariaDB serta ekspor CSV UTF-8 BOM mempermudah integrasi ke Streamlit maupun Microsoft Power BI."
    )

    _add_heading(doc, "2.4 Kompleksitas Masalah dan Inovasi Project", level=2)
    doc.add_paragraph(
        "Kompleksitas utama meliputi penggabungan 3 API berbeda format (RSS XML, Firebase REST paralel, Dev.to JSON), "
        "pemrosesan teks multibahasa (Indonesia & Inggris), serta mitigasi bias model sentimen pre-trained yang umumnya dilatih "
        "pada ulasan produk terhadap headline berita formal.\n\n"
        "Inovasi sistem ini mencakup: (1) Skema NewsEvent terpadu lintas 3 sumber; (2) Dual-mode Streaming Broker (Local SQLite WAL "
        "berpartisi + adapter Apache Kafka); (3) Kalibrasi probabilitas model Hugging Face DistilBERT Multilingual dengan leksikon "
        "domain berita & keamanan siber; serta (4) Modul deteksi risiko topik otomatis dan ekspor langsung ke Power BI."
    )

    # ==================== BAB III ====================
    _add_heading(doc, "Bab III — Implementasi dan Hasil", level=1)

    # --- 3.1 ---
    _add_heading(doc, "3.1 Tahap Akuisisi Data Multi-Sumber", level=2)
    doc.add_paragraph(
        "Masukan: Daftar kata kunci topik pada config/settings.py (Kecerdasan Buatan, Ekonomi Digital & Fintech, "
        "Keamanan Siber), endpoint Google News RSS Indonesia, Hacker News Firebase API (topstories), dan Dev.to REST API.\n"
        "Langkah: Modul src/ingestion/ melakukan HTTP GET ke Google News RSS, mengambil detail cerita Hacker News secara paralel "
        "memakai ThreadPoolExecutor, serta mengambil artikel Dev.to. Akhiran nama penerbit pada judul Google News dibersihkan, "
        "lalu seluruh item dinormalisasi menjadi objek NewsEvent dengan ID unik SHA-256."
    )
    doc.add_paragraph("Cuplikan Kode Sumber (kode lengkap tersedia pada Lampiran A.1):")
    _add_code_block(
        doc,
        "event_id = make_event_id('google_news_id', link, title)\n"
        "events.append(\n"
        "    NewsEvent(\n"
        "        event_id=event_id,\n"
        "        source='google_news_id',\n"
        "        topic_category=category,\n"
        "        title=title,\n"
        "        url=link,\n"
        "        author_or_publisher=publisher,\n"
        "        published_at=_parse_pub_date(entry.get('published', '')),\n"
        "        acquired_at=utc_now_iso(),\n"
        "    )\n"
        ")",
    )
    if not df.empty:
        src_counts = df["source"].value_counts().to_dict()
        doc.add_paragraph(
            f"Contoh Keluaran & Interpretasi: Dari proses akuisisi multi-sumber yang tersimpan saat ini ({len(df)} item unik), "
            f"komposisi data per sumber tercatat: {src_counts}. Google News RSS menyumbang mayoritas berita lokal berbahasa Indonesia, "
            "sedangkan Hacker News dan Dev.to melengkapi diskusi teknologi global serta metrik engagement (skor dan jumlah komentar)."
        )
    else:
        doc.add_paragraph("Contoh Keluaran & Interpretasi: Jalankan pipeline untuk mengisi statistik sumber akuisisi.")

    # --- 3.2 ---
    _add_heading(doc, "3.2 Tahap Streaming Broker dan Penyimpanan", level=2)
    doc.add_paragraph(
        "Masukan: Daftar objek NewsEvent hasil akuisisi.\n"
        "Langkah: Producer (src/pipeline/producer.py) menyaring event baru melalui RawDataLake.write_events() ke partisi JSONL "
        "(data/raw_lake/source=<sumber>/date=<tanggal>/events.jsonl), lalu mempublikasikannya ke topic raw_news_events pada "
        "Streaming Broker (LocalEventBroker berbasis SQLite WAL atau KafkaStreamBroker). Consumer membaca batch pesan belum "
        "terkomit, menyimpan hasil analisis ke tabel analyzed_articles pada bigdata_analytics.db, dan melakukan commit offset."
    )
    doc.add_paragraph("Cuplikan Kode Sumber (kode lengkap tersedia pada Lampiran A.2 & A.3):")
    _add_code_block(
        doc,
        "new_events = lake.write_events(all_events)\n"
        "for event in new_events:\n"
        "    broker.publish(topic=settings.KAFKA_TOPIC_RAW, key=event.event_id, value=event.to_dict())\n"
        "# ... setelah analisis NLP ...\n"
        "stored_count = warehouse.upsert_articles(records)\n"
        "broker.commit(topic=settings.KAFKA_TOPIC_RAW, group_id=settings.CONSUMER_GROUP_ID, last_offset=last_offset)",
    )
    if not runs_df.empty:
        run_rows = [
            [
                int(r["run_id"]),
                str(r["started_at"])[:19].replace("T", " "),
                r["broker_mode"],
                int(r["acquired_count"]),
                int(r["published_count"]),
                int(r["processed_count"]),
            ]
            for _, r in runs_df.head(5).iterrows()
        ]
        doc.add_paragraph("Contoh Keluaran Nyata (Log Eksekusi Pipeline & Status Broker):")
        _add_table(
            doc,
            ["Run ID", "Waktu Mulai (UTC)", "Mode Broker", "Diakuisisi", "Event Baru ke Broker", "Diproses ke Warehouse"],
            run_rows,
        )
        doc.add_paragraph(
            f"Interpretasi: Pada broker {settings.BROKER_MODE}, total pesan terkirim tercatat {broker_stats.get('total_messages', 0)} "
            f"dengan consumer_lag = {broker_stats.get('consumer_lag', 0)}. Terlihat bahwa pada eksekusi berulang (Run ID berikutnya), "
            "jumlah event baru yang dipublikasikan lebih kecil daripada jumlah yang diakuisisi karena mekanisme deduplikasi SHA-256 pada Data Lake "
            "berhasil menyaring artikel yang sudah pernah tersimpan."
        )

    # --- 3.3 ---
    _add_heading(doc, "3.3 Tahap Prapemrosesan dan Analisis Sentimen AI", level=2)
    doc.add_paragraph(
        "Masukan: Judul, ringkasan HTML mentah, dan nama penerbit dari pesan BrokerMessage.\n"
        "Langkah: Modul preprocessor.py membersihkan tag HTML serta URL (BeautifulSoup + regex), menghilangkan duplikasi "
        "judul-penerbit pada feed Google News RSS, lalu mendeteksi bahasa (id/en). Selanjutnya model siap pakai dari Hugging Face "
        "yaitu 'lxyuan/distilbert-base-multilingual-cased-sentiments-student' (sumber: Hugging Face Hub) dijalankan secara batch "
        "melalui transformers.pipeline('sentiment-analysis', top_k=None) untuk memperoleh probabilitas kelas positive, neutral, dan negative. "
        "Probabilitas tersebut dikalibrasi dengan leksikon domain berita Indonesia/Inggris untuk mengatasi bias positif bawaan model ulasan "
        "terhadap headline berita keamanan siber atau risiko."
    )
    doc.add_paragraph("Cuplikan Kode Sumber (kode lengkap tersedia pada Lampiran A.4):")
    _add_code_block(
        doc,
        "hf_polarity = probs['positive'] - probs['negative']\n"
        "lex_adj = self._lexicon_adjustment(text, language)\n"
        "score = max(-1.0, min(1.0, hf_polarity + lex_adj))\n"
        "if score <= -0.10: label = 'negative'\n"
        "elif score >= 0.25 or (score >= 0.14 and probs['positive'] >= 0.56 and lex_adj >= 0): label = 'positive'\n"
        "else: label = 'neutral'",
    )

    total_n = len(df)
    if total_n > 0:
        sent_counts = df["sentiment_label"].value_counts().to_dict()
        avg_score = df["sentiment_score"].mean()
        lang_counts = df["language"].value_counts().to_dict()
        doc.add_paragraph(
            f"Contoh Keluaran Nyata & Interpretasi: Dari pengujian pipeline terhadap {total_n} artikel unik pada warehouse, "
            f"deteksi bahasa mencatat sebaran {lang_counts}. Hasil klasifikasi sentimen menggunakan model "
            f"'{settings.HF_MODEL_NAME} (calibrated)' menghasilkan sebaran {sent_counts} dengan rata-rata skor sentimen {avg_score:+.3f}. "
            "Tabel berikut memperlihatkan contoh keluaran representatif untuk ketiga kelas sentimen (positif, netral, negatif):"
        )
        # Ambil sampel representatif lintas sentimen agar terlihat variasi kelasnya
        sample_frames = []
        for lbl in ("positive", "neutral", "negative"):
            sub = df[df["sentiment_label"] == lbl].head(2)
            if not sub.empty:
                sample_frames.append(sub)
        sample_df = pd.concat(sample_frames).head(6) if sample_frames else df.head(5)

        sample_rows = []
        for _, r in sample_df.iterrows():
            sample_rows.append([
                r["source"],
                r["topic_category"],
                r["language"],
                str(r["title"])[:62] + ("..." if len(str(r["title"])) > 62 else ""),
                r["sentiment_label"],
                f"{r['sentiment_score']:+.3f}",
            ])
        _add_table(
            doc,
            ["Sumber", "Topik", "Bahasa", "Judul Artikel", "Sentimen", "Skor"],
            sample_rows,
        )

        if "sentimen_topik" in charts:
            doc.add_picture(str(charts["sentimen_topik"]), width=Inches(5.8))
            p_c1 = doc.add_paragraph("Gambar 3.1 Grafik Distribusi Sentimen Berdasarkan Kategori Topik (Data Aktual)")
            p_c1.alignment = WD_ALIGN_PARAGRAPH.CENTER

        if "keywords" in charts:
            doc.add_picture(str(charts["keywords"]), width=Inches(5.8))
            p_c2 = doc.add_paragraph("Gambar 3.2 Grafik 10 Kata Kunci Dominan Berdasarkan Skor TF-IDF")
            p_c2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        doc.add_paragraph(
            "[Catatan: Jalankan pipeline terlebih dahulu sebelum menjalankan generate_report.py agar tabel sampel dan grafik aktual terisi otomatis.]"
        )

    # --- 3.4 ---
    _add_heading(doc, "3.4 Tahap Visualisasi Dashboard & Ekspor Power BI", level=2)
    doc.add_paragraph(
        "Masukan: Tabel analyzed_articles dan pipeline_runs dari SQLite Warehouse serta file sentiment_analytics_powerbi.csv.\n"
        "Langkah: Dashboard Streamlit (dashboard/app.py) memuat data secara langsung, menyediakan filter interaktif (topik, sumber, "
        "bahasa, label sentimen), tombol live-demo akuisisi real-time, grafik interaktif Plotly, tabel peringatan risiko topik, "
        "serta tombol unduh CSV UTF-8 BOM yang dapat dibuka langsung di Microsoft Power BI."
    )
    doc.add_paragraph("Cuplikan Kode Sumber (kode lengkap tersedia pada Lampiran A.5):")
    _add_code_block(
        doc,
        "alert_df = compute_topic_alerts(filtered)\n"
        "st.dataframe(alert_df, use_container_width=True, hide_index=True)\n"
        "warehouse.export_powerbi_csv(settings.EXPORT_DIR / 'sentiment_analytics_powerbi.csv')",
    )
    if total_n > 0:
        pos_pct = (df["sentiment_label"] == "positive").mean() * 100
        neu_pct = (df["sentiment_label"] == "neutral").mean() * 100
        neg_pct = (df["sentiment_label"] == "negative").mean() * 100
        doc.add_paragraph(
            f"Contoh Keluaran & Interpretasi: Ringkasan KPI pada Dashboard saat ini menampilkan {total_n} artikel teranalisis, "
            f"rata-rata skor sentimen {df['sentiment_score'].mean():+.3f}, proporsi positif {pos_pct:.1f}%, netral {neu_pct:.1f}%, "
            f"dan negatif {neg_pct:.1f}%. File ekspor Power BI tersimpan pada data/exports/sentiment_analytics_powerbi.csv dengan "
            "17 kolom terstruktur siap visualisasi lanjutan."
        )
        if "sumber_sentimen" in charts:
            doc.add_picture(str(charts["sumber_sentimen"]), width=Inches(5.6))
            p_c3 = doc.add_paragraph("Gambar 3.3 Perbandingan Jumlah Artikel dan Sentimen per Sumber API")
            p_c3.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ==================== BAB IV ====================
    _add_heading(doc, "Bab IV — Pembahasan", level=1)
    _add_heading(doc, "4.1 Interpretasi Hasil dan Keterkaitan dengan Bab I", level=2)
    if total_n > 0:
        alerts = compute_topic_alerts(df)
        alert_rows = [
            [
                r["topic_category"],
                r["total_artikel"],
                f"{r['rata_skor_sentimen']:+.3f}",
                f"{r['persen_positif']:.1f}%",
                f"{r['persen_negatif']:.1f}%",
                r["status_risiko"],
            ]
            for _, r in alerts.iterrows()
        ]
        _add_table(
            doc,
            ["Topik", "Total Artikel", "Skor Rata-rata", "% Positif", "% Negatif", "Status Risiko"],
            alert_rows,
        )

        kw_top = extract_top_keywords(df["cleaned_text"].tolist(), top_n=5)
        top_kw_str = ", ".join(kw_top["keyword"].tolist()) if not kw_top.empty else "-"
        high_risk = alerts[alerts["status_risiko"] != "Normal"]["topic_category"].tolist()
        high_risk_str = ", ".join(high_risk) if high_risk else "tidak ada topik yang melewati ambang 40%"
        top_pos_row = alerts.sort_values("persen_positif", ascending=False).iloc[0]

        doc.add_paragraph(
            f"Berdasarkan tabel ringkasan di atas, seluruh pertanyaan penelitian pada Bab I terjawab secara empiris:\n"
            f"1. Akuisisi & Deduplikasi: Pipeline berhasil menggabungkan {total_n} item unik dari 3 API berbeda tanpa duplikasi berkat "
            "hashing SHA-256 dan pelacakan _seen_ids.txt.\n"
            f"2. Streaming & Penyimpanan: Seluruh event tersimpan persisten di Raw Data Lake (JSONL berpartisi sumber/tanggal), disalurkan "
            f"melalui Streaming Broker (consumer_lag = {broker_stats.get('consumer_lag', 0)}), dan dirangkum dalam SQLite Data Warehouse.\n"
            f"3. Sebaran Sentimen Lintas Topik: Topik dengan sentimen paling positif adalah '{top_pos_row['topic_category']}' "
            f"({top_pos_row['persen_positif']:.1f}% positif, skor rata-rata {top_pos_row['rata_skor_sentimen']:+.3f}) karena banyak membahas "
            "pertumbuhan transaksi digital, kolaborasi bisnis, dan inovasi teknologi. Sebaliknya, topik berstatus Waspada (sentimen negatif >= 40%) "
            f"adalah {high_risk_str}, yang didominasi pemberitaan serangan siber, kebocoran data, dan kerentanan sistem.\n"
            f"4. Kata Kunci Dominan: Lima kata/frasa dengan skor TF-IDF tertinggi adalah {top_kw_str}, yang merepresentasikan fokus bahasan "
            "transformasi digital Indonesia dan isu keamanan data."
        )
    else:
        doc.add_paragraph("Tafsirkan hasil berdasarkan eksekusi pipeline aktual setelah data diakuisisi.")

    _add_heading(doc, "4.2 Kesesuaian Metode, Tantangan, dan Keterbatasan Hasil", level=2)
    doc.add_paragraph(
        "• Kesesuaian Metode: Pola Producer–Broker–Consumer sangat sesuai untuk data berita yang masuk berkala karena memisahkan proses "
        "pengambilan API jaringan dari proses inferensi model NLP yang lebih berat.\n"
        "• Tantangan & Solusi yang Diterapkan: Model pre-trained Hugging Face (DistilBERT Multilingual) awalnya dilatih pada ulasan produk "
        "sehingga cenderung memberi probabilitas positif pada judul berita faktual atau berita insiden siber. Tantangan ini diatasi dengan "
        "pembersihan akhiran nama media RSS serta kalibrasi skor probabilitas (p_pos - p_neg) dengan leksikon domain berita ID/EN.\n"
        "• Keterbatasan Hasil: (1) Feed RSS hanya menyediakan judul dan ringkasan singkat sehingga konteks paragraf penuh artikel belum "
        "dianalisis; (2) Deteksi bahasa dan kategori pada diskusi Hacker News/Dev.to masih mengandalkan pencocokan kata kunci sehingga beberapa "
        "artikel umum masuk ke kategori 'Teknologi Global'; (3) Ketersediaan data real-time bergantung pada stabilitas jaringan serta rate-limit API eksternal."
    )

    # ==================== BAB V ====================
    _add_heading(doc, "Bab V — Penutup", level=1)
    _add_heading(doc, "5.1 Kesimpulan", level=2)
    doc.add_paragraph(
        "Project ini berhasil membangun pipeline akuisisi, penyimpanan, dan analisis Big Data end-to-end untuk memantau sentimen serta tren "
        "berita teknologi dan ekonomi digital Indonesia secara real-time. Penggabungan tiga API publik gratis (Google News RSS Indonesia, "
        "Hacker News API, Dev.to API), penyimpanan berlapis (Data Lake JSONL dan SQLite Data Warehouse), Streaming Broker berpartisi, serta "
        "analisis sentimen Hugging Face DistilBERT terkalibrasi dan TF-IDF mampu menjawab seluruh rumusan masalah dan mengidentifikasi topik "
        "berisiko tinggi (Keamanan Siber) melalui Dashboard Streamlit serta ekspor Microsoft Power BI."
    )
    _add_heading(doc, "5.2 Saran", level=2)
    doc.add_paragraph(
        "Untuk pengembangan lebih lanjut, sistem dapat ditingkatkan dengan: (1) mengaktifkan cluster Apache Kafka dan MariaDB pada server terpisah "
        "untuk skala throughput yang lebih tinggi; (2) menambahkan ekstraksi isi artikel penuh (article body scraping) agar konteks analisis NLP "
        "lebih kaya; serta (3) menambahkan penjadwalan otomatis (cron/Task Scheduler) untuk pemantauan harian berkelanjutan."
    )

    # ==================== DAFTAR PUSTAKA ====================
    _add_heading(doc, "Daftar Pustaka", level=1)
    refs = [
        "1. Google News RSS Feed Indonesia (Sumber Data Berita): https://news.google.com/rss",
        "2. Hacker News Official Firebase REST API Documentation: https://github.com/HackerNews/API",
        "3. Dev.to / Forem Public REST API Documentation: https://developers.forem.com/api",
        "4. Hugging Face Hub — lxyuan/distilbert-base-multilingual-cased-sentiments-student: https://huggingface.co/lxyuan/distilbert-base-multilingual-cased-sentiments-student",
        "5. Hugging Face Transformers Pipeline Documentation: https://huggingface.co/docs/transformers",
        "6. Hutto, C.J. & Gilbert, E.E. (2014). VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text.",
        "7. Scikit-learn TfidfVectorizer Documentation: https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html",
        "8. Streamlit & Plotly Interactive Visualization Documentation: https://docs.streamlit.io/",
    ]
    for ref in refs:
        doc.add_paragraph(ref)

    # ==================== LAMPIRAN ====================
    doc.add_page_break()
    _add_heading(doc, "Lampiran", level=1)
    _add_heading(doc, "A.0 Cara Menjalankan Pipeline & Pengujian", level=2)
    doc.add_paragraph(
        "Perintah untuk menjalankan seluruh komponen dari direktori utama project:\n"
        "1) Jalankan pengujian offline: python tests/test_pipeline.py\n"
        "2) Jalankan akuisisi & analisis 1 batch: python src/pipeline/run_pipeline.py --mode once\n"
        "3) Jalankan mode streaming (3 siklus, jeda 30 detik): python src/pipeline/run_pipeline.py --mode stream --interval 30 --cycles 3\n"
        "4) Buka Dashboard Streamlit: python -m streamlit run dashboard/app.py\n"
        "5) Buka file CSV di Microsoft Power BI: data/exports/sentiment_analytics_powerbi.csv"
    )

    appendix_groups = [
        (
            "A.1 Kode Sumber Akuisisi Data Multi-Sumber (dirujuk dari Bab 3.1)",
            [
                "config/settings.py",
                "src/ingestion/base.py",
                "src/ingestion/google_news_source.py",
                "src/ingestion/hackernews_source.py",
                "src/ingestion/devto_source.py",
            ],
        ),
        (
            "A.2 Kode Sumber Raw Data Lake & Streaming Broker (dirujuk dari Bab 3.2)",
            [
                "src/storage/datalake.py",
                "src/streaming/broker.py",
            ],
        ),
        (
            "A.3 Kode Sumber Orkestrasi Producer, Consumer & Data Warehouse (dirujuk dari Bab 3.2)",
            [
                "src/storage/warehouse.py",
                "src/pipeline/producer.py",
                "src/pipeline/consumer.py",
                "src/pipeline/run_pipeline.py",
            ],
        ),
        (
            "A.4 Kode Sumber Prapemrosesan, Model Sentimen Hugging Face & TF-IDF (dirujuk dari Bab 3.3)",
            [
                "src/processing/preprocessor.py",
                "src/processing/sentiment_analyzer.py",
                "src/processing/trend_analyzer.py",
            ],
        ),
        (
            "A.5 Kode Sumber Dashboard Visualisasi Interaktif (dirujuk dari Bab 3.4)",
            [
                "dashboard/app.py",
            ],
        ),
    ]

    for section_title, rel_paths in appendix_groups:
        _add_heading(doc, section_title, level=2)
        for rel in rel_paths:
            fpath = ROOT_DIR / rel
            if not fpath.exists():
                continue
            p_name = doc.add_paragraph()
            p_name.paragraph_format.space_before = Pt(6)
            p_name.paragraph_format.space_after = Pt(2)
            r_name = p_name.add_run(f"Berkas: {rel}")
            r_name.bold = True
            r_name.font.size = Pt(9.5)
            _add_code_block(doc, fpath.read_text(encoding="utf-8"), font_size=7.4)

    doc.save(OUT_DOCX)
    return OUT_DOCX


if __name__ == "__main__":
    out_file = generate_docx()
    print(f"Laporan Word berhasil dibuat: {out_file}")
