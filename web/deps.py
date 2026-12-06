"""Общие зависимости и фабрики сервисов для веб-слоя Flask."""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager

from infrastructure.db import SessionLocal
from infrastructure.ml_client import HttpMLClient
from infrastructure.repositories import (
    SqlAlchemyEquipmentRepository,
    SqlAlchemyModTreeRepository,
    SqlAlchemyPredictionRepository,
    SqlAlchemyProfileRepository,
    SqlAlchemyUserRepository,
)
from services.app_service import AppService
from services.gear_service import GearService
from services.profile_service import ProfileService
from services.tree_service import ModTreeService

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


@contextmanager
def get_gear_service() -> Generator[GearService, None, None]:
    """Создаёт сессию БД и собирает GearService с внедрением зависимостей."""
    session = SessionLocal()
    try:
        repo = SqlAlchemyEquipmentRepository(session)
        yield GearService(repo=repo)
    finally:
        session.close()


@contextmanager
def get_profile_service() -> Generator[ProfileService, None, None]:
    """Создаёт сессию БД и собирает ProfileService с внедрением зависимостей."""
    session = SessionLocal()
    try:
        repo = SqlAlchemyProfileRepository(session)
        yield ProfileService(repo=repo)
    finally:
        session.close()


@contextmanager
def get_tree_service() -> Generator[ModTreeService, None, None]:
    """Создаёт сессию БД и собирает ModTreeService с внедрением зависимостей."""
    session = SessionLocal()
    try:
        repo = SqlAlchemyModTreeRepository(session)
        yield ModTreeService(repo=repo)
    finally:
        session.close()
