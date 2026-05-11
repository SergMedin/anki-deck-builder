"""Предпросмотр будущих Anki-заметок."""

from __future__ import annotations

from anki_deck_builder.errors import BuildError
from anki_deck_builder.example_masker import render_list_html, render_masked_examples_html
from anki_deck_builder.models import BuildOptions, NormalizedEntry, PreviewRow

MIN_PREVIEW_ROWS = 5
MAX_PREVIEW_ROWS = 20


def selected_audio_url(entry: NormalizedEntry, options: BuildOptions) -> str:
    """Вернуть URL выбранной озвучки."""
    if options.english_variant == "british":
        return entry.audio_british_url
    return entry.audio_american_url


def validate_entry_for_options(entry: NormalizedEntry, options: BuildOptions) -> None:
    """Проверить обязательные данные будущей заметки."""
    if not entry.definitions:
        raise BuildError(f"У слова `{entry.word}` нет определения")
    if options.max_examples > 0 and not entry.examples:
        raise BuildError(f"У слова `{entry.word}` нет примеров, но примеры включены")
    if options.include_audio and not selected_audio_url(entry, options):
        label = "British" if options.english_variant == "british" else "American"
        raise BuildError(f"У слова `{entry.word}` нет выбранной озвучки {label}")


def limited_definitions(entry: NormalizedEntry, options: BuildOptions) -> tuple[str, ...]:
    """Вернуть первые N определений."""
    return entry.definitions[: options.max_definitions]


def limited_examples(entry: NormalizedEntry, options: BuildOptions) -> tuple[str, ...]:
    """Вернуть первые N примеров, которые можно безопасно скрыть."""
    return tuple(example for example, _ in limited_example_pairs(entry, options))


def limited_masked_examples(entry: NormalizedEntry, options: BuildOptions) -> tuple[str, ...]:
    """Вернуть первые N примеров, которые можно скрыть по разметке Oxford."""
    return tuple(masked for _, masked in limited_example_pairs(entry, options))


def limited_example_pairs(
    entry: NormalizedEntry,
    options: BuildOptions,
) -> tuple[tuple[str, str], ...]:
    """Вернуть пары полного и скрытого примера по явной разметке Oxford."""
    if options.max_examples == 0:
        return ()
    pairs = [
        (example, masked)
        for example, masked in zip(entry.examples, entry.examples_masked_html, strict=True)
        if masked
    ]
    return tuple(pairs[: options.max_examples])


def build_preview_rows(
    entries: tuple[NormalizedEntry, ...],
    options: BuildOptions,
) -> tuple[PreviewRow, ...]:
    """Построить строки предпросмотра из той же модели, что и загрузчик Anki."""
    rows: list[PreviewRow] = []
    for entry in entries:
        validate_entry_for_options(entry, options)
        definitions = limited_definitions(entry, options)
        examples = limited_examples(entry, options)
        masked_examples = limited_masked_examples(entry, options)
        rows.append(
            PreviewRow(
                word=entry.word,
                part_of_speech=entry.part_of_speech,
                cefr=entry.cefr,
                entry_url=entry.canonical_entry_url,
                definitions_html=render_list_html(definitions),
                examples_masked_html=render_masked_examples_html(masked_examples),
                examples_full_html=render_list_html(examples),
                selected_audio=selected_audio_url(entry, options) if options.include_audio else "",
            ),
        )
    if not MIN_PREVIEW_ROWS <= len(rows) <= MAX_PREVIEW_ROWS:
        raise BuildError("Предпросмотр должен содержать от 5 до 20 заметок")
    return tuple(rows)
