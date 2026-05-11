"""Локальный атомарный кэш каталога, HTML, аудио и нормализованных записей."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from anki_deck_builder.errors import CacheError
from anki_deck_builder.models import (
    PARSER_VERSION,
    Catalog,
    CatalogEntry,
    CatalogMetadata,
    NormalizedEntry,
    Sense,
    SenseExample,
)

DEFAULT_CACHE_DIR = Path(".cache/anki-deck-builder")
CACHE_DIR_ENV = "ANKI_DECK_BUILDER_CACHE_DIR"


def stable_hash(value: str | bytes) -> str:
    """Вернуть устойчивый SHA-256 для строки или байтов."""
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    """Атомарно записать файл в целевой каталог."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp_path = Path(file.name)
        file.write(data)
        file.flush()
    temp_path.replace(path)


class LocalCache:
    """Файловый кэш проекта в `.cache/anki-deck-builder/`."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(os.environ.get(CACHE_DIR_ENV, DEFAULT_CACHE_DIR))

    @property
    def catalog_path(self) -> Path:
        """Путь к сохраненному каталогу Oxford."""
        return self.root / "catalog" / "catalog.json"

    def has_catalog(self) -> bool:
        """Проверить наличие локального каталога."""
        return self.catalog_path.exists()

    def load_catalog(self) -> Catalog:
        """Прочитать каталог из кэша."""
        try:
            payload = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise CacheError("Каталог Oxford еще не загружен") from error
        except json.JSONDecodeError as error:
            raise CacheError("Файл каталога поврежден") from error

        try:
            metadata_raw = cast("dict[str, Any]", payload["metadata"])
            entries_raw = cast("list[dict[str, str]]", payload["entries"])
            metadata = CatalogMetadata(
                downloaded_at=str(metadata_raw["downloaded_at"]),
                source_url=str(metadata_raw["source_url"]),
                source_hash=str(metadata_raw["source_hash"]),
                entry_count=int(metadata_raw["entry_count"]),
                cefr_counts={
                    str(level): int(count)
                    for level, count in cast("dict[str, int]", metadata_raw["cefr_counts"]).items()
                },
            )
            entries = tuple(CatalogEntry(**entry) for entry in entries_raw)
        except (KeyError, TypeError, ValueError) as error:
            raise CacheError("Файл каталога имеет неверную структуру") from error

        return Catalog(entries=entries, metadata=metadata)

    def save_catalog(self, catalog: Catalog) -> None:
        """Сохранить каталог Oxford атомарно."""
        payload = {
            "metadata": asdict(catalog.metadata),
            "entries": [asdict(entry) for entry in catalog.entries],
        }
        _atomic_write(
            self.catalog_path,
            json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        )

    def html_path(self, canonical_entry_url: str) -> Path:
        """Вернуть путь HTTP-кэша HTML записи."""
        return self.root / "http" / f"{stable_hash(canonical_entry_url)}.html"

    def load_html(self, canonical_entry_url: str) -> str | None:
        """Прочитать HTML из кэша, если он есть."""
        path = self.html_path(canonical_entry_url)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def save_html(self, canonical_entry_url: str, html: str) -> None:
        """Сохранить HTML записи."""
        _atomic_write(self.html_path(canonical_entry_url), html.encode("utf-8"))

    def audio_filename(self, audio_url: str, variant: str) -> str:
        """Построить имя медиафайла Anki по URL и варианту английского."""
        return f"{stable_hash(audio_url)[:20]}_{variant}.mp3"

    def audio_path(self, audio_url: str, variant: str) -> Path:
        """Вернуть путь к аудио в кэше."""
        return self.root / "audio" / self.audio_filename(audio_url, variant)

    def load_audio_path(self, audio_url: str, variant: str) -> Path | None:
        """Вернуть путь к аудио, если файл уже есть."""
        path = self.audio_path(audio_url, variant)
        if not path.exists():
            return None
        if path.stat().st_size == 0:
            raise CacheError(f"Аудиокэш поврежден: пустой файл {path}")
        if path.is_file():
            return path
        raise CacheError(f"Аудиокэш поврежден: ожидался файл {path}")

    def save_audio(self, audio_url: str, variant: str, content: bytes) -> Path:
        """Сохранить аудио атомарно."""
        if not content:
            raise CacheError("Oxford вернул пустой аудиофайл")
        path = self.audio_path(audio_url, variant)
        _atomic_write(path, content)
        return path

    def normalized_path(self, provider_name: str, canonical_entry_url: str) -> Path:
        """Вернуть путь предметного кэша записи."""
        return (
            self.root
            / "entries"
            / provider_name
            / PARSER_VERSION
            / f"{stable_hash(canonical_entry_url)}.json"
        )

    def load_normalized(
        self,
        provider_name: str,
        canonical_entry_url: str,
    ) -> NormalizedEntry | None:
        """Прочитать нормализованную запись, если она есть."""
        path = self.normalized_path(provider_name, canonical_entry_url)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise CacheError(f"Предметный кэш поврежден: {path}") from error

        try:
            senses_raw = cast("list[dict[str, Any]]", payload["senses"])
            senses = tuple(
                Sense(
                    definition=str(sense["definition"]),
                    examples=tuple(
                        SenseExample(
                            text=str(example["text"]),
                            masked_html=str(example["masked_html"]),
                            hidden_word_count=(
                                None
                                if example.get("hidden_word_count") is None
                                else int(example["hidden_word_count"])
                            ),
                        )
                        for example in cast("list[dict[str, Any]]", sense["examples"])
                    ),
                    synonyms=tuple(str(item) for item in sense["synonyms"]),
                )
                for sense in senses_raw
            )
            return NormalizedEntry(
                word=str(payload["word"]),
                part_of_speech=str(payload["part_of_speech"]),
                canonical_entry_url=str(payload["canonical_entry_url"]),
                cefr=str(payload["cefr"]),
                ipa_british=str(payload["ipa_british"]),
                ipa_american=str(payload["ipa_american"]),
                audio_british_url=str(payload["audio_british_url"]),
                audio_american_url=str(payload["audio_american_url"]),
                senses=senses,
                card_due_positions=tuple(
                    int(item) for item in payload.get("card_due_positions", ())
                ),
                source_name=str(payload["source_name"]),
                source_version=str(payload["source_version"]),
            )
        except (KeyError, TypeError) as error:
            raise CacheError(f"Предметный кэш имеет неверную структуру: {path}") from error

    def save_normalized(self, provider_name: str, entry: NormalizedEntry) -> None:
        """Сохранить нормализованную запись."""
        payload = asdict(entry)
        _atomic_write(
            self.normalized_path(provider_name, entry.canonical_entry_url),
            json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        )
