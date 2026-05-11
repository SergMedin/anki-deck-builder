"""Локальный Streamlit-интерфейс V1."""

from __future__ import annotations

import html
from datetime import datetime

import streamlit as st

from anki_deck_builder.anki_connect import ROOT_DECK_NAME, full_deck_name
from anki_deck_builder.errors import (
    CacheError,
    CatalogError,
    DeckBuilderError,
    NormalizationError,
    ProviderError,
)
from anki_deck_builder.models import (
    CEFR_ORDER,
    DEFAULT_SHUFFLE_SEED,
    BuildOptions,
    CacheStats,
    Catalog,
    PreviewRow,
)
from anki_deck_builder.service import DeckBuildService
from anki_deck_builder.word_catalog import sort_entries


@st.cache_resource
def _service() -> DeckBuildService:
    """Создать сервис приложения один раз на процесс Streamlit."""
    return DeckBuildService()


def _catalog_or_none(service: DeckBuildService) -> Catalog | None:
    """Вернуть каталог, если он уже есть."""
    if not service.cache.has_catalog():
        return None
    return service.cache.load_catalog()


def _catalog_table_html(catalog: Catalog, *, limit: int = 200) -> str:
    """Подготовить компактную HTML-таблицу каталога без CSV-экспорта."""
    rows = []
    for entry in sort_entries(catalog.entries)[:limit]:
        escaped_url = html.escape(entry.entry_url)
        rows.append(
            "<tr>"
            f"<td>{html.escape(entry.word)}</td>"
            f"<td>{html.escape(entry.part_of_speech)}</td>"
            f"<td>{html.escape(entry.cefr)}</td>"
            f"<td>{html.escape(entry.list_name)}</td>"
            f'<td><a href="{escaped_url}" target="_blank">{escaped_url}</a></td>'
            "</tr>",
        )
    body = "".join(rows)
    return (
        "<table>"
        "<thead><tr>"
        "<th>word</th><th>part_of_speech</th><th>cefr</th><th>list_name</th><th>entry_url</th>"
        "</tr></thead>"
        f"<tbody>{body}</tbody>"
        "</table>"
    )


def _cefr_distribution(catalog: Catalog) -> list[dict[str, int | str]]:
    """Подготовить английскую таблицу распределения CEFR."""
    return [
        {"Level": level, "Entries": catalog.metadata.cefr_counts.get(level, 0)}
        for level in CEFR_ORDER
    ]


def _format_loaded_at(value: str) -> str:
    """Отформатировать ISO-дату каталога для интерфейса."""
    try:
        loaded_at = datetime.fromisoformat(value)
    except ValueError:
        return value
    return loaded_at.strftime("%b %d, %Y, %H:%M UTC")


def _cache_summary(stats: CacheStats) -> str:
    """Вернуть английскую сводку кэша для интерфейса."""
    return (
        f"Catalog {stats.catalog_hits}/{stats.catalog_misses}, "
        f"HTML {stats.html_hits}/{stats.html_misses}, "
        f"entries {stats.normalized_hits}/{stats.normalized_misses}, "
        f"audio {stats.audio_hits}/{stats.audio_misses}"
    )


def _ui_error_message(error: DeckBuilderError) -> str:
    """Вернуть английское сообщение об ошибке без утечки внутренних русских строк."""
    message = str(error)
    translations = (
        (
            ("AnkiConnect", "Не удалось подключиться"),
            "Could not connect to AnkiConnect. Keep Anki open and make sure the "
            "AnkiConnect add-on is installed.",
        ),
        (
            ("AnkiConnect",),
            "AnkiConnect could not complete the operation. Check Anki and try again.",
        ),
        (("Каталог Oxford еще не загружен",), "The Oxford 5000 catalog has not been loaded yet."),
        (("нет определения",), "One selected entry has no definition, so the deck was not built."),
        (
            ("нет выбранной озвучки",),
            "One selected entry has no audio for the chosen English variant.",
        ),
        (
            ("Предпросмотр должен содержать минимум 5 заметок",),
            "Select at least 5 notes before previewing.",
        ),
        (
            ("Конец диапазона должен быть не меньше начала",),
            "The range end must be greater than or equal to the range start.",
        ),
        (
            ("Диапазон", "выходит за число записей"),
            "The selected range is larger than the number of matching catalog entries.",
        ),
    )
    for needles, ui_message in translations:
        if all(needle in message for needle in needles):
            return ui_message
    if isinstance(error, CatalogError):
        return "The Oxford catalog could not be loaded or filtered. Check the catalog step."
    if isinstance(error, ProviderError):
        return "One selected Oxford entry could not be downloaded. Check the source URL."
    if isinstance(error, NormalizationError):
        return "One selected Oxford entry could not be parsed into a valid note."
    if isinstance(error, CacheError):
        return "The local cache is missing or corrupted. Refresh the affected data."
    return "The operation could not be completed. Check the selected options and try again."


