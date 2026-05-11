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
        ".streamlit/config.toml",
        "Chrome DevTools MCP",
        "Harness Methodology",
        "Quality Gates",
        "just check",
    ),
    "docs/README.md": (
        "публичная витрина продукта и Harness-методологии",
        ".codex/config.toml",
        ".streamlit/config.toml",
        "just docs-check",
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
        "новыми заметками",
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
        "gatherUsageStats",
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

README_HARNESS_SECTIONS = {
    "## Harness Methodology",
    "## Harness Map",
    "## Quality Gates",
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


def content_lines_by_section(text: str) -> dict[str, int]:
    """Посчитать содержательные строки README по разделам второго уровня."""
    result: dict[str, int] = {}
    section = "__intro__"
    in_code_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not line:
            continue
        if line.startswith("## "):
            section = line
            result.setdefault(section, 0)
            continue
        if line.startswith("# "):
            continue
        if line.startswith("![") or line.startswith("<") or line.startswith(">"):
            continue
        result[section] = result.get(section, 0) + 1
    return result


def check_readme_harness_focus() -> list[str]:
    """Проверить, что README реально фокусируется на Harness-методологии."""
    sections = content_lines_by_section(read_text("README.md"))
    harness_lines = sum(
        count for section, count in sections.items() if section in README_HARNESS_SECTIONS
    )
    other_lines = sum(
        count for section, count in sections.items() if section not in README_HARNESS_SECTIONS
    )
    if harness_lines < other_lines:
        return [
            "README.md: содержательная часть про Harness должна быть не меньше "
            f"остальной части ({harness_lines} < {other_lines})",
        ]
    return []


def main() -> int:
    """Запустить проверку документального контракта."""
    failures = [*check_required_text(), *check_readme_harness_focus()]
    if failures:
        print("Документальный контракт нарушен:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Документальный контракт соблюден.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
