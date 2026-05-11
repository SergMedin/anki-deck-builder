"""Проверка документального контракта проекта."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_TEXT: dict[str, tuple[str, ...]] = {
    "README.md": (
        "docs/prd.md",
        "docs/system-design.md",
        "docs/acceptance-scenario.md",
        "docs/implementation-contract.md",
        "docs/non-goals.md",
        "docs/definition-of-done.md",
        "Chrome DevTools MCP",
        "just check",
    ),
    "AGENTS.md": (
        "docs/definition-of-done.md",
        "docs/acceptance-scenario.md",
        "docs/implementation-contract.md",
        "docs/non-goals.md",
        "Запасные реализации запрещены",
        "just check",
        "uv",
        "just",
    ),
    "docs/prd.md": (
        "docs/non-goals.md",
        "docs/system-design.md",
        "docs/acceptance-scenario.md",
        "docs/implementation-contract.md",
        "Oxford 5000 excluding Oxford 3000",
        "entry_url",
        ".cache/anki-deck-builder/",
        "Streamlit",
        "запасные реализации запрещены",
    ),
    "docs/system-design.md": (
        "word_catalog",
        "DictionaryProvider",
        "canonical_entry_url",
        "docs/implementation-contract.md",
        "entry_url",
        "Oxford 5000 excluding Oxford 3000",
        ".cache/anki-deck-builder/",
    ),
    "docs/acceptance-scenario.md": (
        "Приемочный сценарий V1",
        "10 новыми заметками",
        "20 карточками",
        "Upload to Anki",
        "English::Oxford 5000",
        "кэша",
    ),
    "docs/implementation-contract.md": (
        "DictionaryProvider",
        "canonical_entry_url",
        "Anki-контракт",
        "AnkiConnect v6",
        "dedupe_key",
        "запасные реализации запрещены",
        "Streamlit",
    ),
    "docs/definition-of-done.md": (
        "docs/non-goals.md",
        "docs/acceptance-scenario.md",
        "docs/implementation-contract.md",
        "just check",
        "полный Oxford 5000",
        "entry_url",
        "just test-one",
        "Ручная QA-проверка",
        "QA-субагент",
        "Chrome DevTools MCP",
    ),
    "docs/non-goals.md": (
        "Русские переводы",
        ".apkg",
        "официальный Oxford API",
        "Генерация определений",
        "Хранение кэша",
    ),
}


def read_text(path: str) -> str:
    """Прочитать файл проекта."""
    return (ROOT / path).read_text(encoding="utf-8")


def check_required_text() -> list[str]:
    """Проверить устойчивые ссылки и ключевые ограничения в документации."""
    failures: list[str] = []
    for path, needles in REQUIRED_TEXT.items():
        text = read_text(path)
        for needle in needles:
            if needle not in text:
                failures.append(f"{path}: не найден обязательный фрагмент `{needle}`")
    return failures


def main() -> int:
    """Запустить проверку документального контракта."""
    failures = check_required_text()
    if failures:
        print("Документальный контракт нарушен:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Документальный контракт соблюден.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
