"""HTTP-клиент для взаимодействия Flask с FastAPI ML API."""

from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)


class HttpMLClient:
    """Клиент для отправки HTTP-запросов к ML-сервису."""

    def __init__(self, base_url: str, timeout: float = 25.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = requests.Session()
        self._session.trust_env = False

    def health(self) -> bool:
        """Проверяет статус GET /health."""
        try:
            resp = self._session.get(f"{self._base_url}/health", timeout=0.4)
            return resp.status_code == 200
        except requests.RequestException as exc:
            logger.error("ML API недоступен (%s): %s", self._base_url, exc)
            return False

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Вызывает POST /predict на FastAPI."""
        url = f"{self._base_url}/predict"
        try:
            resp = self._session.post(url, json=payload, timeout=self._timeout)
            resp.raise_for_status()
            data: Any = resp.json()
            if not isinstance(data, dict):
                raise ValueError("Некорректный формат ответа от ML API")
            logger.info("Успешный ответ от ML API (%s)", url)
            return data
        except requests.RequestException as exc:
            logger.error("Ошибка HTTP-запроса к ML API (%s): %s", url, exc)
            raise RuntimeError(f"Ошибка связи с ML-сервисом: {exc}") from exc
