"""Проверки каталога Oxford 3000/5000."""

from __future__ import annotations

from pathlib import Path

import pytest

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.errors import CatalogError
from anki_deck_builder.http_client import FetchResult
from anki_deck_builder.word_catalog import (
    download_catalog,
    parse_catalog_html,
    select_catalog_range,
)
from tests.helpers import fixture_text


class FailingFetcher:
    """Загрузчик, имитирующий недоступный Oxford."""

    def fetch_bytes(self, url: str) -> FetchResult:
        """Всегда падает."""
        raise CatalogError(f"Oxford недоступен: {url}")


class StaticFetcher:
    """Загрузчик, возвращающий заданный HTML."""

    def __init__(self, html: str) -> None:
        self.html = html

    def fetch_bytes(self, url: str) -> FetchResult:
        """Вернуть HTML без сетевого запроса."""
        return FetchResult(content=self.html.encode("utf-8"), final_url=url)


def test_parses_oxford_5000_catalog_fields() -> None:
    """Парсер сохраняет обязательные поля каталога."""
    catalog = parse_catalog_html(fixture_text("wordlist.html"))

    assert catalog.metadata.entry_count == 11
    assert catalog.metadata.cefr_counts["A1"] == 10
    assert catalog.metadata.cefr_counts["C1"] == 1
    assert catalog.entries[0].word == "a"
    assert catalog.entries[0].part_of_speech == "indefinite article"
    assert catalog.entries[0].list_name == "Oxford 3000"
    assert catalog.entries[-1].list_name == "Oxford 5000"
    assert catalog.entries[0].entry_url.startswith(
        "https://www.oxfordlearnersdictionaries.com/definition/english/",
    )


def test_range_is_one_based_inclusive_after_filtering_and_stable_shuffle() -> None:
    """Диапазон применяется после фильтрации и стабильного перемешивания."""
    catalog = parse_catalog_html(fixture_text("wordlist.html"))

    selected = select_catalog_range(
        catalog,
        cefr_levels=("A1",),
        range_start=1,
        range_end=10,
    )

    assert len(selected) == 10
    assert {entry.word for entry in selected} == {
        "a",
        "about",
        "above",
        "act",
        "activity",
        "actor",
        "adult",
        "advice",
        "afraid",
        "again",
    }
    selected_words = tuple(entry.word for entry in selected)
    assert selected_words != tuple(sorted(selected_words))
    assert selected == select_catalog_range(
        catalog,
        cefr_levels=("A1",),
        range_start=1,
        range_end=10,
        shuffle_seed=42,
    )
    assert selected != select_catalog_range(
        catalog,
        cefr_levels=("A1",),
        range_start=1,
        range_end=10,
        shuffle_seed=43,
    )
    assert {entry.cefr for entry in selected} == {"A1"}


def test_range_outside_filtered_catalog_fails_fast() -> None:
    """Неверный диапазон не обрезается молча."""
    catalog = parse_catalog_html(fixture_text("wordlist.html"))

    with pytest.raises(CatalogError, match="выходит за число записей"):
        select_catalog_range(catalog, cefr_levels=("C1",), range_start=1, range_end=2)


def test_failed_catalog_update_keeps_existing_cache(tmp_path: Path) -> None:
    """При сбое обновления старый каталог не перезаписывается."""
    cache = LocalCache(tmp_path)
    original = parse_catalog_html(fixture_text("wordlist.html"))
    cache.save_catalog(original)

    with pytest.raises(CatalogError, match="Oxford недоступен"):
        download_catalog(cache, FailingFetcher(), force=True)

    assert cache.load_catalog().metadata.source_hash == original.metadata.source_hash


def test_partial_catalog_download_is_rejected(tmp_path: Path) -> None:
    """Скачанный неполный каталог не сохраняется как полный Oxford 5000."""
    cache = LocalCache(tmp_path)

    with pytest.raises(CatalogError, match="выглядит неполным"):
        download_catalog(cache, StaticFetcher(fixture_text("wordlist.html")), force=True)

    assert not cache.has_catalog()
