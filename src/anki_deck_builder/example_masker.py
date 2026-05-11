"""Скрытие примеров без угадывания форм слова."""

from __future__ import annotations

import html

from bs4.element import Tag

MASK_CLASSES = {"cl", "eb"}


def mask_marked_example(example_node: Tag, word: str) -> str:
    """Скрыть размеченную Oxford-фразу или весь пример целиком."""
    found_markup = False
    parts: list[str] = []

    for child in example_node.children:
        parts.append(_render_node(child, word, masked_parent=False))
        if isinstance(child, Tag) and _is_mask_node(child, word):
            found_markup = True

    if not found_markup:
        return "<mark>[example hidden]</mark>"
    return "".join(parts)


def _render_node(node: object, word: str, *, masked_parent: bool) -> str:
    """Рекурсивно отрендерить узел примера."""
    if isinstance(node, str):
        return "<mark>[...]</mark>" if masked_parent else html.escape(node)
    if not isinstance(node, Tag):
        return ""

    should_mask = masked_parent or _is_mask_node(node, word)
    return "".join(_render_node(child, word, masked_parent=should_mask) for child in node.children)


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


def render_list_html(items: tuple[str, ...] | list[str]) -> str:
    """Отрендерить HTML-список с экранированием значений."""
    if not items:
        return ""
    rendered = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    return f"<ol>{rendered}</ol>"


def render_masked_examples_html(examples: tuple[str, ...]) -> str:
    """Совместимый рендер для уже подготовленных masked HTML."""
    if not examples:
        return ""
    rendered = "".join(f"<li>{_normalize_legacy_placeholder(example)}</li>" for example in examples)
    return f"<ol>{rendered}</ol>"


def _normalize_legacy_placeholder(example: str) -> str:
    """Убрать старый русский плейсхолдер из кэшированных примеров."""
    return example.replace("[пример скрыт]", "[example hidden]")