def _render_sidebar(catalog: Catalog | None) -> None:
    """Показать краткую английскую инструкцию в боковой панели."""
    with st.sidebar:
        st.header("Quick start")
        st.markdown(
            """
Load the catalog once, then build, preview, and upload notes.

Keep Anki running with AnkiConnect enabled before uploading.
            """.strip(),
        )
        st.divider()
        if catalog is None:
            st.warning("Catalog cache is empty.")
        else:
            st.success("Catalog ready.")
        st.caption(f"Root Anki deck: {ROOT_DECK_NAME}")


def _default_subdeck_name(note_count: int) -> str:
    """Вернуть динамическое имя подколоды для текущей сессии."""
    if "upload_timestamp" not in st.session_state:
        st.session_state["upload_timestamp"] = datetime.now().strftime("%Y-%m-%d %H-%M")
    suffix = "word" if note_count == 1 else "words"
    return f"Oxford 5000 - {st.session_state['upload_timestamp']} - {note_count} {suffix}"


def _subdeck_input(note_count: int) -> str:
    """Показать поле имени подколоды с обновляемым значением по умолчанию."""
    default_name = _default_subdeck_name(note_count)
    previous_default = st.session_state.get("subdeck_name_default")
    current_name = st.session_state.get("subdeck_name")
    if current_name is None or current_name == previous_default:
        st.session_state["subdeck_name"] = default_name
    st.session_state["subdeck_name_default"] = default_name
    subdeck_name = st.text_input(
        "Subdeck",
        key="subdeck_name",
        help=f"This subdeck will be created under `{ROOT_DECK_NAME}`.",
    )
    target_leaf = subdeck_name.strip() or default_name
    st.caption(f"Full deck: `{full_deck_name(target_leaf)}`")
    return subdeck_name


def _options(catalog: Catalog) -> BuildOptions:
    """Считать настройки сборки из виджетов."""
    selection_col, content_col, target_col = st.columns([1.05, 1.0, 1.0])

    with selection_col:
        st.subheader("Selection")
        levels = st.multiselect("CEFR", CEFR_ORDER, default=["A1"])
        if not levels:
            st.warning("Choose at least one CEFR level.")
            levels = ["A1"]

        filtered_count = sum(1 for entry in catalog.entries if entry.cefr in levels)
        st.caption(f"{filtered_count} entries match these levels.")
        range_end_default = min(10, max(filtered_count, 1))
        col_start, col_end = st.columns(2)
        with col_start:
            range_start = st.number_input(
                "Start",
                min_value=1,
                max_value=max(filtered_count, 1),
                value=1,
                step=1,
            )
        with col_end:
            range_end = st.number_input(
                "End",
                min_value=1,
                max_value=max(filtered_count, 1),
                value=range_end_default,
                step=1,
            )
        planned_note_count = max(0, int(range_end) - int(range_start) + 1)
        st.caption(f"{planned_note_count} notes selected · preview limit 5-20")
        shuffle_seed = st.number_input(
            "Shuffle seed",
            min_value=0,
            max_value=999_999,
            value=DEFAULT_SHUFFLE_SEED,
            step=1,
        )

    with content_col:
        st.subheader("Card content")
        variant_label = st.radio("English variant", ["American", "British"], horizontal=True)
        include_audio = st.checkbox("Include audio", value=True)
        include_synonyms = st.checkbox("Include synonyms", value=True)
        max_definitions = st.slider("Definitions per note", 1, 3, 3)
        st.caption("One best example is selected automatically for each definition.")

    with target_col:
        st.subheader("Anki target")
        subdeck_name = _subdeck_input(planned_note_count)
        with st.expander("Cache refresh", expanded=False):
            force_refresh = st.checkbox("Refresh Oxford entries and audio", value=False)
            st.caption("Re-download selected Oxford pages and audio.")

    return BuildOptions(
        cefr_levels=tuple(levels),
        range_start=int(range_start),
        range_end=int(range_end),
        max_definitions=max_definitions,
        include_audio=include_audio,
        english_variant="british" if variant_label == "British" else "american",
        include_synonyms=include_synonyms,
        subdeck_name=subdeck_name.strip() or _default_subdeck_name(planned_note_count),
        shuffle_seed=int(shuffle_seed),
        force_refresh=force_refresh,
    )


def _render_preview(rows: tuple[PreviewRow, ...]) -> None:
    """Показать обязательный предпросмотр заметок."""
    st.subheader(f"Preview: {len(rows)} notes")
    for row in rows:
        with st.expander(f"{row.word} · {row.part_of_speech} · {row.cefr}"):
            st.markdown("**Definitions**")
            st.markdown(row.definitions_html, unsafe_allow_html=True)
            if row.examples_masked_html:
                st.markdown("**Prompt examples**")
                st.markdown(row.examples_masked_html, unsafe_allow_html=True)
                st.markdown("**Answer examples**")
                st.markdown(row.examples_full_html, unsafe_allow_html=True)
            if row.selected_audio:
                st.caption("The selected audio file will be uploaded to Anki.")
            st.link_button("Open Oxford", row.entry_url)


