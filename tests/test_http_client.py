"""Проверки HTTP-клиента Oxford."""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import pytest
import requests

from anki_deck_builder.errors import ProviderError
from anki_deck_builder.http_client import RequestsFetcher


@dataclass(frozen=True)
class FakeResponse:
    """Минимальный ответ `requests` для тестов."""

    status_code: int
    url: str = "https://www.oxfordlearnersdictionaries.com/definition/english/about_1"
    content: bytes = b"ok"

    @property
    def ok(self) -> bool:
        """Вернуть успешность HTTP-статуса."""
        return 200 <= self.status_code < 400


class FakeSession:
    """Сессия с заранее заданной очередью ответов."""

    def __init__(self, *responses: FakeResponse | requests.RequestException) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, object]]] = []

    def get(self, url: str, **kwargs: object) -> FakeResponse:
        """Вернуть следующий ответ или ошибку."""
        self.calls.append((url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, requests.RequestException):
            raise response
        return response


def _fetcher(session: FakeSession, *, retries: int = 2) -> RequestsFetcher:
    """Вернуть HTTP-клиент с тестовой сессией."""
    fetcher = RequestsFetcher(retries=retries)
    fetcher.session = cast("requests.Session", session)
    return fetcher


def test_fetcher_returns_content_and_canonical_final_url() -> None:
    """Успешный ответ возвращает байты и канонический Oxford URL."""
    session = FakeSession(
        FakeResponse(
            status_code=200,
            url="https://www.oxfordlearnersdictionaries.com/definition/english/about_1?x=1",
            content=b"html",
        ),
    )

    result = _fetcher(session).fetch_bytes("https://www.oxfordlearnersdictionaries.com")

    assert result.content == b"html"
    assert result.final_url == (
        "https://www.oxfordlearnersdictionaries.com/definition/english/about_1"
    )


def test_fetcher_retries_transient_statuses() -> None:
    """429/5xx повторяются ограниченно перед успехом."""
    session = FakeSession(FakeResponse(503), FakeResponse(200, content=b"ok"))

    result = _fetcher(session).fetch_bytes("https://www.oxfordlearnersdictionaries.com")

    assert result.content == b"ok"
    assert len(session.calls) == 2


def test_fetcher_fails_fast_on_404() -> None:
    """404 не повторяется как транзитная ошибка."""
    session = FakeSession(FakeResponse(404))

    with pytest.raises(ProviderError, match="404"):
        _fetcher(session).fetch_bytes("https://www.oxfordlearnersdictionaries.com")

    assert len(session.calls) == 1


def test_fetcher_rejects_external_redirect() -> None:
    """Итоговый URL после редиректа остается внутри Oxford."""
    session = FakeSession(FakeResponse(200, url="https://example.com/definition/english/about"))

    with pytest.raises(ProviderError, match="URL вне Oxford"):
        _fetcher(session).fetch_bytes("https://www.oxfordlearnersdictionaries.com")


def test_fetcher_reports_repeated_network_error() -> None:
    """Сетевая ошибка после всех попыток становится явной ошибкой провайдера."""
    session = FakeSession(
        requests.ConnectionError("offline"),
        requests.ConnectionError("offline"),
    )

    with pytest.raises(ProviderError, match="Не удалось загрузить"):
        _fetcher(session, retries=1).fetch_bytes("https://www.oxfordlearnersdictionaries.com")

    assert len(session.calls) == 2
