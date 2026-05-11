"""Проверки сервисного сценария без живого Oxford."""

from __future__ import annotations

from pathlib import Path

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.http_client import FetchResult
from anki_deck_builder.models import BuildOptions, Catalog, CatalogEntry, CatalogMetadata
from anki_deck_builder.service import DeckBuildService


class FakeFetcher:
    """Тестовый загрузчик с подсчетом обращений."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def fetch_bytes(self, url: str) -> FetchResult:
        """Вернуть HTML из словаря."""
        self.calls.append(url)
        final_url = url
        if "redirect" in url:
            final_url = url.replace("redirect", "final")
        return FetchResult(content=self.pages[url].encode("utf-8"), final_url=final_url)


def _entry_html(word: str) -> str:
    """Собрать минимальный HTML Oxford для слова."""
    return f"""
<!doctype html>
<div id="entryContent">
  <div class="entry">
    <div class="top-container">
      <div class="top-g">
        <div class="webtop">
          <h1 class="headword">{word}</h1>
          <span class="pos">noun</span>
          <div class="phons_br">
            <div class="pron-uk" data-src-mp3="/media/english/uk_pron/{word}.mp3"></div>
            <span class="phon">/{word}/</span>
          </div>
          <div class="phons_n_am">
            <div class="pron-us" data-src-mp3="/media/english/us_pron/{word}.mp3"></div>
            <span class="phon">/{word}-us/</span>
          </div>
        </div>
      </div>
    </div>
    <ol class="senses_multiple">
      <li class="sense">
        <span class="def">definition of {word}</span>
        <ul class="examples">
          <li><span class="x">Use <span class="cl">{word}</span> today.</span></li>
        </ul>
      </li>
    </ol>
  </div>
</div>
"""


def _catalog() -> Catalog:
    """Вернуть каталог из пяти A1-записей."""
    entries = tuple(
        CatalogEntry(
            word=f"word{index}",
            part_of_speech="noun",
            cefr="A1",
            list_name="Oxford 3000",
            entry_url=(
                f"https://www.oxfordlearnersdictionaries.com/definition/english/word{index}"
            ),
        )
        for index in range(1, 6)
    )
    return Catalog(
        entries=entries,
        metadata=CatalogMetadata(
            downloaded_at="2026-05-11T00:00:00+00:00",
            source_url="fixture",
            source_hash="hash",
            entry_count=len(entries),
            cefr_counts={"A1": len(entries), "A2": 0, "B1": 0, "B2": 0, "C1": 0},
        ),
    )


def _options() -> BuildOptions:
    """Вернуть настройки предпросмотра на пять заметок."""
    return BuildOptions(
        cefr_levels=("A1",),
        range_start=1,
        range_end=5,
        max_definitions=1,
        max_examples=1,
        include_audio=True,
        english_variant="american",
        include_synonyms=False,
        subdeck_name="Smoke",
    )


def test_preview_reuses_normalized_cache(tmp_path: Path) -> None:
    """Повторный предпросмотр берет нормализованные записи из кэша."""
    catalog = _catalog()
    pages = {entry.entry_url: _entry_html(entry.word) for entry in catalog.entries}
    fetcher = FakeFetcher(pages)
    service = DeckBuildService(cache=LocalCache(tmp_path), fetcher=fetcher)

    rows, first_stats = service.preview(catalog, _options())
    _, second_stats = service.preview(catalog, _options())

    assert len(rows) == 5
    assert first_stats.normalized_misses == 5
    assert first_stats.html_misses == 5
    assert second_stats.normalized_hits == 5
    assert len(fetcher.calls) == 5


def test_preview_reuses_normalized_cache_after_entry_redirect(tmp_path: Path) -> None:
    """Редирект записи не меняет ключ предметного кэша каталога."""
    entry = CatalogEntry(
        word="redirect",
        part_of_speech="noun",
        cefr="A1",
        list_name="Oxford 3000",
        entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/redirect",
    )
    catalog = Catalog(
        entries=(entry, entry, entry, entry, entry),
        metadata=CatalogMetadata(
            downloaded_at="2026-05-11T00:00:00+00:00",
            source_url="fixture",
            source_hash="hash",
            entry_count=5,
            cefr_counts={"A1": 5, "A2": 0, "B1": 0, "B2": 0, "C1": 0},
        ),
    )
    fetcher = FakeFetcher({entry.entry_url: _entry_html("redirect")})
    service = DeckBuildService(cache=LocalCache(tmp_path), fetcher=fetcher)

    service.preview(catalog, _options())
    _, second_stats = service.preview(catalog, _options())

    assert second_stats.normalized_hits == 5
    assert len(fetcher.calls) == 1
