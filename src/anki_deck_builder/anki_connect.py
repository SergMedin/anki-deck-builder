"""Загрузка Oxford-заметок в локальный Anki через AnkiConnect."""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

import requests

from anki_deck_builder.cache import LocalCache
from anki_deck_builder.errors import AnkiConnectError, BuildError
from anki_deck_builder.http_client import Fetcher
from anki_deck_builder.models import (
    BUILD_VERSION,
    BuildOptions,
    BuildResult,
    CacheStats,
    NormalizedEntry,
)
from anki_deck_builder.preview import (
    limited_senses,
    render_definitions_html,
    render_examples_html,
    render_synonyms_html,
    selected_audio_url,
    validate_entry_for_options,
)
from anki_deck_builder.url_utils import canonicalize_media_url

ANKI_CONNECT_URL = "http://127.0.0.1:8765"
ANKI_CONNECT_VERSION = 6
ENGLISH_DECK_NAME = "English"
OXFORD_DECK_NAME = "Oxford 5000"
ROOT_DECK_NAME = "English::Oxford 5000"
MODEL_NAME = "Oxford 5000 English-English"
CARD_COUNT_PER_NOTE = 2
DEDUP_FIELD = "dedupe_key"

FIELD_NAMES = [
    DEDUP_FIELD,
    "word",
    "part_of_speech",
    "entry_url",
    "cefr",
    "ipa",
    "audio",
    "definitions_html",
    "examples_masked_html",
    "examples_full_html",
    "synonyms_html",
    "source_name",
    "source_version",
    "build_version",
]

FIELD_SOURCE_CANDIDATES = {
    "ipa": ("selected_ipa", "ipa_american", "ipa_british"),
    "audio": ("selected_audio", "audio_american", "audio_british"),
}

CSS = """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-size: 19px;
  line-height: 1.28;
  text-align: center;
  color: #1f2933;
  background: #ffffff;
}
.card.nightMode,
.night_mode .card {
  color: #e8edf2;
  background: #111827;
}
@media (prefers-color-scheme: dark) {
  .card {
    color: #e8edf2;
    background: #111827;
  }
}
.note {
  max-width: 36rem;
  margin: 0 auto;
  padding: 0.2rem 0;
}
.headword {
  font-size: 2.05rem;
  line-height: 1.05;
  margin: 0 0 0.25rem;
  font-weight: 700;
}
.meta,
.ipa,
.source {
  color: #667085;
}
.card.nightMode .meta,
.card.nightMode .ipa,
.card.nightMode .source,
.night_mode .card .meta,
.night_mode .card .ipa,
.night_mode .card .source {
  color: #a8b3c2;
}
@media (prefers-color-scheme: dark) {
  .meta,
  .ipa,
  .source {
    color: #a8b3c2;
  }
}
.meta {
  margin: 0 0 0.45rem;
  font-size: 0.78rem;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.ipa {
  margin: 0.2rem 0 0.3rem;
  font-size: 1.05rem;
  font-style: italic;
}
.sound {
  margin: 0.2rem 0 0.45rem;
}
.block {
  margin: 0.58rem 0 0;
}
.definition,
.example,
.synonyms {
  text-align: center;
}
.sense-list {
  display: inline-block;
  max-width: 100%;
  margin: 0.22rem auto 0;
  padding-left: 1.25rem;
  text-align: left;
}
.definition-list {
  list-style-position: outside;
}
.example-list,
.synonyms-list {
  list-style: none;
  padding-left: 0;
}
.sense-list li {
  margin: 0.12rem 0;
}
.empty,
.sense-number {
  color: #98a2b3;
}
.card.nightMode .empty,
.card.nightMode .sense-number,
.night_mode .card .empty,
.night_mode .card .sense-number {
  color: #7d8998;
}
@media (prefers-color-scheme: dark) {
  .empty,
  .sense-number {
    color: #7d8998;
  }
}
.label {
  color: #0f766e;
  font-weight: 700;
}
.card.nightMode .label,
.night_mode .card .label {
  color: #5eead4;
}
@media (prefers-color-scheme: dark) {
  .label {
    color: #5eead4;
  }
}
.example {
  color: #344054;
}
.example-list li {
  font-style: italic;
}
.synonyms {
  color: #667085;
  font-size: 0.93rem;
}
.card.nightMode .example,
.night_mode .card .example {
  color: #cbd5e1;
}
.card.nightMode .synonyms,
.night_mode .card .synonyms {
  color: #a8b3c2;
}
@media (prefers-color-scheme: dark) {
  .example {
    color: #cbd5e1;
  }
  .synonyms {
    color: #a8b3c2;
  }
}
.source {
  margin-top: 0.8rem;
  font-size: 0.78rem;
}
mark {
  background: #fff0a8;
  color: inherit;
  border-radius: 0.22rem;
  padding: 0 0.22rem;
}
.card.nightMode mark,
.night_mode .card mark {
  background: rgba(250, 204, 21, 0.24);
}
@media (prefers-color-scheme: dark) {
  mark {
    background: rgba(250, 204, 21, 0.24);
  }
}
a {
  color: #2563eb;
}
.card.nightMode a,
.night_mode .card a {
  color: #93c5fd;
}
@media (prefers-color-scheme: dark) {
  a {
    color: #93c5fd;
  }
}
hr#answer {
  border: 0;
  border-top: 1px solid rgba(102, 112, 133, 0.28);
  margin: 0.8rem 0;
}
"""

