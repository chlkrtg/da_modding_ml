"""Абстракции (протоколы) для инверсии зависимостей между слоями."""

from __future__ import annotations

from typing import Any, Protocol


class AbilityPredictorProtocol(Protocol):
    """Контракт ML-сервиса предсказания параметров способности."""

    @property
    def is_loaded(self) -> bool:
        """Возвращает True, если модели загружены в память."""
        ...

    def get_model_info(self) -> dict[str, Any]:
        """Возвращает метаданные загруженных моделей."""
        ...

    def predict(self, features: dict[str, Any]) -> dict[str, Any]:
        """Выполняет инференс по входным признакам способности."""
        ...
