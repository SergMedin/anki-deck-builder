"""Нормализация HTML Oxford в устойчивую модель заметки."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup
from bs4.element import Tag

from anki_deck_builder.errors import NormalizationError
from anki_deck_builder.example_masker import mask_marked_example_result
from anki_deck_builder.models import (
    CatalogEntry,
    NormalizedEntry,
    RawDictionaryEntry,
    Sense,
    SenseExample,
)
from anki_deck_builder.url_utils import canonicalize_media_url

SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([,.;:!?])")


def _text(tag: Tag | None) -> str:
    """Вернуть очищенный текст HTML-узла."""
    if tag is None:
        return ""
    value = " ".join(tag.get_text(" ", strip=True).split())
    return SPACE_BEFORE_PUNCTUATION.sub(r"\1", value)


def _first_attr(tag: Tag | None, attr_name: str) -> str:
    """Вернуть строковый HTML-атрибут."""
    if tag is None:
        return ""
    value = tag.get(attr_name)
    return str(value) if value else ""


class OxfordHtmlNormalizer:
    """Парсер минимального HTML-контракта Oxford."""

    def normalize(self, raw: RawDictionaryEntry, catalog_entry: CatalogEntry) -> NormalizedEntry:
        """Преобразовать HTML Oxford в нормализованную запись."""
        soup = BeautifulSoup(raw.html, "html.parser")
        entry_root = soup.select_one("#entryContent div.entry")
        if not isinstance(entry_root, Tag):
            raise NormalizationError(
                f"В HTML нет корневой записи Oxford: {raw.canonical_entry_url}",
            )

        word = _text(entry_root.select_one(".webtop .headword")) or catalog_entry.word
        part_of_speech = (
            _text(entry_root.select_one(".webtop .pos")) or catalog_entry.part_of_speech
        )

        audio_british = self._audio_url(entry_root, ".pron-uk")
        audio_american = self._audio_url(entry_root, ".pron-us")
        senses = self._sense_data(entry_root, word)

        if not senses:
            raise NormalizationError(f"В записи Oxford нет определений: {raw.canonical_entry_url}")

        return NormalizedEntry(
            word=word,
            part_of_speech=part_of_speech,
            canonical_entry_url=raw.canonical_entry_url,
            cefr=catalog_entry.cefr,
            ipa_british=_text(entry_root.select_one(".phons_br .phon")),
            ipa_american=_text(entry_root.select_one(".phons_n_am .phon")),
            audio_british_url=audio_british,
            audio_american_url=audio_american,
            senses=senses,
        )

    def _audio_url(self, entry_root: Tag, selector: str) -> str:
        """Извлечь URL mp3 для варианта английского."""
        node = entry_root.select_one(selector)
        raw_url = _first_attr(node if isinstance(node, Tag) else None, "data-src-mp3")
        if not raw_url:
            return ""
        return canonicalize_media_url(raw_url)

    def _sense_data(
        self,
        entry_root: Tag,
        word: str,
    ) -> tuple[Sense, ...]:
        """Собрать определения, примеры и синонимы из основных senses."""
        senses: list[Sense] = []
        sense_lists = [
            node for node in entry_root.find_all("ol", class_="senses_multiple", recursive=False)
        ]
        if not sense_lists:
            sense_lists = [entry_root]

        for sense_list in sense_lists:
            for sense in sense_list.find_all("li", class_="sense"):
                if not isinstance(sense, Tag):
                    continue
                definition = _text(sense.find(class_="def"))
                if not definition:
                    continue
                synonyms = self._synonyms_from_sense(sense)
                senses.append(
                    Sense(
                        definition=definition,
                        examples=tuple(self._examples_from_sense(sense, word)),
                        synonyms=tuple(sorted(set(synonyms), key=synonyms.index)),
                    ),
                )
        return tuple(senses)

    def _examples_from_sense(self, sense: Tag, word: str) -> list[SenseExample]:
        """Извлечь прямые примеры sense без вложенных Language Bank."""
        result: list[SenseExample] = []
        for examples_list in sense.find_all("ul", class_="examples", recursive=False):
            for item in examples_list.find_all("li", recursive=False):
                if not isinstance(item, Tag):
                    continue
                example_node = item.find(class_="x") or item.find(class_="unx")
                if not isinstance(example_node, Tag):
                    continue
                example = _text(example_node)
                if example:
                    masked = mask_marked_example_result(example_node, word)
                    result.append(
                        SenseExample(
                            text=example,
                            masked_html=masked.html,
                            hidden_word_count=masked.hidden_word_count,
                        ),
                    )
        return result

    def _synonyms_from_sense(self, sense: Tag) -> list[str]:
        """Извлечь простые синонимы из разметки Oxford, если они есть."""
        candidates: list[str] = []
        for node in sense.select(".syn, .synonym, a[title*='synonym'] .xh"):
            if isinstance(node, Tag):
                value = _text(node)
                if value:
                    candidates.append(value)
        return candidates
