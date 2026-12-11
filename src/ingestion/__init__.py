"""Modul akuisisi data multi-sumber melalui API publik."""

from src.ingestion.google_news_source import fetch_google_news
from src.ingestion.hackernews_source import fetch_hackernews
from src.ingestion.devto_source import fetch_devto

__all__ = ["fetch_google_news", "fetch_hackernews", "fetch_devto"]
