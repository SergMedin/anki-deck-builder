"""Проверки загрузки в Anki через AnkiConnect."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from anki_deck_builder.anki_connect import (
    CARD_TEMPLATES,
    CSS,
    DEDUP_FIELD,
    ENGLISH_DECK_NAME,
    FIELD_NAMES,
    MODEL_NAME,
    ROOT_DECK_NAME,
    AnkiClient,
    duplicate_key,
    full_deck_name,
    selected_ipa,
    upload_entries_to_anki,
)
from anki_deck_builder.cache import LocalCache
from anki_deck_builder.errors import AnkiConnectError, BuildError
from anki_deck_builder.http_client import FetchResult
from anki_deck_builder.models import BuildOptions, NormalizedEntry, Sense, SenseExample


class FakeFetcher:
    """Тестовый загрузчик аудио."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def fetch_bytes(self, url: str) -> FetchResult:
        """Вернуть маленький mp3-подобный файл."""
        self.calls.append(url)
        return FetchResult(content=b"ID3 fixture audio", final_url=url)


class FakeAnkiClient(AnkiClient):
    """Памятный клиент AnkiConnect для unit-тестов."""

    def __init__(  # noqa: PLR0913
        self,
        *,
        model_exists: bool = False,
        field_names: tuple[str, ...] = tuple(FIELD_NAMES),
        templates: dict[str, dict[str, str]] | None = None,
        existing_keys: tuple[str, ...] = (),
        existing_note_fields: tuple[dict[str, str], ...] | None = None,
        add_results: tuple[int | None, ...] | None = None,
    ) -> None:
        self.model_exists = model_exists
        self.field_names = field_names
        self.templates = templates or {
            template["Name"]: {"Front": template["Front"], "Back": template["Back"]}
            for template in CARD_TEMPLATES
        }
        self.existing_keys = existing_keys
        self.existing_note_fields = (
            [dict(fields) for fields in existing_note_fields] if existing_note_fields else None
        )
        self.add_results = add_results
        self.created_decks: list[str] = []
        self.created_model = False
        self.updated_templates = False
        self.updated_styling = False
        self.stored_media: list[tuple[str, Path]] = []
        self.added_notes: tuple[dict[str, Any], ...] = ()
        self.due_updates: list[tuple[int, int]] = []
        self.note_field_updates: list[tuple[int, dict[str, str]]] = []

    def version(self) -> int:
        """Вернуть поддерживаемую версию AnkiConnect."""
        return 6

    def deck_names(self) -> tuple[str, ...]:
        """Вернуть дерево Oxford 5000."""
        return (ROOT_DECK_NAME, f"{ROOT_DECK_NAME}::Ранее")

    def create_deck(self, deck_name: str) -> None:
        """Запомнить создание колоды."""
        self.created_decks.append(deck_name)

    def model_names(self) -> tuple[str, ...]:
        """Вернуть наличие модели."""
        return (MODEL_NAME,) if self.model_exists else ()

    def model_field_names(self, model_name: str) -> tuple[str, ...]:
        """Вернуть поля модели."""
        assert model_name == MODEL_NAME
        return self.field_names

    def add_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Добавить поле в модель."""
        assert model_name == MODEL_NAME
        fields = list(self.field_names)
        fields.insert(index, field_name)
        self.field_names = tuple(fields)

    def rename_model_field(self, model_name: str, old_name: str, new_name: str) -> None:
        """Переименовать поле модели."""
        assert model_name == MODEL_NAME
        fields = list(self.field_names)
        fields[fields.index(old_name)] = new_name
        self.field_names = tuple(fields)

    def remove_model_field(self, model_name: str, field_name: str) -> None:
        """Удалить поле из модели."""
        assert model_name == MODEL_NAME
        self.field_names = tuple(field for field in self.field_names if field != field_name)

    def reposition_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Переместить поле модели."""
        assert model_name == MODEL_NAME
        fields = list(self.field_names)
        fields.remove(field_name)
        fields.insert(index, field_name)
        self.field_names = tuple(fields)

    def model_templates(self, model_name: str) -> dict[str, dict[str, str]]:
        """Вернуть шаблоны модели."""
        assert model_name == MODEL_NAME
        return self.templates

    def update_model_templates(self) -> None:
        """Обновить шаблоны модели."""
        self.templates = {
            template["Name"]: {"Front": template["Front"], "Back": template["Back"]}
            for template in CARD_TEMPLATES
        }
        self.updated_templates = True

    def update_model_styling(self) -> None:
        """Обновить CSS модели."""
        self.updated_styling = True

    def create_model(self) -> None:
        """Запомнить создание модели."""
        self.created_model = True
        self.model_exists = True

    def find_notes(self, query: str) -> tuple[int, ...]:
        """Вернуть фиктивные id заметок для проверки дублей."""
        assert ROOT_DECK_NAME in query
        assert MODEL_NAME in query
        if self.existing_note_fields is not None:
            return tuple(range(1, len(self.existing_note_fields) + 1))
        return tuple(range(1, len(self.existing_keys) + 1))

    def notes_info(self, note_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть поля существующих заметок."""
        created_results = self.add_results
        if created_results is None and self.added_notes:
            created_results = tuple(range(100, 100 + len(self.added_notes)))

        created_notes = {
            note_id: note
            for note_id, note in zip(created_results or (), self.added_notes, strict=False)
            if note_id is not None
        }
        if created_notes and set(note_ids).issubset(created_notes):
            return tuple(
                {
                    "fields": {
                        "cefr": {"value": created_notes[note_id]["fields"]["cefr"]},
                    },
                    "cards": [note_id * 10 + 1, note_id * 10 + 2],
                }
                for note_id in note_ids
            )

        if self.existing_note_fields is not None:
            assert len(note_ids) == len(self.existing_note_fields)
            return tuple(
                {"fields": {field_name: {"value": value} for field_name, value in fields.items()}}
                for fields in self.existing_note_fields
            )

        assert len(note_ids) == len(self.existing_keys)
        return tuple({"fields": {DEDUP_FIELD: {"value": value}}} for value in self.existing_keys)

    def cards_info(self, card_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть сведения о карточках после перестановки."""
        due_by_card_id = dict(self.due_updates)
        return tuple(
            {
                "cardId": card_id,
                "due": due_by_card_id.get(card_id, 0),
            }
            for card_id in card_ids
        )

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        """Запомнить обновление существующих полей заметки."""
        self.note_field_updates.append((note_id, fields))
        if self.existing_note_fields is None:
            return
        self.existing_note_fields[note_id - 1].update(fields)

    def set_specific_value_of_card(
        self,
        card_id: int,
        keys: tuple[str, ...],
        new_values: tuple[int | str, ...],
        *,
        warning_check: bool = False,
    ) -> tuple[bool, ...]:
        """Запомнить выставление due-позиции новой карточки."""
        assert keys == ("due",)
        assert warning_check is True
        assert isinstance(new_values[0], int)
        self.due_updates.append((card_id, int(new_values[0])))
        return (True,)

    def store_media_file(self, filename: str, path: Path) -> None:
        """Запомнить медиафайл."""
        self.stored_media.append((filename, path))

    def add_notes(self, notes: tuple[dict[str, Any], ...]) -> tuple[int | None, ...]:
        """Запомнить заметки и вернуть id."""
        self.added_notes = notes
        if self.add_results is not None:
            return self.add_results
        return tuple(range(100, 100 + len(notes)))


def _entry(
    index: int,
    *,
    word: str | None = None,
    pos: str = "noun",
    cefr: str = "A1",
    due_positions: tuple[int, int] | None = None,
) -> NormalizedEntry:
    """Вернуть нормализованную запись для загрузки."""
    entry_word = word or f"word{index}"
    return NormalizedEntry(
        word=entry_word,
        part_of_speech=pos,
        canonical_entry_url=(
            f"https://www.oxfordlearnersdictionaries.com/definition/english/{entry_word}"
        ),
        cefr=cefr,
        ipa_british="/wɜːd/",
        ipa_american="/wɜːrd/",
        audio_british_url=(
            f"https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/{entry_word}.mp3"
        ),
        audio_american_url=(
            f"https://www.oxfordlearnersdictionaries.com/media/english/us_pron/{entry_word}.mp3"
        ),
        senses=(
            Sense(
                definition=f"definition {index} one",
                examples=(
                    SenseExample(
                        text=f"Use {entry_word} today.",
                        masked_html="Use <mark>[...]</mark> today.",
                        hidden_word_count=1,
                    ),
                ),
                synonyms=(),
            ),
            Sense(
                definition=f"definition {index} two",
                examples=(),
                synonyms=(),
            ),
        ),
        card_due_positions=due_positions or (index * 2 - 1, index * 2),
    )


def _options(**overrides: object) -> BuildOptions:
    """Вернуть настройки smoke-сценария."""
    options = BuildOptions(
        cefr_levels=("A1",),
        range_start=1,
        range_end=10,
        max_definitions=2,
        include_audio=True,
        english_variant="american",
        include_synonyms=False,
        subdeck_name="Smoke",
        shuffle_seed=42,
    )
    return replace(options, **overrides)


def test_duplicate_key_uses_word_and_part_of_speech() -> None:
    """Ключ дубля строится только из слова и части речи."""
    assert duplicate_key(" Work ", " Verb ") == "work | verb"


def test_full_deck_name_uses_oxford_root() -> None:
    """Каждая загрузка попадает в дерево English::Oxford 5000."""
    assert full_deck_name("Smoke") == "English::Oxford 5000::Smoke"
    assert full_deck_name("Oxford 5000::Smoke") == "English::Oxford 5000::Smoke"
    assert full_deck_name("English::Oxford 5000::Smoke") == "English::Oxford 5000::Smoke"


def test_selected_ipa_uses_chosen_english_variant() -> None:
    """В карточку попадает одна IPA выбранного варианта английского."""
    assert selected_ipa(_entry(1), _options()) == "/wɜːrd/"
    assert selected_ipa(_entry(1), _options(english_variant="british")) == "/wɜːd/"


def test_selected_ipa_rejects_unknown_english_variant() -> None:
    """Неверный вариант английского не подменяется American."""
    with pytest.raises(BuildError, match="Неизвестный вариант английского"):
        selected_ipa(_entry(1), _options(english_variant="canadian"))


def test_card_templates_use_single_audio_ipa_and_compact_centered_style() -> None:
    """Шаблоны используют только выбранные IPA и озвучку с компактным стилем."""
    rendered_templates = "\n".join(
        f"{template['Front']}\n{template['Back']}" for template in CARD_TEMPLATES
    )

    assert "text-align: center" in CSS
    assert "line-height: 1.28" in CSS
    assert "Ex.:" in rendered_templates
    assert "Syn.:" in rendered_templates
    assert "{{ipa}}" in rendered_templates
    assert "{{audio}}" in rendered_templates
    assert "ipa_british" not in rendered_templates
    assert "ipa_american" not in rendered_templates
    assert "selected_audio" not in rendered_templates


def test_card_templates_hide_examples_only_when_word_is_not_visible() -> None:
    """Примеры скрываются только на вопросе Meaning -> Word."""
    templates = {template["Name"]: template for template in CARD_TEMPLATES}

    word_to_meaning = templates["Word -> Meaning"]
    assert "{{examples_full_html}}" in word_to_meaning["Front"]
    assert "{{examples_masked_html}}" not in word_to_meaning["Front"]
    assert "{{examples_full_html}}" not in word_to_meaning["Back"]

    meaning_to_word = templates["Meaning -> Word"]
    assert "{{examples_masked_html}}" in meaning_to_word["Front"]
    assert "{{examples_full_html}}" in meaning_to_word["Back"]


def test_uploads_notes_to_anki_connect_with_model_deck_media_and_duplicate_options(
    tmp_path: Path,
) -> None:
    """Загрузка создает колоды, модель, медиа и заметки через AnkiConnect."""
    client = FakeAnkiClient()
    fetcher = FakeFetcher()
    entries = tuple(_entry(index) for index in range(1, 11))

    result = upload_entries_to_anki(
        entries,
        _options(),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=fetcher,
        client=client,
    )

    assert client.created_decks == [ENGLISH_DECK_NAME, ROOT_DECK_NAME, full_deck_name("Smoke")]
    assert client.created_model is True
    assert len(client.added_notes) == 10
    assert len(client.stored_media) == 10
    assert result.created_note_count == 10
    assert result.card_count == 20
    assert result.media_count == 10
    assert result.skipped_duplicate_count == 0
    assert client.added_notes[0]["deckName"] == full_deck_name("Smoke")
    assert client.added_notes[0]["modelName"] == MODEL_NAME
    assert tuple(client.added_notes[0]["fields"]) == tuple(FIELD_NAMES)
    assert client.added_notes[0]["fields"][DEDUP_FIELD] == "word1 | noun"
    assert client.added_notes[0]["fields"]["ipa"] == "/wɜːrd/"
    assert client.added_notes[0]["fields"]["audio"].startswith("[sound:")
    assert "ipa_british" not in client.added_notes[0]["fields"]
    assert "audio_british" not in client.added_notes[0]["fields"]
    assert client.added_notes[0]["tags"] == ["anki-deck-builder"]
    assert client.added_notes[0]["options"] == {
        "allowDuplicate": False,
        "duplicateScope": "deck",
        "duplicateScopeOptions": {
            "deckName": ROOT_DECK_NAME,
            "checkChildren": True,
            "checkAllModels": False,
        },
    }
    assert len(client.due_updates) == 20
    assert len({due for _, due in client.due_updates}) == 20
    assert all(1 <= due <= 10_000 for _, due in client.due_updates)


def test_created_cards_are_repositioned_by_cefr_blocks_and_seed(tmp_path: Path) -> None:
    """Созданные карточки идут CEFR-блоками и перемешиваются внутри блока."""
    client = FakeAnkiClient()
    entries = (
        _entry(1, word="b2-first", cefr="B2", due_positions=(30_001, 30_002)),
        _entry(2, word="a1-first", cefr="A1", due_positions=(1, 2)),
        _entry(3, word="b1-first", cefr="B1", due_positions=(20_001, 20_002)),
        _entry(4, word="a1-second", cefr="A1", due_positions=(3, 4)),
    )

    upload_entries_to_anki(
        entries,
        _options(shuffle_seed=42),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=FakeFetcher(),
        client=client,
    )

    card_level_by_id = {
        1001: "B2",
        1002: "B2",
        1011: "A1",
        1012: "A1",
        1021: "B1",
        1022: "B1",
        1031: "A1",
        1032: "A1",
    }
    due_by_card_id = dict(client.due_updates)

    assert len(set(due_by_card_id.values())) == len(card_level_by_id)
    for card_id, level in card_level_by_id.items():
        due = due_by_card_id[card_id]
        if level == "A1":
            assert 1 <= due <= 10_000
        if level == "B1":
            assert 20_001 <= due <= 30_000
        if level == "B2":
            assert 30_001 <= due <= 40_000


def test_skips_existing_duplicate_keys_inside_oxford_deck(tmp_path: Path) -> None:
    """Заметки с уже существующим `слово + часть речи` не загружаются повторно."""
    client = FakeAnkiClient(model_exists=True, existing_keys=("word1 | noun",))
    entries = tuple(_entry(index) for index in range(1, 6))

    result = upload_entries_to_anki(
        entries,
        _options(),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=FakeFetcher(),
        client=client,
    )

    assert len(client.added_notes) == 4
    assert result.created_note_count == 4
    assert result.skipped_duplicate_count == 1
    assert all(note["fields"][DEDUP_FIELD] != "word1 | noun" for note in client.added_notes)


def test_backfills_legacy_notes_without_dedupe_key_before_duplicate_scan(
    tmp_path: Path,
) -> None:
    """Старые заметки без `dedupe_key` не дают повторно загрузить то же слово."""
    client = FakeAnkiClient(
        model_exists=True,
        existing_note_fields=(
            {
                DEDUP_FIELD: "",
                "word": "word1",
                "part_of_speech": "noun",
            },
        ),
    )

    result = upload_entries_to_anki(
        (_entry(1), _entry(2)),
        _options(),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=FakeFetcher(),
        client=client,
    )

    assert client.note_field_updates == [(1, {DEDUP_FIELD: "word1 | noun"})]
    assert len(client.added_notes) == 1
    assert result.skipped_duplicate_count == 1


def test_skips_duplicates_inside_current_upload(tmp_path: Path) -> None:
    """Дубль в одном выбранном диапазоне не отправляется в Anki."""
    client = FakeAnkiClient(model_exists=True)
    entries = (_entry(1, word="work", pos="noun"), _entry(2, word="work", pos="noun"))

    result = upload_entries_to_anki(
        entries,
        _options(),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=FakeFetcher(),
        client=client,
    )

    assert len(client.added_notes) == 1
    assert result.skipped_duplicate_count == 1


def test_new_card_order_is_required_for_created_cards(tmp_path: Path) -> None:
    """Загрузка не должна тихо придумывать порядок карточек вместо сервиса."""
    client = FakeAnkiClient(model_exists=True)
    entry = replace(_entry(1), card_due_positions=())

    with pytest.raises(BuildError, match="Порядок новых карточек"):
        upload_entries_to_anki(
            (entry,),
            _options(),
            cache=LocalCache(tmp_path / "cache"),
            fetcher=FakeFetcher(),
            client=client,
        )


def test_reuses_audio_cache_on_second_upload(tmp_path: Path) -> None:
    """Повторная загрузка использует аудио из локального кэша."""
    fetcher = FakeFetcher()
    entries = tuple(_entry(index) for index in range(1, 6))
    cache = LocalCache(tmp_path / "cache")

    upload_entries_to_anki(
        entries,
        _options(),
        cache=cache,
        fetcher=fetcher,
        client=FakeAnkiClient(model_exists=True),
    )
    second = upload_entries_to_anki(
        entries,
        _options(subdeck_name="Second"),
        cache=cache,
        fetcher=fetcher,
        client=FakeAnkiClient(model_exists=True),
    )

    assert second.cache_stats.audio_hits == 5
    assert len(fetcher.calls) == 5


def test_force_refresh_redownloads_audio_cache_on_second_upload(tmp_path: Path) -> None:
    """Принудительное обновление заново скачивает выбранное аудио."""
    fetcher = FakeFetcher()
    entries = tuple(_entry(index) for index in range(1, 6))
    cache = LocalCache(tmp_path / "cache")

    upload_entries_to_anki(
        entries,
        _options(),
        cache=cache,
        fetcher=fetcher,
        client=FakeAnkiClient(model_exists=True),
    )
    second = upload_entries_to_anki(
        entries,
        _options(subdeck_name="Second", force_refresh=True),
        cache=cache,
        fetcher=fetcher,
        client=FakeAnkiClient(model_exists=True),
    )

    assert second.cache_stats.audio_hits == 0
    assert second.cache_stats.audio_misses == 5
    assert len(fetcher.calls) == 10


def test_existing_model_is_migrated_from_legacy_fields(tmp_path: Path) -> None:
    """Лишние поля IPA и аудио удаляются из существующей модели."""
    legacy_fields = (
        "dedupe_key",
        "word",
        "part_of_speech",
        "entry_url",
        "cefr",
        "ipa_british",
        "ipa_american",
        "audio_british",
        "audio_american",
        "selected_audio",
        "definitions_html",
        "examples_masked_html",
        "examples_full_html",
        "synonyms_html",
        "source_name",
        "source_version",
        "build_version",
    )
    client = FakeAnkiClient(model_exists=True, field_names=legacy_fields)

    upload_entries_to_anki(
        (_entry(1),),
        _options(subdeck_name="Migrated"),
        cache=LocalCache(tmp_path / "cache"),
        fetcher=FakeFetcher(),
        client=client,
    )

    assert client.field_names == tuple(FIELD_NAMES)
    assert "ipa_british" not in client.field_names
    assert "ipa_american" not in client.field_names
    assert "audio_british" not in client.field_names
    assert "audio_american" not in client.field_names
    assert "selected_audio" not in client.field_names
    assert client.updated_templates is True
    assert client.updated_styling is True


def test_existing_model_with_wrong_templates_fails_fast(tmp_path: Path) -> None:
    """Существующая модель с другим числом карточек не используется молча."""
    client = FakeAnkiClient(
        model_exists=True,
        templates={"Word -> Meaning": {"Front": "{{word}}", "Back": "{{definitions_html}}"}},
    )

    with pytest.raises(AnkiConnectError, match="карточки отличаются"):
        upload_entries_to_anki(
            (_entry(1),),
            _options(),
            cache=LocalCache(tmp_path / "cache"),
            fetcher=FakeFetcher(),
            client=client,
        )
