"""Правила нормализации URL Oxford."""

from __future__ import annotations

from urllib.parse import urljoin, urlsplit, urlunsplit

from anki_deck_builder.errors import ProviderError

OXFORD_HOST = "www.oxfordlearnersdictionaries.com"
OXFORD_BASE_URL = f"https://{OXFORD_HOST}"


def canonicalize_oxford_url(url: str, *, base_url: str = OXFORD_BASE_URL) -> str:
    """Привести Oxford URL к HTTPS без фрагмента и query."""
    absolute = urljoin(base_url, url)
    parts = urlsplit(absolute)
    if parts.netloc != OXFORD_HOST:
        raise ProviderError(f"URL вне Oxford Learner's Dictionaries: {absolute}")
    scheme = "https"
    return urlunsplit((scheme, parts.netloc, parts.path, "", ""))


def canonicalize_entry_url(url: str, *, base_url: str = OXFORD_BASE_URL) -> str:
    """Нормализовать URL словарной записи."""
    canonical = canonicalize_oxford_url(url, base_url=base_url)
    if "/definition/" not in canonical:
        raise ProviderError(f"URL не похож на словарную запись Oxford: {canonical}")
    return canonical


def canonicalize_media_url(url: str, *, base_url: str = OXFORD_BASE_URL) -> str:
    """Нормализовать URL медиафайла Oxford."""
    canonical = canonicalize_oxford_url(url, base_url=base_url)
    if "/media/" not in canonical:
        raise ProviderError(f"URL не похож на медиафайл Oxford: {canonical}")
    return canonical
