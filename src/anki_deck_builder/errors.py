"""Явные ошибки предметной логики."""


class DeckBuilderError(RuntimeError):
    """Базовая ошибка генератора колод."""


class CatalogError(DeckBuilderError):
    """Ошибка каталога Oxford 3000/5000."""


class ProviderError(DeckBuilderError):
    """Ошибка загрузки словарной записи Oxford."""


class NormalizationError(DeckBuilderError):
    """Ошибка нормализации словарной записи."""


class CacheError(DeckBuilderError):
    """Ошибка локального кэша."""


class BuildError(DeckBuilderError):
    """Ошибка подготовки или загрузки Anki-заметок."""


class AnkiConnectError(BuildError):
    """Ошибка обмена с локальным AnkiConnect."""
