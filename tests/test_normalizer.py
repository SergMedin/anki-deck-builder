"""Проверки нормализации HTML Oxford."""

from __future__ import annotations

import pytest

from anki_deck_builder.errors import NormalizationError
from anki_deck_builder.models import CatalogEntry, RawDictionaryEntry
from anki_deck_builder.normalizer import OxfordHtmlNormalizer
from tests.helpers import fixture_text


def _catalog_entry() -> CatalogEntry:
    """Вернуть строку каталога для фикстуры `about`."""
    return CatalogEntry(
        word="about",
        part_of_speech="preposition",
        cefr="A1",
        list_name="Oxford 3000",
        entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/about_1",
    )


def test_normalizes_oxford_entry() -> None:
    """Нормализатор извлекает определения, примеры, IPA и аудио."""
    raw = RawDictionaryEntry(
        canonical_entry_url=_catalog_entry().entry_url,
        html=fixture_text("about_1.html"),
    )

    entry = OxfordHtmlNormalizer().normalize(raw, _catalog_entry())

    assert entry.word == "about"
    assert entry.part_of_speech == "preposition"
    assert entry.cefr == "A1"
    assert entry.ipa_british == "/əˈbaʊt/"
    assert entry.ipa_american == "/əˈbaʊt/"
    assert entry.audio_british_url.endswith("about__gb_1.mp3")
    assert entry.audio_american_url.endswith("about__us_1.mp3")
    assert tuple(sense.definition for sense in entry.senses) == (
        "on the subject of somebody/something",
        "used to describe the purpose of something",
    )
    assert tuple(example.text for example in entry.senses[0].examples) == (
        "a book about flowers",
        "Tell me all about it.",
    )
    assert tuple(example.masked_html for example in entry.senses[0].examples) == (
        "<mark>[example hidden]</mark>",
        "Tell me <mark>[...]</mark> it.",
    )
    assert tuple(example.hidden_word_count for example in entry.senses[0].examples) == (None, 2)
    assert entry.senses[0].synonyms == ("concerning",)
    assert entry.senses[1].synonyms == ()


def test_missing_definition_fails_fast() -> None:
    """Отсутствие определения останавливает нормализацию."""
    raw = RawDictionaryEntry(
        canonical_entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/empty",
        html=fixture_text("no_definition.html"),
    )

    with pytest.raises(NormalizationError, match="нет определений"):
        OxfordHtmlNormalizer().normalize(raw, _catalog_entry())


def test_normalizes_distinct_british_and_american_phonetics() -> None:
    """IPA берется из явных British/American блоков Oxford без угадывания."""
    html = """
    <div id="entryContent" class="oald">
      <div class="entry">
        <div class="webtop">
          <h1 class="headword">located</h1>
          <span class="pos">adjective</span>
          <div class="phons_br">
            <div class="sound pron-uk" data-src-mp3="/media/located__gb_3.mp3"></div>
            <span class="phon">/ləʊˈkeɪtɪd/</span>
          </div>
          <div class="phons_n_am">
            <div class="sound pron-us" data-src-mp3="/media/located__us_4.mp3"></div>
            <span class="phon">/ˈləʊkeɪtɪd/</span>
          </div>
        </div>
        <ol class="senses_multiple">
          <li class="sense">
            <span class="def">if something is located in a place, it exists there</span>
          </li>
        </ol>
      </div>
    </div>
    """
    raw = RawDictionaryEntry(
        canonical_entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/located",
        html=html,
    )
    catalog_entry = CatalogEntry(
        word="located",
        part_of_speech="adjective",
        cefr="B1",
        list_name="Oxford 3000",
        entry_url=raw.canonical_entry_url,
    )

    entry = OxfordHtmlNormalizer().normalize(raw, catalog_entry)

    assert entry.ipa_british == "/ləʊˈkeɪtɪd/"
    assert entry.ipa_american == "/ˈləʊkeɪtɪd/"
    assert entry.audio_british_url.endswith("located__gb_3.mp3")
    assert entry.audio_american_url.endswith("located__us_4.mp3")


def test_normalizes_spacing_around_inline_oxford_markup() -> None:
    """Разметка Oxford внутри примера не оставляет пробел перед пунктуацией."""
    html = """
    <div id="entryContent" class="oald">
      <div class="entry">
        <div class="webtop">
          <h1 class="headword">activity</h1>
          <span class="pos">noun</span>
        </div>
        <ol class="senses_multiple">
          <li class="sense">
            <span class="def">something that happens</span>
            <ul class="examples">
              <li>
                <span class="x">
                  The machines can monitor brain <span class="cl">activity</span> .
                </span>
              </li>
            </ul>
          </li>
        </ol>
      </div>
    </div>
    """
    catalog_entry = CatalogEntry(
        word="activity",
        part_of_speech="noun",
        cefr="A1",
        list_name="Oxford 3000",
        entry_url="https://www.oxfordlearnersdictionaries.com/definition/english/activity",
    )
    raw = RawDictionaryEntry(canonical_entry_url=catalog_entry.entry_url, html=html)

    entry = OxfordHtmlNormalizer().normalize(raw, catalog_entry)
    example = entry.senses[0].examples[0]

    assert example.text == "The machines can monitor brain activity."
    assert example.masked_html == "The machines can monitor brain <mark>[...]</mark>."
