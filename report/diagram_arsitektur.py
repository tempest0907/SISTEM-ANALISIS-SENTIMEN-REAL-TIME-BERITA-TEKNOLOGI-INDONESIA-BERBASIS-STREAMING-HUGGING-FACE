"""Generator diagram arsitektur sistem Big Data (PNG resolusi tinggi untuk laporan Bab II)."""

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT_PATH = Path(__file__).resolve().parent / "output" / "arsitektur_sistem.png"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def draw_box(ax, x, y, w, h, title, subtitle, facecolor, edgecolor="#0f3d3e"):
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.005,rounding_size=0.02",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.8,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2,
        y + h * 0.65,
        title,
        ha="center",
        va="center",
        fontsize=10.2,
        fontweight="bold",
        color="#0b2e2f",
        family="DejaVu Sans",
    )
    ax.text(
        x + w / 2,
        y + h * 0.31,
        subtitle,
        ha="center",
        va="center",
        fontsize=8.0,
        color="#1e293b",
        family="DejaVu Sans",
    )


def draw_arrow(ax, x1, y1, x2, y2, label="", label_offset=(0.0, 0.022)):
    arrow = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>",
        mutation_scale=14,
        linewidth=1.7,
        color="#0f766e",
    )
    ax.add_patch(arrow)
    if label:
        mx, my = (x1 + x2) / 2 + label_offset[0], (y1 + y2) / 2 + label_offset[1]
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=8.0,
            color="#0f766e",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.9),
        )


def build_diagram(save_path: Path = OUT_PATH) -> Path:
    fig, ax = plt.subplots(figsize=(14.5, 6.8), dpi=220)
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.0)
    ax.axis("off")

    ax.text(
        0.5,
        0.94,
        "Arsitektur Sistem Akuisisi & Analisis Sentimen Big Data Real-Time",
        ha="center",
        va="center",
        fontsize=14,
        fontweight="bold",
        color="#0b2e2f",
    )
    ax.text(
        0.5,
        0.89,
        "Alur End-to-End: Multi-Source API -> Producer & Data Lake -> Streaming Broker -> AI Consumer -> Data Warehouse -> Visualisasi",
        ha="center",
        va="center",
        fontsize=9.5,
        color="#475569",
    )

    # Layer 1: Sumber Data (x=0.02..0.17)
    draw_box(ax, 0.02, 0.65, 0.15, 0.15, "Google News RSS", "Berita Indonesia\n(AI, Fintech, Siber)", "#e0f2fe")
    draw_box(ax, 0.02, 0.44, 0.15, 0.15, "Hacker News API", "Diskusi Tech Global\n(Firebase REST JSON)", "#e0f2fe")
    draw_box(ax, 0.02, 0.23, 0.15, 0.15, "Dev.to REST API", "Artikel Developer\n& Engagement Score", "#e0f2fe")

    # Layer 2: Listener / Producer + Raw Data Lake (x=0.22..0.37)
    draw_box(
        ax,
        0.22,
        0.43,
        0.155,
        0.17,
        "Listener / Producer",
        "Normalisasi NewsEvent\n& Deduplikasi SHA-256",
        "#ccfbf1",
    )
    draw_box(
        ax,
        0.22,
        0.15,
        0.155,
        0.16,
        "Raw Data Lake",
        "Partisi JSONL\n(source/date)",
        "#fef3c7",
    )

    # Layer 3: Streaming Broker (x=0.435..0.59)
    draw_box(
        ax,
        0.435,
        0.43,
        0.155,
        0.17,
        "Streaming Broker",
        "Topic: raw_news_events\n(Local WAL / Kafka)",
        "#d1fae5",
    )

    # Layer 4: Consumer + AI Processing (x=0.65..0.805)
    draw_box(
        ax,
        0.65,
        0.43,
        0.155,
        0.17,
        "Consumer & NLP AI",
        "Preprocessing + Hugging Face\nDistilBERT & TF-IDF",
        "#ede9fe",
    )

    # Layer 5: Analytical Storage & Visualisasi (x=0.86..0.985)
    draw_box(
        ax,
        0.86,
        0.58,
        0.125,
        0.18,
        "Data Warehouse",
        "SQLite / MariaDB\n& CSV Power BI",
        "#fef3c7",
    )
    draw_box(
        ax,
        0.86,
        0.23,
        0.125,
        0.19,
        "Dashboard BI",
        "Streamlit + Plotly\n& Microsoft Power BI",
        "#fce7f3",
    )

    # Arrows with clean padding
    draw_arrow(ax, 0.178, 0.72, 0.212, 0.55)
    draw_arrow(ax, 0.178, 0.515, 0.212, 0.515)
    draw_arrow(ax, 0.178, 0.30, 0.212, 0.47)

    draw_arrow(ax, 0.2975, 0.422, 0.2975, 0.318, "Raw", label_offset=(0.032, 0.0))
    draw_arrow(ax, 0.383, 0.515, 0.427, 0.515, "Publish", label_offset=(0.0, 0.03))
    draw_arrow(ax, 0.598, 0.515, 0.642, 0.515, "Consume", label_offset=(0.0, 0.03))
    draw_arrow(ax, 0.813, 0.54, 0.852, 0.65, "Store", label_offset=(-0.015, 0.03))
    draw_arrow(ax, 0.9225, 0.572, 0.9225, 0.428, "Query", label_offset=(0.036, 0.0))

    # Legend / footer
    ax.text(
        0.5,
        0.06,
        "Catatan: Model AI siap pakai menggunakan Hugging Face (lxyuan/distilbert-base-multilingual-cased-sentiments-student) dengan fallback VADER/Lexicon.",
        ha="center",
        va="center",
        fontsize=8.2,
        style="italic",
        color="#475569",
    )

    plt.tight_layout()
    fig.savefig(save_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return save_path


if __name__ == "__main__":
    out = build_diagram()
    print(f"Diagram disimpan ke: {out}")
