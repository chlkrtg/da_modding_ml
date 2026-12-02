"""Общие зависимости и фабрики сервисов для веб-слоя Flask."""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager

from infrastructure.db import SessionLocal
from infrastructure.ml_client import HttpMLClient
from infrastructure.repositories import (
    SqlAlchemyPredictionRepository,
    SqlAlchemyUserRepository,
)
from services.app_service import AppService

logger = logging.getLogger("web")
ML_API_URL = os.getenv("ML_API_URL", "http://127.0.0.1:8000")


@contextmanager
def get_app_service() -> Generator[AppService, None, None]:
    """Создаёт сессию БД и собирает AppService с внедрением зависимостей."""
    session = SessionLocal()
    try:
        user_repo = SqlAlchemyUserRepository(session)
        pred_repo = SqlAlchemyPredictionRepository(session)
        ml_client = HttpMLClient(base_url=ML_API_URL)
        yield AppService(user_repo=user_repo, prediction_repo=pred_repo, ml_client=ml_client)
    finally:
        session.close()
