"""Проверки предпросмотра и fail-fast правил."""

from __future__ import annotations

from dataclasses import replace

import pytest
from bs4 import BeautifulSoup

from anki_deck_builder.errors import BuildError
from anki_deck_builder.example_masker import mask_marked_example
from anki_deck_builder.models import BuildOptions, NormalizedEntry
from anki_deck_builder.preview import build_preview_rows


def _options(**overrides: object) -> BuildOptions:
    """Вернуть настройки smoke-сценария."""
    base = BuildOptions(
        cefr_levels=("A1",),
        range_start=1,
        range_end=5,
        max_definitions=2,
        max_examples=1,
        include_audio=True,
        english_variant="american",
        include_synonyms=False,
        subdeck_name="Smoke",
        force_refresh=False,
    )
    return replace(base, **overrides)


def _entry(index: int, **overrides: object) -> NormalizedEntry:
    """Вернуть нормализованную тестовую запись."""
    base = NormalizedEntry(
        word=f"word{index}",
        part_of_speech="noun",
        canonical_entry_url=(
            f"https://www.oxfordlearnersdictionaries.com/definition/english/word{index}"
        ),
        cefr="A1",
        ipa_british="/wɜːd/",
        ipa_american="/wɜːrd/",
        audio_british_url=(
            "https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/w/word.mp3"
        ),
        audio_american_url=(
            "https://www.oxfordlearnersdictionaries.com/media/english/us_pron/w/word.mp3"
        ),
        definitions=(f"definition {index}",),
        examples=(f"Use word{index} in a sentence.",),
        examples_masked_html=("Use <mark>[...]</mark> in a sentence.",),
        synonyms=(),
    )
    return replace(base, **overrides)


def test_masker_uses_only_explicit_oxford_markup() -> None:
    """Скрытие опирается на классы Oxford, а не на поиск по строке."""
    html = '<span class="x">Tell me <span class="cl">all about</span> it.</span>'
    soup = BeautifulSoup(html, "html.parser")
    example = soup.find(class_="x")
    assert example is not None

    assert mask_marked_example(example, "about") == "Tell me <mark>[...]</mark> it."


def test_masker_hides_whole_example_without_word_markup() -> None:
    """Если Oxford не отметил слово, вопрос не показывает пример."""
    soup = BeautifulSoup('<span class="x">a book about flowers</span>', "html.parser")
    example = soup.find(class_="x")
    assert example is not None

    assert mask_marked_example(example, "about") == "<mark>[example hidden]</mark>"


def test_preview_requires_five_to_twenty_notes() -> None:
    """Слишком короткий предпросмотр считается ошибкой."""
    with pytest.raises(BuildError, match="от 5 до 20"):
        build_preview_rows((_entry(1),), _options())


def test_preview_builds_rows_with_masked_and_full_examples() -> None:
    """Предпросмотр показывает скрытые и полные примеры."""
    rows = build_preview_rows(tuple(_entry(index) for index in range(1, 6)), _options())

    assert len(rows) == 5
    assert "<mark>[...]</mark>" in rows[0].examples_masked_html
    assert "word1" in rows[0].examples_full_html
    assert rows[0].selected_audio.endswith("word.mp3")


def test_audio_enabled_requires_selected_variant() -> None:
    """При включенном аудио выбранный вариант английского обязателен."""
    entries = tuple(_entry(index, audio_american_url="") for index in range(1, 6))

    with pytest.raises(BuildError, match="нет выбранной озвучки"):
        build_preview_rows(entries, _options())


def test_missing_synonyms_are_allowed_when_synonyms_enabled() -> None:
    """Синонимы добавляются при наличии и не ломают сборку, если их нет."""
    rows = build_preview_rows(
        tuple(_entry(index, synonyms=()) for index in range(1, 6)),
        _options(include_synonyms=True),
    )

    assert len(rows) == 5


def test_examples_required_only_when_enabled() -> None:
    """Отсутствие примеров допускается, если примеры выключены."""
    entries = tuple(_entry(index, examples=(), examples_masked_html=()) for index in range(1, 6))

    rows = build_preview_rows(entries, _options(max_examples=0))

    assert rows[0].examples_masked_html == ""


def test_preview_normalizes_legacy_masked_placeholder() -> None:
    """Старый кэш с русским плейсхолдером не попадает в интерфейс и Anki."""
    rows = build_preview_rows(
        (
            _entry(
                1,
                examples=("A plain example.",),
                examples_masked_html=("<mark>[пример скрыт]</mark>",),
            ),
            *tuple(_entry(index) for index in range(2, 6)),
        ),
        _options(),
    )

    assert "[пример скрыт]" not in rows[0].examples_masked_html
    assert "<mark>[example hidden]</mark>" in rows[0].examples_masked_html
