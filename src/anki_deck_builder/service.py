"""Сценарии V1 поверх независимых компонентов."""

from __future__ import annotations

from dataclasses import replace

from anki_deck_builder.anki_connect import AnkiClient, upload_entries_to_anki
from anki_deck_builder.cache import LocalCache
from anki_deck_builder.dictionary_provider import OXFORD_PROVIDER_NAME, OxfordHtmlProvider
from anki_deck_builder.http_client import Fetcher, RequestsFetcher
from anki_deck_builder.models import (
    BuildOptions,
    BuildResult,
    CacheStats,
    Catalog,
    NormalizedEntry,
    PreviewRow,
)
from anki_deck_builder.normalizer import OxfordHtmlNormalizer
from anki_deck_builder.preview import build_preview_rows
from anki_deck_builder.url_utils import canonicalize_entry_url
from anki_deck_builder.word_catalog import (
    card_due_positions_by_identity,
    catalog_identity,
    download_catalog,
    select_catalog_range,
)


class DeckBuildService:
    """Координатор каталога, провайдера, кэша, предпросмотра и AnkiConnect."""

    def __init__(
        self,
        *,
        cache: LocalCache | None = None,
        fetcher: Fetcher | None = None,
        anki_client: AnkiClient | None = None,
    ) -> None:
        self.cache = cache or LocalCache()
        self.fetcher = fetcher or RequestsFetcher()
        self.provider = OxfordHtmlProvider(self.cache, self.fetcher)
        self.normalizer = OxfordHtmlNormalizer()
        self.anki_client = anki_client

    def load_catalog(self, stats: CacheStats | None = None) -> Catalog:
        """Загрузить каталог из локального кэша."""
        cache_stats = stats or CacheStats()
        cache_stats.catalog_hits += 1
        return self.cache.load_catalog()

    def update_catalog(self, *, force: bool, stats: CacheStats | None = None) -> Catalog:
        """Загрузить или обновить каталог Oxford."""
        cache_stats = stats or CacheStats()
        if self.cache.has_catalog() and not force:
            cache_stats.catalog_hits += 1
        else:
            cache_stats.catalog_misses += 1
        return download_catalog(self.cache, self.fetcher, force=force)

    def selected_entries(
        self,
        catalog: Catalog,
        options: BuildOptions,
    ) -> tuple[NormalizedEntry, ...]:
        """Вернуть нормализованные записи для настроек сборки."""
        stats = CacheStats()
        return self._normalized_entries(catalog, options, stats)

    def preview(
        self,
        catalog: Catalog,
        options: BuildOptions,
    ) -> tuple[tuple[PreviewRow, ...], CacheStats]:
        """Построить обязательный предпросмотр."""
        stats = CacheStats()
        entries = self._normalized_entries(catalog, options, stats)
        return build_preview_rows(entries, options), stats

    def build(self, catalog: Catalog, options: BuildOptions) -> BuildResult:
        """Загрузить заметки в Anki по настройкам пользователя."""
        stats = CacheStats()
        entries = self._normalized_entries(catalog, options, stats)
        return upload_entries_to_anki(
            entries,
            options,
            cache=self.cache,
            fetcher=self.fetcher,
            client=self.anki_client,
            stats=stats,
        )

    def _normalized_entries(
        self,
        catalog: Catalog,
        options: BuildOptions,
        stats: CacheStats,
    ) -> tuple[NormalizedEntry, ...]:
        """Подготовить нормализованные записи с предметным кэшем."""
        selected = select_catalog_range(
            catalog,
            cefr_levels=options.cefr_levels,
            range_start=options.range_start,
            range_end=options.range_end,
            shuffle_seed=options.shuffle_seed,
        )
        ordered_pool = tuple(
            entry for entry in catalog.entries if entry.cefr in options.cefr_levels
        )
        card_due_positions = card_due_positions_by_identity(
            ordered_pool,
            seed=options.shuffle_seed,
        )
        result: list[NormalizedEntry] = []
        for catalog_entry in selected:
            canonical_url = canonicalize_entry_url(catalog_entry.entry_url)
            cached = None
            if not options.force_refresh:
                cached = self.cache.load_normalized(OXFORD_PROVIDER_NAME, canonical_url)
            if cached is not None:
                stats.normalized_hits += 1
                result.append(
                    replace(
                        cached,
                        card_due_positions=card_due_positions[catalog_identity(catalog_entry)],
                    ),
                )
                continue

            stats.normalized_misses += 1
            raw = self.provider.load_entry(
                canonical_url,
                force_refresh=options.force_refresh,
                stats=stats,
            )
            normalized = self.normalizer.normalize(raw, catalog_entry)
            self.cache.save_normalized(OXFORD_PROVIDER_NAME, normalized)
            result.append(
                replace(
                    normalized,
                    card_due_positions=card_due_positions[catalog_identity(catalog_entry)],
                ),
            )
        return tuple(result)
