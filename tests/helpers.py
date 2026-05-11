"""Помощники тестов."""

from __future__ import annotations

from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    """Прочитать HTML-фикстуру."""
    return (FIXTURES / name).read_text(encoding="utf-8")
