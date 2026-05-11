"""Скрытие примеров без угадывания форм слова."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from bs4.element import Tag

MASK_CLASSES = {"cl", "eb"}
HIDDEN_WHOLE_EXAMPLE = "<mark>[example hidden]</mark>"
SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([,.;:!?])")
WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class MaskedExampleResult:
    """Скрытый пример и размер скрытого фрагмента."""

    html: str
    hidden_word_count: int | None


def mask_marked_example_result(example_node: Tag, word: str) -> MaskedExampleResult:
    """Скрыть пример и вернуть, сколько слов спрятано явной Oxford-разметкой."""
    parts: list[str] = []
    hidden_word_count = 0

    for child in example_node.children:
        rendered, count = _render_node(child, word)
        parts.append(rendered)
        hidden_word_count += count

    if hidden_word_count == 0:
        return MaskedExampleResult(HIDDEN_WHOLE_EXAMPLE, None)
    return MaskedExampleResult(_normalize_html_spacing("".join(parts)), hidden_word_count)


def _render_node(node: object, word: str) -> tuple[str, int]:
    """Рекурсивно отрендерить узел примера."""
    if isinstance(node, str):
        return html.escape(node), 0
    if not isinstance(node, Tag):
        return "", 0

    if _is_mask_node(node, word):
        return "<mark>[...]</mark>", _hidden_word_count(node.get_text(" ", strip=True))

    parts: list[str] = []
    hidden_word_count = 0
    for child in node.children:
        rendered, count = _render_node(child, word)
        parts.append(rendered)
        hidden_word_count += count
    return "".join(parts), hidden_word_count


def _hidden_word_count(value: str) -> int:
    """Посчитать, сколько слов скрывает Oxford-разметка."""
    return max(1, len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?", value)))


def _normalize_html_spacing(value: str) -> str:
    """Убрать пробелы, появившиеся на границах HTML-разметки Oxford."""
    collapsed = WHITESPACE.sub(" ", value).strip()
    return SPACE_BEFORE_PUNCTUATION.sub(r"\1", collapsed)


def _is_mask_node(node: Tag, word: str) -> bool:
    """Проверить, помечен ли узел Oxford как скрываемое слово или выражение."""
    raw_classes = node.get("class")
    if raw_classes is None:
        classes: set[str] = set()
    elif isinstance(raw_classes, str):
        classes = {raw_classes}
    else:
        classes = {str(item) for item in raw_classes}
    if not classes.intersection(MASK_CLASSES):
        return False
    return word.casefold() in node.get_text(" ", strip=True).casefold()
