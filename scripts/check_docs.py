"""Проверка Markdown-документов на лимиты размера."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_LINES = 120
HARD_LINES = 180
HARD_WORDS = 1_200
EXCLUDED_PARTS = {
    ".cache",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".ty",
    ".venv",
    "__pycache__",
}
WORD_PATTERN = re.compile(r"\b[\w'-]+\b")


@dataclass(frozen=True)
class DocumentStats:
    """Размер одного Markdown-документа."""

    path: Path
    lines: int
    words: int

    @property
    def relative_path(self) -> str:
        """Вернуть путь документа относительно корня репозитория."""
        return self.path.relative_to(ROOT).as_posix()


def iter_markdown_files(root: Path) -> list[Path]:
    """Вернуть Markdown-файлы проекта без локального состояния инструментов."""
    return sorted(
        path
        for path in root.rglob("*.md")
        if EXCLUDED_PARTS.isdisjoint(path.relative_to(root).parts)
    )


def load_stats(path: Path) -> DocumentStats:
    """Посчитать строки и слова в одном Markdown-файле."""
    text = path.read_text(encoding="utf-8")
    return DocumentStats(
        path=path,
        lines=len(text.splitlines()),
        words=len(WORD_PATTERN.findall(text)),
    )


def hard_limit_reasons(stats: DocumentStats) -> list[str]:
    """Вернуть нарушения жестких лимитов для одного документа."""
    reasons: list[str] = []
    if stats.lines > HARD_LINES:
        reasons.append(f"{stats.lines} lines > {HARD_LINES}")
    if stats.words > HARD_WORDS:
        reasons.append(f"{stats.words} words > {HARD_WORDS}")
    return reasons


def main() -> int:
    """Проверить все Markdown-файлы и вернуть код завершения."""
    stats_by_document = [load_stats(path) for path in iter_markdown_files(ROOT)]
    advisories = [stats for stats in stats_by_document if stats.lines > TARGET_LINES]
    violations = [
        (stats, reasons) for stats in stats_by_document if (reasons := hard_limit_reasons(stats))
    ]

    if advisories:
        print(f"Рекомендация: держите Markdown-документы короче {TARGET_LINES} строк.")
        for stats in advisories:
            print(f"- {stats.relative_path}: строк {stats.lines}, слов {stats.words}")

    if violations:
        print("Нарушены жесткие лимиты Markdown-документов:", file=sys.stderr)
        for stats, reasons in violations:
            print(f"- {stats.relative_path}: {', '.join(reasons)}", file=sys.stderr)
        return 1

    print("Markdown-документы укладываются в жесткие лимиты.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
