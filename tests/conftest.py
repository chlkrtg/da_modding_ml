"""Фикстуры pytest с изолированной SQLite-БД в памяти и авторизованным клиентом."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from flask.testing import FlaskClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import domain.ability_tree as ability_tree_mod
import infrastructure.db as db_mod
import services.mod_export_service as export_mod
import web.app as web_app_mod
import web.deps as deps_mod
import web.routes_modules as routes_modules_mod
import web.routes_tree as routes_tree_mod
from infrastructure.db import Base
from infrastructure.models import UserModel

os.environ["MAINTENANCE_MODE"] = "0"
web_app_mod._ROOT_ENV = Path("__pytest_missing_env__")
# Задаём SQLite до импорта infrastructure.db, чтобы не трогать рабочую PostgreSQL
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key"

test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

# Перенаправляем SessionLocal и engine во всех модулях приложения на тестовую БД
db_mod.engine = test_engine
db_mod.SessionLocal = TestSessionLocal
deps_mod.SessionLocal = TestSessionLocal  # type: ignore[attr-defined]
routes_tree_mod.SessionLocal = TestSessionLocal  # type: ignore[attr-defined]
ability_tree_mod.SessionLocal = TestSessionLocal  # type: ignore[attr-defined]
ability_tree_mod._seed_user_abilities_worker = lambda user_id: None
export_mod.SessionLocal = TestSessionLocal  # type: ignore[attr-defined]
routes_modules_mod.SessionLocal = TestSessionLocal  # type: ignore[attr-defined]


from web.app import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    """Пересоздаёт чистые таблицы перед каждым тестом."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def test_user() -> UserModel:
    """Создаёт тестового пользователя в БД."""
    with TestSessionLocal() as session:
        user = UserModel(username="hawke_tester", hashed_password="pbkdf2:sha256:dummy_hash")
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


@pytest.fixture()
def auth_client(test_user: UserModel) -> FlaskClient:
    """Возвращает авторизованный Flask test_client с отключённой проверкой CSRF."""
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = str(test_user.id)
        sess["_fresh"] = True
    return client
