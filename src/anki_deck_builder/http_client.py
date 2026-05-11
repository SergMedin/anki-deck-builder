"""Минимальный HTTP-клиент с таймаутами и явными ошибками."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import requests

from anki_deck_builder.errors import ProviderError
from anki_deck_builder.url_utils import canonicalize_oxford_url

TRANSIENT_STATUSES = {429, 500, 502, 503, 504}
NOT_FOUND_STATUS = 404


@dataclass(frozen=True)
class FetchResult:
    """Результат HTTP-загрузки."""

    content: bytes
    final_url: str


class Fetcher(Protocol):
    """Контракт загрузчика URL."""

    def fetch_bytes(self, url: str) -> FetchResult:
        """Загрузить байты и вернуть итоговый URL."""


class RequestsFetcher:
    """HTTP-загрузчик на `requests`."""

    def __init__(self, *, timeout_seconds: int = 20, retries: int = 2) -> None:
        self.timeout_seconds = timeout_seconds
        self.retries = retries
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "AnkiDeckBuilder/0.1 "
                    "(local educational tool; https://www.oxfordlearnersdictionaries.com)"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )

    def fetch_bytes(self, url: str) -> FetchResult:
        """Загрузить URL с ограниченным повтором транзитных ошибок."""
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self.session.get(
                    url,
                    allow_redirects=True,
                    timeout=self.timeout_seconds,
                )
            except requests.RequestException as error:
                last_error = error
                continue

            if response.status_code in TRANSIENT_STATUSES and attempt < self.retries:
                continue
            if response.status_code == NOT_FOUND_STATUS:
                raise ProviderError(f"Oxford вернул 404 для {url}")
            if not response.ok:
                raise ProviderError(f"Oxford вернул HTTP {response.status_code} для {url}")
            return FetchResult(
                content=response.content,
                final_url=canonicalize_oxford_url(response.url),
            )

        raise ProviderError(f"Не удалось загрузить {url}: {last_error}")
