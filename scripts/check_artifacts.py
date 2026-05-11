"""Проверка, что локальные артефакты не попадут в Git."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from shutil import which

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_GITIGNORE_PATTERNS = {
    "__pycache__/",
    "*.py[oc]",
    "build/",
    "dist/",
    "wheels/",
    "*.egg-info",
    ".coverage",
    ".coverage.*",
    "coverage.xml",
    ".cache/",
    "htmlcov/",
    ".venv/",
    ".env",
    ".env.*",
    "!.env.example",
    ".pytest_cache/",
    ".ruff_cache/",
    ".ty/",
    ".mypy_cache/",
    ".pyre/",
    ".tox/",
    ".nox/",
    "*.apkg",
    "*.anki2",
    "*.colpkg",
    "exports/",
    "output/",
    "*.log",
    ".DS_Store",
}

FORBIDDEN_PREFIXES = (
    "build/",
    "dist/",
    "wheels/",
    ".cache/",
    ".venv/",
    ".pytest_cache/",
    ".ruff_cache/",
    ".ty/",
    ".mypy_cache/",
    ".tox/",
    ".nox/",
    "exports/",
    "output/",
)
FORBIDDEN_SUFFIXES = (
    ".egg-info",
    ".apkg",
    ".anki2",
    ".colpkg",
    ".pyc",
    ".pyo",
    ".log",
    ".coverage",
    "coverage.xml",
    ".DS_Store",
)
FORBIDDEN_PARTS = {"__pycache__"}
FORBIDDEN_EXACT = {".env"}


def read_gitignore_patterns() -> set[str]:
    """Вернуть значимые строки `.gitignore`."""
    return {
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def tracked_files() -> list[str]:
    """Вернуть файлы, которые Git уже отслеживает."""
    git_path = which("git")
    if git_path is None:
        raise RuntimeError("Не найден исполняемый файл git")  # noqa: RUF001

    result = subprocess.run(  # noqa: S603
        [git_path, "ls-files"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    )
    return result.stdout.splitlines()


def is_forbidden_tracked_path(path: str) -> bool:
    """Проверить, похож ли отслеживаемый путь на локальный артефакт."""
    if path in FORBIDDEN_EXACT:
        return True
    if path.startswith(".env.") and path != ".env.example":
        return True
    if any(path.startswith(prefix) for prefix in FORBIDDEN_PREFIXES):
        return True
    if any(path.endswith(suffix) for suffix in FORBIDDEN_SUFFIXES):
        return True
    path_parts = Path(path).parts
    if any(part.endswith(".egg-info") for part in path_parts):
        return True
    return bool(FORBIDDEN_PARTS.intersection(path_parts))


def main() -> int:
    """Запустить проверку локальных артефактов."""
    failures: list[str] = []

    missing_patterns = REQUIRED_GITIGNORE_PATTERNS - read_gitignore_patterns()
    for pattern in sorted(missing_patterns):
        failures.append(f".gitignore: нет обязательного правила `{pattern}`")

    forbidden_tracked = [path for path in tracked_files() if is_forbidden_tracked_path(path)]
    for path in forbidden_tracked:
        failures.append(f"Git отслеживает локальный артефакт `{path}`")

    if failures:
        print("Проверка локальных артефактов не прошла:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Локальные артефакты защищены от попадания в Git.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
