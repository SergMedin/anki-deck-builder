"""Проверка Streamlit-конфига как части локального harness."""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]


def as_mapping(value: object, label: str) -> dict[str, object]:
    """Проверить, что значение является таблицей TOML."""
    if not isinstance(value, dict):
        raise TypeError(f"{label}: ожидалась таблица TOML")
    return cast("dict[str, object]", value)


def check_streamlit_config() -> list[str]:
    """Проверить локальные настройки Streamlit для публичного проекта."""
    config_path = ROOT / ".streamlit/config.toml"
    if not config_path.exists():
        return [".streamlit/config.toml: файл должен быть частью harness"]

    with config_path.open("rb") as file:
        config = tomllib.load(file)

    failures: list[str] = []
    client = as_mapping(config.get("client"), "client")
    browser = as_mapping(config.get("browser"), "browser")

    if client.get("toolbarMode") != "viewer":
        failures.append(".streamlit/config.toml: toolbarMode должен быть `viewer`")
    if browser.get("gatherUsageStats") is not False:
        failures.append(".streamlit/config.toml: gatherUsageStats должен быть `false`")
    return failures


def main() -> int:
    """Запустить проверку Streamlit-конфига."""
    failures = check_streamlit_config()
    if failures:
        print("Streamlit-конфиг не соответствует локальному harness:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Streamlit-конфиг соответствует локальному harness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
