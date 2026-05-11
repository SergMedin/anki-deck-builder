"""Smoke-тест импорта для начального каркаса."""

import importlib


def test_package_imports() -> None:
    """Пакет импортируется до добавления продуктового поведения."""
    module = importlib.import_module("anki_deck_builder")

    assert module.__name__ == "anki_deck_builder"