CARD_TEMPLATES: list[dict[str, str]] = [
    {
        "Name": "Word -> Meaning",
        "Front": """
<section class="note card-front">
  <h1 class="headword">{{word}}</h1>
  <p class="meta">{{part_of_speech}} · {{cefr}}</p>
  <p class="ipa">{{ipa}}</p>
  <p class="sound">{{audio}}</p>
  {{#examples_full_html}}
  <div class="block example"><span class="label">Ex.:</span> {{examples_full_html}}</div>
  {{/examples_full_html}}
</section>
""",
        "Back": """
{{FrontSide}}
<hr id=answer>
<section class="note card-back">
  <div class="block definition">{{definitions_html}}</div>
  {{#synonyms_html}}
  <div class="block synonyms"><span class="label">Syn.:</span> {{synonyms_html}}</div>
  {{/synonyms_html}}
  <p class="source"><a href="{{entry_url}}">Oxford</a></p>
</section>
""",
    },
    {
        "Name": "Meaning -> Word",
        "Front": """
<section class="note card-front">
  <div class="block definition">{{definitions_html}}</div>
  <p class="meta">{{part_of_speech}} · {{cefr}}</p>
  {{#examples_masked_html}}
  <div class="block example"><span class="label">Ex.:</span> {{examples_masked_html}}</div>
  {{/examples_masked_html}}
</section>
""",
        "Back": """
{{FrontSide}}
<hr id=answer>
<section class="note card-back">
  <h1 class="headword">{{word}}</h1>
  <p class="ipa">{{ipa}}</p>
  <p class="sound">{{audio}}</p>
  {{#examples_full_html}}
  <div class="block example"><span class="label">Ex.:</span> {{examples_full_html}}</div>
  {{/examples_full_html}}
  {{#synonyms_html}}
  <div class="block synonyms"><span class="label">Syn.:</span> {{synonyms_html}}</div>
  {{/synonyms_html}}
  <p class="source"><a href="{{entry_url}}">Oxford</a></p>
</section>
""",
    },
]


@dataclass(frozen=True)
class AnkiUploadContext:
    """Зависимости одной загрузки в Anki."""

    options: BuildOptions
    cache: LocalCache
    fetcher: Fetcher
    client: AnkiClient
    stats: CacheStats


@dataclass(frozen=True)
class CardOrderItem:
    """Карточка, которую нужно поставить в очередь новых по CEFR-блоку."""

    card_id: int
    due_position: int


