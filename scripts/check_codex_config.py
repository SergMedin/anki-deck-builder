"""Проверка Codex-конфига как части harness."""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_CACHE_ENV = {
    "UV_CACHE_DIR": ".cache/uv",
    "PRE_COMMIT_HOME": ".cache/pre-commit",
    "PIP_CACHE_DIR": ".cache/pip",
}


def load_codex_config() -> dict[str, object]:
    """Загрузить `.codex/config.toml`."""
    with (ROOT / ".codex/config.toml").open("rb") as file:
        return tomllib.load(file)


def as_mapping(value: object, label: str) -> dict[str, object]:
    """Проверить, что значение является таблицей TOML."""
    if not isinstance(value, dict):
        raise TypeError(f"{label}: ожидалась таблица TOML")
    return cast("dict[str, object]", value)


def check_codex_config() -> list[str]:
    """Проверить права Codex, нужные для выполнения DoD без запроса доступа."""
    config = load_codex_config()
    expected_scalars: dict[str, object] = {
        "approval_policy": "never",
        "approvals_reviewer": "auto_review",
        "sandbox_mode": "workspace-write",
        "default_permissions": "workspace",
        "web_search": "live",
        "allow_login_shell": False,
    }
    failures = [
        f".codex/config.toml: `{key}` должен быть `{expected}`, сейчас `{config.get(key)}`"
        for key, expected in expected_scalars.items()
        if config.get(key) != expected
    ]

    shell_policy = as_mapping(config.get("shell_environment_policy"), "shell_environment_policy")
    env = as_mapping(shell_policy.get("set"), "shell_environment_policy.set")
    for key, expected in REQUIRED_CACHE_ENV.items():
        if env.get(key) != expected:
            failures.append(f".codex/config.toml: `{key}` должен быть `{expected}`")

    sandbox = as_mapping(config.get("sandbox_workspace_write"), "sandbox_workspace_write")
    if sandbox.get("network_access") is not True:
        failures.append(".codex/config.toml: sandbox workspace-write должен иметь доступ к сети")
    if sandbox.get("writable_roots") != []:
        failures.append(".codex/config.toml: writable_roots должен быть пустым списком")

    permissions = as_mapping(config.get("permissions"), "permissions")
    workspace = as_mapping(permissions.get("workspace"), "permissions.workspace")
    filesystem = as_mapping(workspace.get("filesystem"), "permissions.workspace.filesystem")
    project_roots = as_mapping(
        filesystem.get(":project_roots"),
        "permissions.workspace.filesystem.:project_roots",
    )
    network = as_mapping(workspace.get("network"), "permissions.workspace.network")

    if filesystem.get("/") != "read":
        failures.append(
            '.codex/config.toml: чтение хоста должно быть явно оформлено как `"/" = "read"`',
        )
    if project_roots.get(".") != "write":
        failures.append(".codex/config.toml: корень проекта должен быть доступен на запись")
    if network.get("enabled") is not True or network.get("mode") != "full":
        failures.append(".codex/config.toml: сеть должна быть включена для Oxford и зависимостей")

    mcp_servers = as_mapping(config.get("mcp_servers"), "mcp_servers")
    chrome_devtools = as_mapping(
        mcp_servers.get("chrome-devtools"),
        "mcp_servers.chrome-devtools",
    )
    if chrome_devtools.get("enabled") is not True:
        failures.append(".codex/config.toml: Chrome DevTools MCP должен быть включен")
    if chrome_devtools.get("default_tools_approval_mode") != "approve":
        failures.append(
            ".codex/config.toml: Chrome DevTools MCP должен запускать инструменты без запроса",
        )
    return failures


def main() -> int:
    """Запустить проверку Codex-конфига."""
    failures = check_codex_config()
    if failures:
        print("Codex-конфиг не соответствует harness:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Codex-конфиг соответствует harness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
