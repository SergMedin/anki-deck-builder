"""Предпросмотр будущих Anki-заметок."""

from __future__ import annotations

import html

from anki_deck_builder.errors import BuildError
from anki_deck_builder.example_masker import HIDDEN_WHOLE_EXAMPLE
from anki_deck_builder.models import BuildOptions, NormalizedEntry, PreviewRow, Sense, SenseExample

MIN_PREVIEW_ROWS = 5
MAX_PREVIEW_ROWS = 20
MAX_EXPLICIT_HIDDEN_WORDS = 3


def selected_audio_url(entry: NormalizedEntry, options: BuildOptions) -> str:
    """Вернуть URL выбранной озвучки."""
    match options.english_variant:
        case "british":
            return entry.audio_british_url
        case "american":
            return entry.audio_american_url
        case _:
            raise BuildError(f"Неизвестный вариант английского: {options.english_variant}")


def validate_entry_for_options(entry: NormalizedEntry, options: BuildOptions) -> None:
    """Проверить обязательные данные будущей заметки."""
    if not entry.senses:
        raise BuildError(f"У слова `{entry.word}` нет определения")
    if options.include_audio and not selected_audio_url(entry, options):
        label = "British" if options.english_variant == "british" else "American"
        raise BuildError(f"У слова `{entry.word}` нет выбранной озвучки {label}")


def limited_senses(entry: NormalizedEntry, options: BuildOptions) -> tuple[Sense, ...]:
    """Вернуть первые N значений Oxford."""
    return entry.senses[: options.max_definitions]


def best_example(sense: Sense) -> SenseExample | None:
    """Выбрать лучший пример: чем меньше скрытых слов, тем лучше."""
    if not sense.examples:
        return None
    return min(
        sense.examples,
        key=lambda example: (_example_rank(example), len(example.text)),
    )


def _example_rank(example: SenseExample) -> int:
    """Вернуть ранг примера по качеству скрытия."""
    if example.hidden_word_count is None:
        return 10_000
    if example.hidden_word_count <= MAX_EXPLICIT_HIDDEN_WORDS:
        return example.hidden_word_count
    return 10_000


def render_definitions_html(senses: tuple[Sense, ...]) -> str:
    """Отрендерить определения, сохраняя нумерацию senses."""
    if not senses:
        return ""
    rendered = "".join(f"<li>{html.escape(sense.definition)}</li>" for sense in senses)
    return f'<ol class="sense-list definition-list">{rendered}</ol>'


def render_examples_html(senses: tuple[Sense, ...], *, masked: bool) -> str:
    """Отрендерить по одному примеру на каждое выбранное определение."""
    items: list[str] = []
    for index, sense in enumerate(senses, start=1):
        example = best_example(sense)
        if example is None:
            continue
        value = _masked_example_html(example) if masked else html.escape(example.text)
        items.append(f'<li><span class="sense-number">{index}.</span> {value}</li>')
    if not items:
        return ""
    return f'<ul class="sense-list example-list">{"".join(items)}</ul>'


def render_synonyms_html(senses: tuple[Sense, ...]) -> str:
    """Отрендерить синонимы только для тех выбранных senses, где они есть."""
    items: list[str] = []
    for index, sense in enumerate(senses, start=1):
        if not sense.synonyms:
            continue
        synonyms = ", ".join(html.escape(item) for item in sense.synonyms[:3])
        items.append(f'<li><span class="sense-number">{index}.</span> {synonyms}</li>')
    if not items:
        return ""
    return f'<ul class="sense-list synonyms-list">{"".join(items)}</ul>'


def _masked_example_html(example: SenseExample) -> str:
    """Вернуть маскированный пример или скрыть все предложение без точной разметки."""
    if example.hidden_word_count is None or example.hidden_word_count > MAX_EXPLICIT_HIDDEN_WORDS:
        return HIDDEN_WHOLE_EXAMPLE
    return _normalize_legacy_placeholder(example.masked_html)


def _normalize_legacy_placeholder(example: str) -> str:
    """Убрать старый русский плейсхолдер из кэшированных примеров."""
    placeholder = HIDDEN_WHOLE_EXAMPLE.removeprefix("<mark>").removesuffix("</mark>")
    return example.replace("[пример скрыт]", placeholder)


def build_preview_rows(
    entries: tuple[NormalizedEntry, ...],
    options: BuildOptions,
) -> tuple[PreviewRow, ...]:
    """Построить строки предпросмотра из той же модели, что и загрузчик Anki."""
    if len(entries) < MIN_PREVIEW_ROWS:
        raise BuildError("Предпросмотр должен содержать минимум 5 заметок")

    for entry in entries:
        validate_entry_for_options(entry, options)

    rows: list[PreviewRow] = []
    for entry in entries[:MAX_PREVIEW_ROWS]:
        senses = limited_senses(entry, options)
        rows.append(
            PreviewRow(
                word=entry.word,
                part_of_speech=entry.part_of_speech,
                cefr=entry.cefr,
                entry_url=entry.canonical_entry_url,
                definitions_html=render_definitions_html(senses),
                examples_masked_html=render_examples_html(senses, masked=True),
                examples_full_html=render_examples_html(senses, masked=False),
                selected_audio=selected_audio_url(entry, options) if options.include_audio else "",
            ),
        )
    return tuple(rows)