def _catalog_tab(service: DeckBuildService, catalog: Catalog | None) -> None:
    """Вкладка каталога Oxford."""
    st.subheader("Oxford 5000 Catalog")
    st.caption("Load the official word list once, then reuse the local cache.")
    if catalog is None:
        st.info("The local catalog has not been loaded yet.")
        if st.button("Load word list", type="primary"):
            with st.spinner("Loading the official Oxford 3000/5000 word list..."):
                loaded = service.update_catalog(force=True)
            st.success(f"Catalog loaded: {loaded.metadata.entry_count} entries.")
            st.rerun()
        return

    metadata = catalog.metadata
    status_col, distribution_col = st.columns([0.9, 1.1])
    with status_col:
        st.markdown(
            f"**{metadata.entry_count:,} entries** · "
            f"loaded {_format_loaded_at(metadata.downloaded_at)} · "
            f"[Oxford 5000]({metadata.source_url})",
        )
        with st.expander("Refresh catalog", expanded=False):
            st.caption("Reload the official word list. Entry and audio caches stay intact.")
            confirm = st.checkbox("I understand this will refresh the catalog cache")
            if st.button("Refresh word list", disabled=not confirm):
                with st.spinner("Refreshing the Oxford 5000 catalog..."):
                    loaded = service.update_catalog(force=True)
                st.success(f"Catalog refreshed: {loaded.metadata.entry_count} entries.")
                st.rerun()

    with distribution_col:
        st.markdown("**CEFR distribution**")
        st.table(_cefr_distribution(catalog))

    st.markdown("**Catalog entries**")
    st.caption("Showing the first 200 entries. Use CEFR and range controls on Build Deck.")
    st.markdown(_catalog_table_html(catalog), unsafe_allow_html=True)


def _build_tab(service: DeckBuildService, catalog: Catalog | None) -> None:
    """Вкладка сборки колоды."""
    st.subheader("Build Deck")
    st.caption("Create English-English notes and upload them straight into Anki.")
    if catalog is None:
        st.info("Load the catalog in `Oxford 5000 Catalog` first.")
        return

    options = _options(catalog)
    settings_key = repr(options)

    if st.button("Preview notes", type="primary"):
        with st.spinner("Preparing notes..."):
            rows, stats = service.preview(catalog, options)
        st.session_state["preview_rows"] = rows
        st.session_state["preview_key"] = settings_key
        st.session_state["preview_stats"] = _cache_summary(stats)

    rows = st.session_state.get("preview_rows")
    if rows and st.session_state.get("preview_key") == settings_key:
        selected_note_count = options.range_end - options.range_start + 1
        st.success(
            f"Preview ready: {len(rows)} of {selected_note_count} notes · "
            f"{selected_note_count * 2} cards expected",
        )
        with st.expander("Cache details", expanded=False):
            st.caption(f"Target deck: {full_deck_name(options.subdeck_name)}")
            st.caption(f"Preview cache: {st.session_state.get('preview_stats')}")
        _render_preview(rows)
        if st.button("Upload to Anki"):
            with st.spinner("Uploading notes to Anki via AnkiConnect..."):
                result = service.build(catalog, options)
            st.success("Upload complete.")
            col_notes, col_cards, col_duplicates = st.columns(3)
            col_notes.metric("Created notes", result.created_note_count)
            col_cards.metric("Created cards", result.card_count)
            col_duplicates.metric("Skipped duplicates", result.skipped_duplicate_count)
            st.caption(f"Deck: {result.subdeck_name}")
            with st.expander("Cache details", expanded=False):
                st.caption(f"Build cache: {_cache_summary(result.cache_stats)}")
    elif rows:
        st.warning("Settings changed. Preview again before upload.")
    else:
        st.caption("Preview notes before uploading.")


def main() -> None:
    """Запустить локальный веб-интерфейс."""
    st.set_page_config(page_title="Anki Deck Builder", layout="wide")
    st.title("Oxford 5000 to Anki")
    st.caption("Build polished English-English Anki notes from Oxford Learner's Dictionaries.")
    service = _service()
    try:
        catalog = _catalog_or_none(service)
        _render_sidebar(catalog)
        section = st.segmented_control(
            "Section",
            ["Oxford 5000 Catalog", "Build Deck"],
            default="Oxford 5000 Catalog",
            label_visibility="collapsed",
        )
        if section == "Oxford 5000 Catalog":
            _catalog_tab(service, catalog)
        else:
            _build_tab(service, catalog)
    except DeckBuilderError as error:
        st.error(_ui_error_message(error))


if __name__ == "__main__":
    main()
