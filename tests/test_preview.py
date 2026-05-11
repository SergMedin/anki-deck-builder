"""Проверки предпросмотра и fail-fast правил."""

from __future__ import annotations

from dataclasses import replace

import pytest
from bs4 import BeautifulSoup

from anki_deck_builder.errors import BuildError
from anki_deck_builder.example_masker import mask_marked_example_result
from anki_deck_builder.models import BuildOptions, NormalizedEntry, Sense, SenseExample
from anki_deck_builder.preview import (
    best_example,
    build_preview_rows,
    render_examples_html,
    render_synonyms_html,
)


def _options(**overrides: object) -> BuildOptions:
    """Вернуть настройки smoke-сценария."""
    base = BuildOptions(
        cefr_levels=("A1",),
        range_start=1,
        range_end=5,
        max_definitions=2,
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
        senses=(
            Sense(
                definition=f"definition {index}",
                examples=(
                    SenseExample(
                        text=f"Use word{index} in a sentence.",
                        masked_html="Use <mark>[...]</mark> in a sentence.",
                        hidden_word_count=1,
                    ),
                ),
                synonyms=(),
            ),
        ),
    )
    return replace(base, **overrides)


def test_masker_uses_only_explicit_oxford_markup() -> None:
    """Скрытие опирается на классы Oxford, а не на поиск по строке."""
    html = '<span class="x">Tell me <span class="cl">all about</span> it.</span>'
    soup = BeautifulSoup(html, "html.parser")
    example = soup.find(class_="x")
    assert example is not None

    result = mask_marked_example_result(example, "about")
    assert result.html == "Tell me <mark>[...]</mark> it."
    assert result.hidden_word_count == 2


def test_masker_hides_whole_example_without_word_markup() -> None:
    """Если Oxford не отметил слово, вопрос не показывает пример."""
    soup = BeautifulSoup('<span class="x">a book about flowers</span>', "html.parser")
    example = soup.find(class_="x")
    assert example is not None

    result = mask_marked_example_result(example, "about")
    assert result.html == "<mark>[example hidden]</mark>"
    assert result.hidden_word_count is None


def test_best_example_prefers_smallest_explicit_mask() -> None:
    """Для sense выбирается пример с минимальным числом скрытых слов."""
    sense = Sense(
        definition="definition",
        examples=(
            SenseExample(
                text="Whole hidden example.",
                masked_html="<mark>[example hidden]</mark>",
                hidden_word_count=None,
            ),
            SenseExample(
                text="Use all about it.",
                masked_html="Use <mark>[...]</mark> it.",
                hidden_word_count=2,
            ),
            SenseExample(
                text="Use about it.",
                masked_html="Use <mark>[...]</mark> it.",
                hidden_word_count=1,
            ),
        ),
        synonyms=(),
    )

    assert best_example(sense) == sense.examples[2]


def test_best_example_treats_large_hidden_phrase_as_less_precise() -> None:
    """Если Oxford скрывает больше трех слов, такой пример хуже короткого скрытия."""
    sense = Sense(
        definition="definition",
        examples=(
            SenseExample(
                text="Use a very long about phrase.",
                masked_html="Use <mark>[...]</mark> phrase.",
                hidden_word_count=4,
            ),
            SenseExample(
                text="Use about today.",
                masked_html="Use <mark>[...]</mark> today.",
                hidden_word_count=1,
            ),
        ),
        synonyms=(),
    )

    assert best_example(sense) == sense.examples[1]


def test_large_hidden_phrase_is_rendered_as_whole_hidden_sentence() -> None:
    """Если лучший доступный пример скрывает длинную фразу, вопрос скрывает весь пример."""
    sense = Sense(
        definition="definition",
        examples=(
            SenseExample(
                text="Use a very long about phrase.",
                masked_html="Use <mark>[...]</mark> phrase.",
                hidden_word_count=4,
            ),
        ),
        synonyms=(),
    )

    assert render_examples_html((sense,), masked=True) == (
        '<ul class="sense-list example-list"><li><span class="sense-number">1.</span> '
        "<mark>[example hidden]</mark></li></ul>"
    )


def test_preview_requires_at_least_five_notes() -> None:
    """Слишком короткий предпросмотр считается ошибкой."""
    with pytest.raises(BuildError, match="минимум 5"):
        build_preview_rows((_entry(1),), _options())


def test_preview_shows_first_twenty_notes_for_larger_selection() -> None:
    """Большая загрузка не ограничивается размером предпросмотра."""
    rows = build_preview_rows(tuple(_entry(index) for index in range(1, 26)), _options())

    assert len(rows) == 20
    assert rows[0].word == "word1"
    assert rows[-1].word == "word20"


def test_invalid_english_variant_fails_fast() -> None:
    """Неверный вариант английского не превращается молча в American."""
    with pytest.raises(BuildError, match="Неизвестный вариант английского"):
        build_preview_rows(
            tuple(_entry(index) for index in range(1, 6)),
            _options(english_variant="canadian"),
        )


def test_preview_builds_rows_with_masked_and_full_examples() -> None:
    """Предпросмотр показывает скрытые и полные примеры."""
    rows = build_preview_rows(tuple(_entry(index) for index in range(1, 6)), _options())

    assert len(rows) == 5
    assert "definition 1" in rows[0].definitions_html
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
        tuple(_entry(index) for index in range(1, 6)),
        _options(include_synonyms=True),
    )

    assert len(rows) == 5


def test_missing_examples_are_omitted() -> None:
    """Отсутствие примера у definition не создает шумную пустую секцию."""
    entries = tuple(
        _entry(index, senses=(Sense(definition=f"definition {index}", examples=(), synonyms=()),))
        for index in range(1, 6)
    )

    rows = build_preview_rows(entries, _options())

    assert rows[0].examples_masked_html == ""
    assert rows[0].examples_full_html == ""


def test_synonyms_are_limited_per_sense() -> None:
    """Синонимы показываются кратко и только у тех значений, где они есть."""
    html = render_synonyms_html(
        (
            Sense(
                definition="definition",
                examples=(),
                synonyms=("first", "second", "third", "fourth"),
            ),
        ),
    )

    assert "first, second, third" in html
    assert "fourth" not in html


def test_preview_normalizes_legacy_masked_placeholder() -> None:
    """Старый кэш с русским плейсхолдером не попадает в интерфейс и Anki."""
    rows = build_preview_rows(
        (
            _entry(
                1,
                senses=(
                    Sense(
                        definition="definition 1",
                        examples=(
                            SenseExample(
                                text="A plain example.",
                                masked_html="<mark>[пример скрыт]</mark>",
                                hidden_word_count=None,
                            ),
                        ),
                        synonyms=(),
                    ),
                ),
            ),
            *tuple(_entry(index) for index in range(2, 6)),
        ),
        _options(),
    )

    assert "[пример скрыт]" not in rows[0].examples_masked_html
    assert "<mark>[example hidden]</mark>" in rows[0].examples_masked_html
