"""Локальный загрузчик Anki-колод по Oxford 5000.

Основная предметная логика не зависит от Streamlit и работает через сервисный
слой, кэш, парсер Oxford и AnkiConnect.
"""

from anki_deck_builder.models import BuildOptions, Catalog, CatalogEntry, NormalizedEntry
from anki_deck_builder.service import DeckBuildService

__all__ = [
    "BuildOptions",
    "Catalog",
    "CatalogEntry",
    "DeckBuildService",
    "NormalizedEntry",
]
