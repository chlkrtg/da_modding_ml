"""Абстракции (протоколы) для инверсии зависимостей между слоями."""

from __future__ import annotations

from typing import Any, Protocol

from domain.prediction import Prediction
from domain.user import User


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


class UserRepositoryProtocol(Protocol):
    """Контракт репозитория пользователей."""

    def get_by_id(self, user_id: int) -> User | None: ...

    def get_by_username(self, username: str) -> User | None: ...

    def create(self, username: str, hashed_password: str) -> User: ...

    def delete_by_id(self, user_id: int) -> bool:
        """Удаляет пользователя по идентификатору."""
        ...


class PredictionRepositoryProtocol(Protocol):
    """Контракт репозитория истории предсказаний."""

    def create(
        self,
        user_id: int,
        input_data: dict[str, Any],
        prediction: dict[str, Any],
    ) -> Prediction: ...

    def list_by_user(self, user_id: int, limit: int = 50) -> list[Prediction]: ...

    def delete_by_user_and_mode(self, user_id: int, mode: str) -> int:
        """Удаляет записи пользователя для указанного режима чата."""
        ...


class MLClientProtocol(Protocol):
    """Контракт HTTP-клиента для обращения к FastAPI ML API."""

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Отправляет признаки способности в ML API и возвращает ответ."""
        ...

    def health(self) -> bool:
        """Проверяет доступность ML API."""
        ...
