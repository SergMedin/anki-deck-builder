"""Проверки локального кэша."""

from __future__ import annotations

from pathlib import Path

import pytest

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.errors import CacheError
from anki_deck_builder.models import (
    Catalog,
    CatalogEntry,
    CatalogMetadata,
    NormalizedEntry,
    Sense,
    SenseExample,
)


def _catalog() -> Catalog:
    """Вернуть маленький каталог для кэша."""
    return Catalog(
        entries=(
            CatalogEntry(
                word="about",
                part_of_speech="preposition",
                cefr="A1",
                list_name="Oxford 3000",
                entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/about_1",
            ),
        ),
        metadata=CatalogMetadata(
            downloaded_at="2026-05-11T00:00:00+00:00",
            source_url="https://www.oxfordlearnersdictionaries.com/wordlists/oxford3000-5000",
            source_hash="hash",
            entry_count=1,
            cefr_counts={"A1": 1, "A2": 0, "B1": 0, "B2": 0, "C1": 0},
        ),
    )


def _normalized() -> NormalizedEntry:
    """Вернуть нормализованную запись для кэша."""
    return NormalizedEntry(
        word="about",
        part_of_speech="preposition",
        canonical_entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/about_1",
        cefr="A1",
        ipa_british="/əˈbaʊt/",
        ipa_american="/əˈbaʊt/",
        audio_british_url="https://www.oxfordlearnersdictionaries.com/media/about_gb.mp3",
        audio_american_url="",
        senses=(
            Sense(
                definition="on the subject of somebody/something",
                examples=(
                    SenseExample(
                        text="a book about flowers",
                        masked_html="a book <mark>[...]</mark> flowers",
                        hidden_word_count=1,
                    ),
                ),
                synonyms=(),
            ),
        ),
    )


def test_catalog_roundtrip(tmp_path: Path) -> None:
    """Каталог сохраняется и читается без потери обязательных полей."""
    cache = LocalCache(tmp_path)

    cache.save_catalog(_catalog())
    loaded = cache.load_catalog()

    assert loaded.entries == _catalog().entries
    assert loaded.metadata.entry_count == 1


def test_normalized_roundtrip(tmp_path: Path) -> None:
    """Предметный кэш хранит нормализованную запись по версии парсера."""
    cache = LocalCache(tmp_path)
    entry = _normalized()

    cache.save_normalized("oxford", entry)
    loaded = cache.load_normalized("oxford", entry.canonical_entry_url)

    assert loaded == entry


def test_audio_cache_rejects_empty_files(tmp_path: Path) -> None:
    """Пустой аудиофайл не сохраняется как валидный кэш."""
    cache = LocalCache(tmp_path)
    url = "https://www.oxfordlearnersdictionaries.com/media/about.mp3"

    with pytest.raises(CacheError, match="пустой аудиофайл"):
        cache.save_audio(url, "british", b"")


def test_audio_cache_rejects_existing_empty_file(tmp_path: Path) -> None:
    """Поврежденный пустой аудиофайл не считается промахом кэша."""
    cache = LocalCache(tmp_path)
    url = "https://www.oxfordlearnersdictionaries.com/media/about.mp3"
    path = cache.audio_path(url, "british")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")

    with pytest.raises(CacheError, match="Аудиокэш поврежден"):
        cache.load_audio_path(url, "british")


def test_audio_cache_returns_existing_file(tmp_path: Path) -> None:
    """Аудиокэш возвращает путь к уже скачанному файлу."""
    cache = LocalCache(tmp_path)
    url = "https://www.oxfordlearnersdictionaries.com/media/about.mp3"

    saved = cache.save_audio(url, "british", b"mp3")

    assert cache.load_audio_path(url, "british") == saved
