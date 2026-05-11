"""Загрузка и фильтрация каталога Oxford 3000/5000."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any, cast

from bs4 import BeautifulSoup
from bs4.element import Tag

from anki_deck_builder.cache import LocalCache, stable_hash
from anki_deck_builder.errors import CatalogError
from anki_deck_builder.http_client import Fetcher
from anki_deck_builder.models import (
    CEFR_DUE_BLOCK_SIZE,
    CEFR_ORDER,
    DEFAULT_SHUFFLE_SEED,
    OXFORD_WORDLIST_URL,
    Catalog,
    CatalogEntry,
    CatalogMetadata,
)
from anki_deck_builder.ordering import stable_shuffle
from anki_deck_builder.url_utils import canonicalize_entry_url

MIN_FULL_CATALOG_ENTRIES = 5_000


def _tag_text(tag: Tag | None) -> str:
    """Вернуть очищенный текст тега."""
    if tag is None:
        return ""
    return tag.get_text(" ", strip=True)


def parse_catalog_html(html: str, *, source_url: str = OXFORD_WORDLIST_URL) -> Catalog:
    """Разобрать официальный HTML списка Oxford 3000/5000."""
    soup = BeautifulSoup(html, "html.parser")
    entries: list[CatalogEntry] = []
    seen: set[tuple[str, str, str]] = set()

    for item in soup.select("li[data-hw][data-ox5000]"):
        if not isinstance(item, Tag):
            continue
        data = cast("dict[str, Any]", item.attrs)
        word = str(data.get("data-hw", "")).strip()
        cefr = str(data.get("data-ox5000", "")).strip().upper()
        link = item.find("a", href=True)
        pos = _tag_text(item.find("span", class_="pos")).lower()

        if not word or not cefr or not isinstance(link, Tag) or not pos:
            continue
        if cefr not in CEFR_ORDER:
            continue

        entry_url = canonicalize_entry_url(str(link["href"]))
        list_name = "Oxford 3000" if data.get("data-ox3000") else "Oxford 5000"
        key = (word.casefold(), pos, entry_url)
        if key in seen:
            continue
        seen.add(key)
        entries.append(
            CatalogEntry(
                word=word,
                part_of_speech=pos,
                cefr=cefr,
                list_name=list_name,
                entry_url=entry_url,
            ),
        )

    if not entries:
        raise CatalogError("Не удалось найти записи Oxford 5000 в HTML каталога")

    counts = Counter(entry.cefr for entry in entries)
    metadata = CatalogMetadata(
        downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source_url=source_url,
        source_hash=stable_hash(html),
        entry_count=len(entries),
        cefr_counts={level: counts.get(level, 0) for level in CEFR_ORDER},
    )
    return Catalog(entries=tuple(entries), metadata=metadata)


def download_catalog(cache: LocalCache, fetcher: Fetcher, *, force: bool = False) -> Catalog:
    """Загрузить каталог или вернуть локальный, если обновление не требуется."""
    if cache.has_catalog() and not force:
        return cache.load_catalog()

    result = fetcher.fetch_bytes(OXFORD_WORDLIST_URL)
    html = result.content.decode("utf-8", errors="replace")
    catalog = parse_catalog_html(html, source_url=result.final_url)
    validate_full_catalog(catalog)
    cache.save_catalog(catalog)
    return catalog


def validate_full_catalog(catalog: Catalog) -> None:
    """Проверить, что скачанная страница похожа на полный Oxford 5000."""
    if catalog.metadata.entry_count != len(catalog.entries):
        raise CatalogError("Метаданные каталога не совпадают с числом записей")
    if len(catalog.entries) < MIN_FULL_CATALOG_ENTRIES:
        raise CatalogError(
            f"Скачанный каталог Oxford выглядит неполным: "
            f"{len(catalog.entries)} < {MIN_FULL_CATALOG_ENTRIES}",
        )
    missing_levels = [
        level for level in CEFR_ORDER if catalog.metadata.cefr_counts.get(level, 0) == 0
    ]
    if missing_levels:
        raise CatalogError(f"В каталоге Oxford нет уровней CEFR: {', '.join(missing_levels)}")


def sort_entries(entries: tuple[CatalogEntry, ...]) -> tuple[CatalogEntry, ...]:
    """Отсортировать записи по CEFR, слову, части речи и URL."""
    order = {level: index for index, level in enumerate(CEFR_ORDER)}
    return tuple(
        sorted(
            entries,
            key=lambda entry: (
                order[entry.cefr],
                entry.word.casefold(),
                entry.part_of_speech,
                entry.entry_url,
            ),
        ),
    )


def learning_order_entries(
    entries: tuple[CatalogEntry, ...],
    *,
    seed: int,
) -> tuple[CatalogEntry, ...]:
    """Вернуть CEFR-блоки со стабильным перемешиванием внутри каждого уровня."""
    ordered: list[CatalogEntry] = []
    for level in CEFR_ORDER:
        level_entries = tuple(entry for entry in entries if entry.cefr == level)
        stable_level_entries = tuple(
            sorted(
                level_entries,
                key=lambda entry: (
                    entry.word.casefold(),
                    entry.part_of_speech,
                    entry.entry_url,
                ),
            ),
        )
        ordered.extend(
            stable_shuffle(stable_level_entries, seed=seed, namespace=f"catalog:{level}"),
        )
    return tuple(ordered)


def catalog_identity(entry: CatalogEntry) -> str:
    """Вернуть устойчивую идентичность записи для порядка и дублей."""
    return f"{entry.word.strip().casefold()} | {entry.part_of_speech.strip().casefold()}"


def card_due_positions_by_identity(
    entries: tuple[CatalogEntry, ...],
    *,
    seed: int,
) -> dict[str, tuple[int, int]]:
    """Назначить карточкам CEFR-блоки по 10 000 позиций со shuffle внутри уровня."""
    result: dict[str, tuple[int, int]] = {}
    for level_index, level in enumerate(CEFR_ORDER):
        level_entries = tuple(entry for entry in entries if entry.cefr == level)
        stable_level_entries = tuple(
            sorted(
                level_entries,
                key=lambda entry: (
                    entry.word.casefold(),
                    entry.part_of_speech,
                    entry.entry_url,
                ),
            ),
        )
        card_keys = tuple(
            (catalog_identity(entry), card_index)
            for entry in stable_level_entries
            for card_index in range(2)
        )
        shuffled_card_keys = stable_shuffle(card_keys, seed=seed, namespace=f"due:{level}")
        positions_by_key = {
            card_key: level_index * CEFR_DUE_BLOCK_SIZE + position
            for position, card_key in enumerate(shuffled_card_keys, start=1)
        }
        for entry in stable_level_entries:
            identity = catalog_identity(entry)
            result[identity] = (
                positions_by_key[(identity, 0)],
                positions_by_key[(identity, 1)],
            )
    return result


def select_catalog_range(
    catalog: Catalog,
    *,
    cefr_levels: tuple[str, ...],
    range_start: int,
    range_end: int,
    shuffle_seed: int = DEFAULT_SHUFFLE_SEED,
) -> tuple[CatalogEntry, ...]:
    """Выбрать 1-based диапазон после CEFR-фильтра и стабильного перемешивания."""
    invalid_levels = sorted(set(cefr_levels) - set(CEFR_ORDER))
    if invalid_levels:
        raise CatalogError(f"Неизвестные уровни CEFR: {', '.join(invalid_levels)}")
    if range_start < 1:
        raise CatalogError("Начало диапазона должно быть не меньше 1")
    if range_end < range_start:
        raise CatalogError("Конец диапазона должен быть не меньше начала")

    filtered = tuple(entry for entry in catalog.entries if entry.cefr in cefr_levels)
    sorted_entries = learning_order_entries(filtered, seed=shuffle_seed)
    if range_end > len(sorted_entries):
        raise CatalogError(
            f"Диапазон 1-{range_end} выходит за число записей после фильтрации: "
            f"{len(sorted_entries)}",
        )
    return sorted_entries[range_start - 1 : range_end]
