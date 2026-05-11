"""Устойчивые модели данных для V1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

CEFR_ORDER: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1")
OXFORD_WORDLIST_URL = "https://www.oxfordlearnersdictionaries.com/wordlists/oxford3000-5000"
SOURCE_NAME = "Oxford Learner's Dictionaries"
SOURCE_VERSION = "Oxford 5000"
PARSER_VERSION = "oxford-html-v5"
BUILD_VERSION = "anki-deck-builder-0.1.0"
DEFAULT_SHUFFLE_SEED = 42
CEFR_DUE_BLOCK_SIZE = 10_000

EnglishVariant = Literal["british", "american"]


@dataclass(frozen=True)
class CatalogEntry:
    """Одна строка локального каталога Oxford."""

    word: str
    part_of_speech: str
    cefr: str
    list_name: str
    entry_url: str


@dataclass(frozen=True)
class CatalogMetadata:
    """Метаданные загрузки каталога."""

    downloaded_at: str
    source_url: str
    source_hash: str
    entry_count: int
    cefr_counts: dict[str, int]


@dataclass(frozen=True)
class Catalog:
    """Локальный каталог слов и его метаданные."""

    entries: tuple[CatalogEntry, ...]
    metadata: CatalogMetadata


@dataclass(frozen=True)
class RawDictionaryEntry:
    """Сырая HTML-запись Oxford."""

    canonical_entry_url: str
    html: str


@dataclass(frozen=True)
class SenseExample:
    """Пример, привязанный к конкретному значению Oxford."""

    text: str
    masked_html: str
    hidden_word_count: int | None


@dataclass(frozen=True)
class Sense:
    """Одно значение Oxford: определение, примеры и локальные синонимы."""

    definition: str
    examples: tuple[SenseExample, ...]
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class NormalizedEntry:
    """Нормализованная словарная запись для предпросмотра и Anki."""

    word: str
    part_of_speech: str
    canonical_entry_url: str
    cefr: str
    ipa_british: str
    ipa_american: str
    audio_british_url: str
    audio_american_url: str
    senses: tuple[Sense, ...]
    card_due_positions: tuple[int, ...] = ()
    source_name: str = SOURCE_NAME
    source_version: str = SOURCE_VERSION


@dataclass(frozen=True)
class BuildOptions:
    """Настройки будущей колоды."""

    cefr_levels: tuple[str, ...]
    range_start: int
    range_end: int
    max_definitions: int
    include_audio: bool
    english_variant: EnglishVariant
    include_synonyms: bool
    subdeck_name: str
    shuffle_seed: int = DEFAULT_SHUFFLE_SEED
    force_refresh: bool = False


@dataclass(frozen=True)
class PreviewRow:
    """Строка обязательного предпросмотра."""

    word: str
    part_of_speech: str
    cefr: str
    entry_url: str
    definitions_html: str
    examples_masked_html: str
    examples_full_html: str
    selected_audio: str


@dataclass
class CacheStats:
    """Счетчики чтения и записи локального кэша."""

    catalog_hits: int = 0
    catalog_misses: int = 0
    html_hits: int = 0
    html_misses: int = 0
    normalized_hits: int = 0
    normalized_misses: int = 0
    audio_hits: int = 0
    audio_misses: int = 0

    def summary(self) -> str:
        """Вернуть краткую русскую сводку для интерфейса."""
        return (
            f"каталог: {self.catalog_hits}/{self.catalog_misses}, "
            f"HTML: {self.html_hits}/{self.html_misses}, "
            f"записи: {self.normalized_hits}/{self.normalized_misses}, "
            f"аудио: {self.audio_hits}/{self.audio_misses}"
        )


@dataclass(frozen=True)
class BuildResult:
    """Результат загрузки заметок в Anki."""

    root_deck_name: str
    subdeck_name: str
    requested_note_count: int
    created_note_ids: tuple[int, ...]
    skipped_duplicate_count: int
    card_count: int
    media_count: int
    cache_stats: CacheStats = field(default_factory=CacheStats)

    @property
    def created_note_count(self) -> int:
        """Вернуть число реально созданных заметок."""
        return len(self.created_note_ids)
