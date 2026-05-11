set shell := ["bash", "-eu", "-o", "pipefail", "-c"]
set export

# Показать доступные рецепты.
default:
    @just --list

export UV_CACHE_DIR := ".cache/uv"
export PRE_COMMIT_HOME := ".cache/pre-commit"
export PIP_CACHE_DIR := ".cache/pip"

# Синхронизировать окружение по lock-файлу.
sync:
    uv sync --locked --all-extras --dev

# Подготовить новую рабочую копию проекта.
setup:
    uv python install
    just sync
    uv run pre-commit install
    uv run pre-commit install --hook-type pre-push

# Быстро проверить, что окружение работает и пакет импортируется.
verify:
    uv run python -c "import anki_deck_builder"

# Запустить локальный Streamlit-интерфейс.
app:
    uv run streamlit run src/anki_deck_builder/web_ui.py

# Намеренно обновить lock-файл после изменения зависимостей.
lock:
    uv lock

# Применить безопасные исправления статического анализа и форматирование.
fmt:
    just --fmt
    uv run ruff check --fix .
    uv run ruff format .

# Проверить статический анализ без изменения файлов.
lint:
    uv run ruff check .

# Проверить форматирование Python без изменения файлов.
fmt-check:
    uv run ruff format --check .

# Проверить типы.
type-check:
    uv run ty check

# Запустить тесты.
test:
    uv run pytest

# Запустить один тестовый путь через проектное окружение.
test-one target:
    uv run pytest "{{ target }}"

# Проверить smoke-загрузку AnkiConnect на фикстурах без живой Anki.
smoke-fixture:
    uv run pytest tests/test_anki_connect.py::test_uploads_notes_to_anki_connect_with_model_deck_media_and_duplicate_options

# Проверить файлы настроек проекта.
config-check:
    uv run python -c 'import tomllib; tomllib.load(open(".codex/config.toml", "rb"))'
    uv run pre-commit validate-config

# Проверить лимиты Markdown-документов.
docs-check:
    uv run python scripts/check_docs.py

# Проверить harness-контракт, границы проекта и локальные артефакты.
harness-check:
    uv run python scripts/check_docs_contract.py
    uv run python scripts/check_codex_config.py
    uv run python scripts/check_streamlit_config.py
    uv run python scripts/check_artifacts.py

# Проверить актуальность uv.lock.
lock-check:
    uv lock --check

# Проверить синтаксис и формат justfile.
justfile-check:
    just --fmt --check

# Запустить проверки перед коммитом вручную.
pre-commit:
    uv run pre-commit run --all-files

# Запустить проверки перед отправкой изменений вручную.
pre-push:
    uv run pre-commit run --hook-stage pre-push --all-files

# Быстрая проверка перед коммитом.
quick-check: lock-check justfile-check config-check lint fmt-check docs-check harness-check

# Полная проверка перед передачей работы.
check: quick-check type-check test

# Проверка для GitHub Actions.
ci: sync check
