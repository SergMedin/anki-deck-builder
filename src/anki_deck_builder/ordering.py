"""Детерминированное перемешивание учебного порядка."""

from __future__ import annotations

import hashlib


def _score(value: object, *, seed: int, namespace: str) -> str:
    """Вернуть стабильный SHA-256 score для сортировки."""
    payload = f"{seed}:{namespace}:{value!r}".encode()
    return hashlib.sha256(payload).hexdigest()


def stable_shuffle[T](items: tuple[T, ...], *, seed: int, namespace: str) -> tuple[T, ...]:
    """Вернуть стабильный псевдослучайный порядок для набора и пространства имен."""
    return tuple(sorted(items, key=lambda item: _score(item, seed=seed, namespace=namespace)))
