"""Проверки Oxford-провайдера."""

from __future__ import annotations

from pathlib import Path

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.dictionary_provider import OxfordHtmlProvider
from anki_deck_builder.http_client import FetchResult
from anki_deck_builder.models import CacheStats


class FakeFetcher:
    """Тестовый HTTP-загрузчик."""

    def __init__(self, html: str) -> None:
        self.html = html
        self.calls = 0

    def fetch_bytes(self, url: str) -> FetchResult:
        """Вернуть HTML Oxford."""
        self.calls += 1
        return FetchResult(content=self.html.encode("utf-8"), final_url=url)


class RedirectFetcher:
    """Тестовый загрузчик с редиректом."""

    def __init__(self, html: str, final_url: str) -> None:
        self.html = html
        self.final_url = final_url
        self.calls = 0

    def fetch_bytes(self, url: str) -> FetchResult:
        """Вернуть HTML с итоговым URL."""
        _ = url
        self.calls += 1
        return FetchResult(content=self.html.encode("utf-8"), final_url=self.final_url)


def test_provider_uses_html_cache(tmp_path: Path) -> None:
    """Повторная загрузка записи не ходит в сеть."""
    html = '<div id="entryContent"><div class="entry"></div></div>'
    fetcher = FakeFetcher(html)
    provider = OxfordHtmlProvider(LocalCache(tmp_path), fetcher)
    stats = CacheStats()
    url = "https://www.oxfordlearnersdictionaries.com/definition/english/about_1"

    first = provider.load_entry(url, force_refresh=False, stats=stats)
    second = provider.load_entry(url, force_refresh=False, stats=stats)

    assert first.html == html
    assert second.html == html
    assert fetcher.calls == 1
    assert stats.html_misses == 1
    assert stats.html_hits == 1


def test_provider_keeps_catalog_url_as_cache_key_after_redirect(tmp_path: Path) -> None:
    """Редирект не ломает повторное чтение HTML по `entry_url` каталога."""
    html = '<div id="entryContent"><div class="entry"></div></div>'
    requested_url = "https://www.oxfordlearnersdictionaries.com/definition/english/about_1"
    final_url = "https://www.oxfordlearnersdictionaries.com/definition/english/about"
    fetcher = RedirectFetcher(html, final_url)
    provider = OxfordHtmlProvider(LocalCache(tmp_path), fetcher)
    stats = CacheStats()

    first = provider.load_entry(requested_url, force_refresh=False, stats=stats)
    second = provider.load_entry(requested_url, force_refresh=False, stats=stats)

    assert first.canonical_entry_url == requested_url
    assert second.canonical_entry_url == requested_url
    assert fetcher.calls == 1
    assert stats.html_misses == 1
    assert stats.html_hits == 1
