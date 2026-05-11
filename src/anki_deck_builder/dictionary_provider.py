"""Провайдер Oxford, работающий по `canonical_entry_url` из каталога."""

from __future__ import annotations

from typing import Protocol

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.errors import ProviderError
from anki_deck_builder.http_client import Fetcher
from anki_deck_builder.models import CacheStats, RawDictionaryEntry
from anki_deck_builder.url_utils import canonicalize_entry_url

OXFORD_PROVIDER_NAME = "oxford-learners-html"


class DictionaryProvider(Protocol):
    """Контракт загрузки одной словарной записи."""

    provider_name: str

    def load_entry(
        self,
        canonical_entry_url: str,
        *,
        force_refresh: bool,
        stats: CacheStats,
    ) -> RawDictionaryEntry:
        """Загрузить сырую запись по каноническому URL."""


class OxfordHtmlProvider:
    """HTML-провайдер Oxford Learner's Dictionaries."""

    provider_name = OXFORD_PROVIDER_NAME

    def __init__(self, cache: LocalCache, fetcher: Fetcher) -> None:
        self.cache = cache
        self.fetcher = fetcher

    def load_entry(
        self,
        canonical_entry_url: str,
        *,
        force_refresh: bool,
        stats: CacheStats,
    ) -> RawDictionaryEntry:
        """Вернуть HTML записи из кэша или сети."""
        requested_url = canonicalize_entry_url(canonical_entry_url)
        if not force_refresh:
            cached = self.cache.load_html(requested_url)
            if cached is not None:
                stats.html_hits += 1
                return RawDictionaryEntry(canonical_entry_url=requested_url, html=cached)

        stats.html_misses += 1
        result = self.fetcher.fetch_bytes(requested_url)
        final_url = canonicalize_entry_url(result.final_url)
        if not final_url.startswith("https://www.oxfordlearnersdictionaries.com/definition/"):
            raise ProviderError(f"Oxford перенаправил запись за пределы словаря: {final_url}")
        html = result.content.decode("utf-8", errors="replace")
        if "entryContent" not in html:
            raise ProviderError(f"HTML Oxford не содержит словарную запись: {final_url}")
        self.cache.save_html(requested_url, html)
        return RawDictionaryEntry(canonical_entry_url=requested_url, html=html)