class AnkiClient(Protocol):
    """Минимальный контракт клиента AnkiConnect."""

    def version(self) -> int:
        """Вернуть версию AnkiConnect."""

    def deck_names(self) -> tuple[str, ...]:
        """Вернуть имена колод Anki."""

    def create_deck(self, deck_name: str) -> None:
        """Создать колоду, если ее еще нет."""

    def model_names(self) -> tuple[str, ...]:
        """Вернуть имена типов заметок."""

    def model_field_names(self, model_name: str) -> tuple[str, ...]:
        """Вернуть поля типа заметки."""

    def add_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Добавить поле в тип заметки."""

    def rename_model_field(self, model_name: str, old_name: str, new_name: str) -> None:
        """Переименовать поле типа заметки."""

    def remove_model_field(self, model_name: str, field_name: str) -> None:
        """Удалить поле из типа заметки."""

    def reposition_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Переместить поле в типе заметки."""

    def model_templates(self, model_name: str) -> dict[str, dict[str, str]]:
        """Вернуть шаблоны карточек типа заметки."""

    def update_model_templates(self) -> None:
        """Обновить шаблоны карточек Oxford 5000."""

    def update_model_styling(self) -> None:
        """Обновить CSS типа заметки Oxford 5000."""

    def create_model(self) -> None:
        """Создать тип заметки Oxford 5000."""

    def find_notes(self, query: str) -> tuple[int, ...]:
        """Найти заметки по запросу Anki."""

    def notes_info(self, note_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть сведения о заметках."""

    def cards_info(self, card_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть сведения о карточках."""

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        """Обновить поля существующей заметки."""

    def set_specific_value_of_card(
        self,
        card_id: int,
        keys: tuple[str, ...],
        new_values: tuple[int | str, ...],
        *,
        warning_check: bool = False,
    ) -> tuple[bool, ...]:
        """Установить техническое значение карточки Anki."""

    def store_media_file(self, filename: str, path: Path) -> None:
        """Сохранить медиафайл в коллекции Anki."""

    def add_notes(self, notes: tuple[dict[str, Any], ...]) -> tuple[int | None, ...]:
        """Добавить заметки и вернуть их идентификаторы."""


class AnkiConnectClient:
    """Тонкий JSON-клиент AnkiConnect v6."""

    def __init__(self, url: str = ANKI_CONNECT_URL, *, timeout_seconds: int = 10) -> None:
        self.url = url
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()

    def invoke(self, action: str, params: dict[str, Any] | None = None) -> object:
        """Вызвать действие AnkiConnect и вернуть поле `result`."""
        payload = {
            "action": action,
            "version": ANKI_CONNECT_VERSION,
            "params": params or {},
        }
        try:
            response = self.session.post(self.url, json=payload, timeout=self.timeout_seconds)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as error:
            raise AnkiConnectError(
                "Не удалось подключиться к AnkiConnect. "
                "Проверьте, что Anki запущена и дополнение AnkiConnect установлено.",
            ) from error
        except ValueError as error:
            raise AnkiConnectError("AnkiConnect вернул невалидный JSON") from error

        if not isinstance(data, dict) or "error" not in data or "result" not in data:
            raise AnkiConnectError("AnkiConnect вернул ответ неизвестной структуры")
        if data["error"] is not None:
            raise AnkiConnectError(f"AnkiConnect сообщил ошибку: {data['error']}")
        return data["result"]

    def version(self) -> int:
        """Вернуть версию AnkiConnect."""
        result = self.invoke("version")
        if not isinstance(result, int):
            raise AnkiConnectError("AnkiConnect вернул неверный формат версии")
        return result

    def deck_names(self) -> tuple[str, ...]:
        """Вернуть имена колод Anki."""
        return tuple(str(item) for item in cast("list[str]", self.invoke("deckNames")))

    def create_deck(self, deck_name: str) -> None:
        """Создать колоду, если ее еще нет."""
        self.invoke("createDeck", {"deck": deck_name})

    def model_names(self) -> tuple[str, ...]:
        """Вернуть имена типов заметок."""
        return tuple(str(item) for item in cast("list[str]", self.invoke("modelNames")))

    def model_field_names(self, model_name: str) -> tuple[str, ...]:
        """Вернуть поля типа заметки."""
        result = self.invoke("modelFieldNames", {"modelName": model_name})
        return tuple(str(item) for item in cast("list[str]", result))

    def add_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Добавить поле в тип заметки."""
        self.invoke(
            "modelFieldAdd",
            {
                "modelName": model_name,
                "fieldName": field_name,
                "index": index,
            },
        )

    def rename_model_field(self, model_name: str, old_name: str, new_name: str) -> None:
        """Переименовать поле типа заметки."""
        self.invoke(
            "modelFieldRename",
            {
                "modelName": model_name,
                "oldFieldName": old_name,
                "newFieldName": new_name,
            },
        )

    def remove_model_field(self, model_name: str, field_name: str) -> None:
        """Удалить поле из типа заметки."""
        self.invoke("modelFieldRemove", {"modelName": model_name, "fieldName": field_name})

    def reposition_model_field(self, model_name: str, field_name: str, index: int) -> None:
        """Переместить поле в типе заметки."""
        self.invoke(
            "modelFieldReposition",
            {
                "modelName": model_name,
                "fieldName": field_name,
                "index": index,
            },
        )

    def model_templates(self, model_name: str) -> dict[str, dict[str, str]]:
        """Вернуть шаблоны карточек типа заметки."""
        result = self.invoke("modelTemplates", {"modelName": model_name})
        raw_templates = cast("dict[str, dict[str, str]]", result)
        return {
            str(name): {
                "Front": str(template["Front"]),
                "Back": str(template["Back"]),
            }
            for name, template in raw_templates.items()
        }

    def create_model(self) -> None:
        """Создать тип заметки Oxford 5000."""
        self.invoke(
            "createModel",
            {
                "modelName": MODEL_NAME,
                "inOrderFields": FIELD_NAMES,
                "css": CSS,
                "cardTemplates": CARD_TEMPLATES,
                "isCloze": False,
            },
        )

    def update_model_templates(self) -> None:
        """Обновить шаблоны карточек Oxford 5000."""
        self.invoke(
            "updateModelTemplates",
            {
                "model": {
                    "name": MODEL_NAME,
                    "templates": {
                        template["Name"]: {
                            "Front": template["Front"],
                            "Back": template["Back"],
                        }
                        for template in CARD_TEMPLATES
                    },
                },
            },
        )

    def update_model_styling(self) -> None:
        """Обновить CSS типа заметки Oxford 5000."""
        self.invoke("updateModelStyling", {"model": {"name": MODEL_NAME, "css": CSS}})

    def find_notes(self, query: str) -> tuple[int, ...]:
        """Найти заметки по запросу Anki."""
        result = self.invoke("findNotes", {"query": query})
        return tuple(int(item) for item in cast("list[int]", result))

    def notes_info(self, note_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть сведения о заметках."""
        if not note_ids:
            return ()
        result = self.invoke("notesInfo", {"notes": list(note_ids)})
        return tuple(cast("list[dict[str, Any]]", result))

    def cards_info(self, card_ids: tuple[int, ...]) -> tuple[dict[str, Any], ...]:
        """Вернуть сведения о карточках."""
        if not card_ids:
            return ()
        result = self.invoke("cardsInfo", {"cards": list(card_ids)})
        return tuple(cast("list[dict[str, Any]]", result))

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        """Обновить поля существующей заметки."""
        self.invoke("updateNoteFields", {"note": {"id": note_id, "fields": fields}})

    def set_specific_value_of_card(
        self,
        card_id: int,
        keys: tuple[str, ...],
        new_values: tuple[int | str, ...],
        *,
        warning_check: bool = False,
    ) -> tuple[bool, ...]:
        """Установить техническое значение карточки Anki."""
        result = self.invoke(
            "setSpecificValueOfCard",
            {
                "card": card_id,
                "keys": list(keys),
                "newValues": list(new_values),
                "warning_check": warning_check,
            },
        )
        statuses: list[bool] = []
        for item in cast("list[object]", result):
            if isinstance(item, bool):
                statuses.append(item)
            elif isinstance(item, list | tuple) and item and isinstance(item[0], bool):
                statuses.append(item[0])
            else:
                statuses.append(False)
        return tuple(statuses)

    def store_media_file(self, filename: str, path: Path) -> None:
        """Сохранить медиафайл в коллекции Anki."""
        self.invoke("storeMediaFile", {"filename": filename, "path": str(path.resolve())})

    def add_notes(self, notes: tuple[dict[str, Any], ...]) -> tuple[int | None, ...]:
        """Добавить заметки и вернуть их идентификаторы."""
        if not notes:
            return ()
        result = self.invoke("addNotes", {"notes": list(notes)})
        raw_ids = cast("list[int | None]", result)
        return tuple(None if item is None else int(item) for item in raw_ids)


def full_deck_name(subdeck_name: str) -> str:
    """Вернуть полное имя подколоды English::Oxford 5000."""
    stripped = subdeck_name.strip()
    if not stripped:
        raise BuildError("Имя подколоды Anki не должно быть пустым")
    if stripped == ROOT_DECK_NAME or stripped.startswith(f"{ROOT_DECK_NAME}::"):
        return stripped
    if stripped == OXFORD_DECK_NAME:
        return ROOT_DECK_NAME
    if stripped.startswith(f"{OXFORD_DECK_NAME}::"):
        return f"{ROOT_DECK_NAME}{stripped[len(OXFORD_DECK_NAME) :]}"
    return f"{ROOT_DECK_NAME}::{stripped}"


def duplicate_key(word: str, part_of_speech: str) -> str:
    """Построить ключ дубля по слову и части речи."""
    return f"{word.strip().casefold()} | {part_of_speech.strip().casefold()}"


def _sound_ref(filename: str) -> str:
    """Вернуть Anki-ссылку на аудио."""
    return f"[sound:{filename}]"


def selected_ipa(entry: NormalizedEntry, options: BuildOptions) -> str:
    """Вернуть IPA выбранного варианта английского."""
    match options.english_variant:
        case "british":
            return entry.ipa_british
        case "american":
            return entry.ipa_american
        case _:
            raise BuildError(f"Неизвестный вариант английского: {options.english_variant}")


def _quote_search_value(value: str) -> str:
    """Экранировать значение для простого запроса Anki."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _field_value(fields: dict[str, dict[str, Any]], name: str) -> str:
    """Достать строковое значение поля Anki."""
    field = fields.get(name)
    return str(field.get("value", "")) if field else ""


def _expected_templates() -> dict[str, dict[str, str]]:
    """Вернуть ожидаемые шаблоны карточек AnkiConnect."""
    return {
        template["Name"]: {"Front": template["Front"], "Back": template["Back"]}
        for template in CARD_TEMPLATES
    }


def _ensure_desired_fields_exist(client: AnkiClient) -> None:
    """Добавить или переименовать поля, которые нужны текущему контракту."""
    fields = list(client.model_field_names(MODEL_NAME))
    for index, field_name in enumerate(FIELD_NAMES):
        if field_name in fields:
            continue
        source_name = next(
            (
                candidate
                for candidate in FIELD_SOURCE_CANDIDATES.get(field_name, ())
                if candidate in fields
            ),
            "",
        )
        if source_name:
            client.rename_model_field(MODEL_NAME, source_name, field_name)
            fields[fields.index(source_name)] = field_name
            continue
        client.add_model_field(MODEL_NAME, field_name, index)
        fields = list(client.model_field_names(MODEL_NAME))


def _remove_extra_fields(client: AnkiClient) -> None:
    """Удалить поля, которых больше нет в контракте модели."""
    for field_name in client.model_field_names(MODEL_NAME):
        if field_name not in FIELD_NAMES:
            client.remove_model_field(MODEL_NAME, field_name)


def _reposition_fields(client: AnkiClient) -> None:
    """Выставить порядок полей по контракту."""
    for index, field_name in enumerate(FIELD_NAMES):
        fields = list(client.model_field_names(MODEL_NAME))
        if field_name not in fields:
            raise AnkiConnectError(f"В типе заметки `{MODEL_NAME}` нет поля `{field_name}`")
        if fields.index(field_name) != index:
            client.reposition_model_field(MODEL_NAME, field_name, index)


def _sync_existing_model(client: AnkiClient) -> None:
    """Привести существующий тип заметки к текущему контракту проекта."""
    templates = client.model_templates(MODEL_NAME)
    if set(templates) != set(_expected_templates()):
        raise AnkiConnectError(
            f"Тип заметки `{MODEL_NAME}` уже существует, но его карточки отличаются "
            "от контракта проекта",
        )

    _ensure_desired_fields_exist(client)
    client.update_model_styling()
    client.update_model_templates()
    _remove_extra_fields(client)
    _reposition_fields(client)

    if client.model_field_names(MODEL_NAME) != tuple(FIELD_NAMES):
        raise AnkiConnectError(
            f"Тип заметки `{MODEL_NAME}` уже существует, но его поля отличаются "
            "от контракта проекта",
        )
    if client.model_templates(MODEL_NAME) != _expected_templates():
        raise AnkiConnectError(
            f"Тип заметки `{MODEL_NAME}` уже существует, но его шаблоны отличаются "
            "от контракта проекта",
        )


def _oxford_deck_names(client: AnkiClient) -> tuple[str, ...]:
    """Вернуть корневую Oxford-колоду и ее подколоды."""
    return tuple(
        name
        for name in client.deck_names()
        if name == ROOT_DECK_NAME or name.startswith(f"{ROOT_DECK_NAME}::")
    )


def _oxford_note_ids(client: AnkiClient) -> tuple[int, ...]:
    """Найти все заметки проекта внутри дерева Oxford 5000."""
    note_ids: list[int] = []
    for deck_name in _oxford_deck_names(client):
        query = f"deck:{_quote_search_value(deck_name)} note:{_quote_search_value(MODEL_NAME)}"
        note_ids.extend(client.find_notes(query))
    return tuple(dict.fromkeys(note_ids))


def _backfill_dedupe_keys(client: AnkiClient) -> None:
    """Заполнить ключи дублей у заметок, созданных старой версией модели."""
    note_ids = _oxford_note_ids(client)
    note_infos = client.notes_info(note_ids)
    if len(note_infos) != len(note_ids):
        raise AnkiConnectError("AnkiConnect вернул неверное число заметок для миграции дублей")

    for note_id, info in zip(note_ids, note_infos, strict=True):
        fields = cast("dict[str, dict[str, Any]]", info.get("fields", {}))
        if _field_value(fields, DEDUP_FIELD):
            continue
        word = html.unescape(_field_value(fields, "word"))
        part_of_speech = html.unescape(_field_value(fields, "part_of_speech"))
        if not word or not part_of_speech:
            raise AnkiConnectError("Не удалось заполнить ключ дубля для старой заметки")
        client.update_note_fields(note_id, {DEDUP_FIELD: duplicate_key(word, part_of_speech)})


def _ensure_deck_and_model(client: AnkiClient, deck_name: str) -> None:
    """Создать корневую колоду, подколоду и тип заметки."""
    version = client.version()
    if version < ANKI_CONNECT_VERSION:
        raise AnkiConnectError(f"Нужен AnkiConnect v6, получена версия {version}")

    client.create_deck(ENGLISH_DECK_NAME)
    client.create_deck(ROOT_DECK_NAME)
    client.create_deck(deck_name)

    model_names = client.model_names()
    if MODEL_NAME not in model_names:
        client.create_model()
        return

    _sync_existing_model(client)
    _backfill_dedupe_keys(client)


def _existing_duplicate_keys(client: AnkiClient) -> set[str]:
    """Собрать ключи дублей из корневой колоды Oxford 5000 и подколод."""
    keys: set[str] = set()
    for info in client.notes_info(_oxford_note_ids(client)):
        fields = cast("dict[str, dict[str, Any]]", info.get("fields", {}))
        value = _field_value(fields, DEDUP_FIELD)
        if not value:
            word = html.unescape(_field_value(fields, "word"))
            part_of_speech = html.unescape(_field_value(fields, "part_of_speech"))
            value = duplicate_key(word, part_of_speech) if word and part_of_speech else ""
        if value:
            keys.add(value)
    return keys


def _audio_file_for_entry(entry: NormalizedEntry, context: AnkiUploadContext) -> str:
    """Скачать или переиспользовать выбранное аудио и отправить его в Anki."""
    options = context.options
    if not options.include_audio:
        return ""

    audio_url = canonicalize_media_url(selected_audio_url(entry, options))
    cached_path = None
    if not options.force_refresh:
        cached_path = context.cache.load_audio_path(audio_url, options.english_variant)
    if cached_path is None:
        context.stats.audio_misses += 1
        result = context.fetcher.fetch_bytes(audio_url)
        canonicalize_media_url(result.final_url)
        cached_path = context.cache.save_audio(audio_url, options.english_variant, result.content)
    else:
        context.stats.audio_hits += 1

    filename = context.cache.audio_filename(audio_url, options.english_variant)
    context.client.store_media_file(filename, cached_path)
    return filename


def _fields_for_entry(entry: NormalizedEntry, context: AnkiUploadContext) -> dict[str, str]:
    """Построить поля Anki для одной записи."""
    options = context.options
    validate_entry_for_options(entry, options)
    audio_filename = _audio_file_for_entry(entry, context)
    selected_audio = _sound_ref(audio_filename) if audio_filename else ""
    senses = limited_senses(entry, options)
    synonyms_html = render_synonyms_html(senses) if options.include_synonyms else ""

    return {
        DEDUP_FIELD: duplicate_key(entry.word, entry.part_of_speech),
        "word": html.escape(entry.word),
        "part_of_speech": html.escape(entry.part_of_speech),
        "entry_url": html.escape(entry.canonical_entry_url),
        "cefr": html.escape(entry.cefr),
        "ipa": html.escape(selected_ipa(entry, options)),
        "audio": selected_audio,
        "definitions_html": render_definitions_html(senses),
        "examples_masked_html": render_examples_html(senses, masked=True),
        "examples_full_html": render_examples_html(senses, masked=False),
        "synonyms_html": synonyms_html,
        "source_name": html.escape(entry.source_name),
        "source_version": html.escape(entry.source_version),
        "build_version": html.escape(BUILD_VERSION),
    }


def _note_payload(
    entry: NormalizedEntry,
    deck_name: str,
    context: AnkiUploadContext,
) -> dict[str, Any]:
    """Подготовить JSON заметки для AnkiConnect."""
    return {
        "deckName": deck_name,
        "modelName": MODEL_NAME,
        "fields": _fields_for_entry(entry, context),
        "options": {
            "allowDuplicate": False,
            "duplicateScope": "deck",
            "duplicateScopeOptions": {
                "deckName": ROOT_DECK_NAME,
                "checkChildren": True,
                "checkAllModels": False,
            },
        },
        "tags": ["anki-deck-builder"],
    }


def _validate_card_due_positions(
    entries: tuple[NormalizedEntry, ...],
) -> tuple[NormalizedEntry, ...]:
    """Проверить, что сервис заранее назначил порядок всех новых карточек."""
    seen_positions: set[int] = set()
    for entry in entries:
        if len(entry.card_due_positions) != CARD_COUNT_PER_NOTE:
            raise BuildError("Порядок новых карточек должен быть рассчитан до загрузки в Anki")
        for due_position in entry.card_due_positions:
            if due_position <= 0:
                raise BuildError("Порядок новых карточек должен быть положительным числом")
            if due_position in seen_positions:
                raise BuildError("Порядок новых карточек содержит повторяющиеся позиции")
            seen_positions.add(due_position)
    return entries


def _created_card_items(
    client: AnkiClient,
    note_ids: tuple[int, ...],
    entries: tuple[NormalizedEntry, ...],
) -> tuple[CardOrderItem, ...]:
    """Вернуть созданные карточки вместе с назначенными due-позициями."""
    if not note_ids:
        return ()

    note_infos = client.notes_info(note_ids)
    if len(note_infos) != len(note_ids):
        raise AnkiConnectError("AnkiConnect вернул неверное число результатов notesInfo")
    if len(entries) != len(note_ids):
        raise AnkiConnectError("AnkiConnect получил неверное число записей для порядка карточек")

    items: list[CardOrderItem] = []
    for note_info, entry in zip(note_infos, entries, strict=True):
        raw_cards = note_info.get("cards", ())
        cards = tuple(int(card_id) for card_id in cast("list[int]", raw_cards))
        if len(cards) != len(entry.card_due_positions):
            raise AnkiConnectError("AnkiConnect вернул неверное число карточек заметки")
        items.extend(
            CardOrderItem(card_id=card_id, due_position=due_position)
            for card_id, due_position in zip(cards, entry.card_due_positions, strict=True)
        )
    return tuple(items)


def _reposition_created_cards(
    client: AnkiClient,
    note_ids: tuple[int, ...],
    entries: tuple[NormalizedEntry, ...],
) -> None:
    """Назначить созданным новым карточкам стабильный порядок изучения."""
    items = _created_card_items(client, note_ids, entries)
    expected_due_by_card = {item.card_id: item.due_position for item in items}
    for item in items:
        updated = client.set_specific_value_of_card(
            item.card_id,
            ("due",),
            (item.due_position,),
            warning_check=True,
        )
        if updated != (True,):
            raise AnkiConnectError("AnkiConnect не смог выставить порядок новой карточки")

    card_infos = client.cards_info(tuple(expected_due_by_card))
    if len(card_infos) != len(expected_due_by_card):
        raise AnkiConnectError("AnkiConnect вернул неверное число карточек после перестановки")
    for card_info in card_infos:
        card_id = int(card_info.get("cardId", 0))
        due = int(card_info.get("due", 0))
        if due != expected_due_by_card.get(card_id):
            raise AnkiConnectError("AnkiConnect не подтвердил порядок новой карточки")


def upload_entries_to_anki(  # noqa: PLR0913
    entries: tuple[NormalizedEntry, ...],
    options: BuildOptions,
    *,
    cache: LocalCache,
    fetcher: Fetcher,
    client: AnkiClient | None = None,
    stats: CacheStats | None = None,
) -> BuildResult:
    """Загрузить нормализованные записи в локальную Anki-коллекцию."""
    if not entries:
        raise BuildError("Нет записей для загрузки в Anki")

    cache_stats = stats or CacheStats()
    anki_client = client or AnkiConnectClient()
    deck_name = full_deck_name(options.subdeck_name)
    _ensure_deck_and_model(anki_client, deck_name)
    existing_keys = _existing_duplicate_keys(anki_client)
    context = AnkiUploadContext(
        options=options,
        cache=cache,
        fetcher=fetcher,
        client=anki_client,
        stats=cache_stats,
    )

    seen_keys: set[str] = set()
    notes: list[dict[str, Any]] = []
    note_entries: list[NormalizedEntry] = []
    skipped_duplicates = 0
    for entry in entries:
        key = duplicate_key(entry.word, entry.part_of_speech)
        if key in existing_keys or key in seen_keys:
            skipped_duplicates += 1
            continue
        seen_keys.add(key)
        notes.append(_note_payload(entry, deck_name, context))
        note_entries.append(entry)

    note_entries_tuple = _validate_card_due_positions(tuple(note_entries))

    note_ids = anki_client.add_notes(tuple(notes))
    if len(note_ids) != len(notes):
        raise AnkiConnectError("AnkiConnect вернул неверное число результатов addNotes")

    created_ids = tuple(note_id for note_id in note_ids if note_id is not None)
    created_entries = tuple(
        entry
        for entry, note_id in zip(note_entries_tuple, note_ids, strict=True)
        if note_id is not None
    )
    _reposition_created_cards(anki_client, created_ids, created_entries)
    skipped_duplicates += sum(1 for note_id in note_ids if note_id is None)
    created_media_count = sum(
        1
        for note, note_id in zip(notes, note_ids, strict=True)
        if note_id is not None and note["fields"]["audio"]
    )

    return BuildResult(
        root_deck_name=ROOT_DECK_NAME,
        subdeck_name=deck_name,
        requested_note_count=len(entries),
        created_note_ids=created_ids,
        skipped_duplicate_count=skipped_duplicates,
        card_count=len(created_ids) * CARD_COUNT_PER_NOTE,
        media_count=created_media_count,
        cache_stats=cache_stats,
    )
