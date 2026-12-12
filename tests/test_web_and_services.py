"""Модульные и интеграционные тесты для AppService и Flask Web App."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from infrastructure import ml_client as ml_client_module
from infrastructure.db import Base
from infrastructure.repositories import (
    SqlAlchemyPredictionRepository,
    SqlAlchemyUserRepository,
)
from services.app_service import AppService, AuthError
from web import app as web_module


class FakeMLClient:
    """Тестовый двойник HTTP-клиента ML API."""

    def health(self) -> bool:
        return True

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "prototypes": [
                {
                    "id": 301030,
                    "label": "MAGE_PRIMAL_1_FIREBALL",
                    "icon": "mage_Fireball",
                    "type_category": 2,
                    "type_use": 1,
                    "cost": 20.0,
                    "cooldown": 20.0,
                    "damage_mult": 1.35,
                    "element_type": 2,
                    "script": "dae_mage_aoe_instant.ncs",
                    "similarity": 0.89,
                }
            ],
            "suggested_prefix": "MAGE_PRIMAL_1_",
            "suggested_label": f"MAGE_PRIMAL_1_{payload.get('label', 'SKILL')}",
            "lore_score": 0.85,
            "is_lore_friendly": True,
            "balance_verdict": "balanced",
            "balance_confidence": 0.91,
        }


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Создаёт чистую БД в памяти для каждого теста."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()


def test_app_service_auth_and_history(db_session: Session) -> None:
    """Проверка регистрации, входа, парсинга чата и сохранения истории в AppService."""
    service = AppService(
        user_repo=SqlAlchemyUserRepository(db_session),
        prediction_repo=SqlAlchemyPredictionRepository(db_session),
        ml_client=FakeMLClient(),
    )

    user = service.register_user("hawke", "secret123")
    assert user.id > 0
    assert user.username == "hawke"

    with pytest.raises(AuthError):
        service.register_user("hawke", "secret123")

    logged_in = service.authenticate_user("hawke", "secret123")
    assert logged_in.id == user.id

    with pytest.raises(AuthError):
        service.authenticate_user("hawke", "wrong_pass")

    features = service.parse_chat_prompt(
        "Огненный шар мага по площади урон 2.5x 30 маны перезарядка 15 сек"
    )
    assert features["type_category"] == 2
    assert features["element_type"] == 2
    assert features["cost"] == 30.0
    assert features["cooldown"] == 15.0

    saved = service.evaluate_and_save(user_id=user.id, features=features)
    assert saved.id > 0
    assert saved.get_balance_verdict() == "balanced"

    history = service.get_user_history(user_id=user.id)
    assert len(history) == 1


def test_flask_routes_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """Интеграционный тест регистрации, чата, истории и экспорта .xls во Flask."""
    monkeypatch.setattr(ml_client_module, "HttpMLClient", lambda base_url: FakeMLClient())

    web_module.app.config["TESTING"] = True
    web_module.app.config["WTF_CSRF_ENABLED"] = False

    with web_module.app.test_client() as client:
        # Главная страница
        resp_index = client.get("/")
        assert resp_index.status_code == 200

        # Регистрация (с обязательным согласием на обработку ПДн)
        # Регистрация с раздельным принятием условий и согласия 152-ФЗ
        resp_reg = client.post(
            "/register",
            data={
                "username": "varric",
                "password": "password123",
                "agree_terms": "y",
                "agree_privacy": "y",
            },
            follow_redirects=True,
        )
        assert resp_reg.status_code == 200

        # Генерация через чат
        resp_chat = client.post(
            "/chat",
            json={"message": "Выстрел разбойника с уроном 2.0x"},
        )
        assert resp_chat.status_code == 200
        chat_data = resp_chat.get_json()
        assert chat_data is not None
        pred_id = int(chat_data.get("prediction_id") or chat_data.get("id") or 1)

        # История и дерево способностей
        assert client.get("/history").status_code == 200
        assert client.get("/tree").status_code == 200

        # Экспорт в .xls
        resp_export = client.post(
            "/export/xls",
            json={"nodes": [{"pred_id": pred_id, "tree_x": 125, "tree_y": 250}]},
        )
        assert resp_export.status_code == 200
        assert resp_export.headers["Content-Type"] == "application/vnd.ms-excel"
        assert len(resp_export.data) > 0


def test_chat_maintenance_mode_and_privacy_revoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Проверяет работу чата, режим техработ 503 + bypass и отзыв согласия на ПДн."""
    monkeypatch.setattr(ml_client_module, "HttpMLClient", lambda base_url: FakeMLClient())

    web_module.app.config["TESTING"] = True
    web_module.app.config["WTF_CSRF_ENABLED"] = False

    with web_module.app.test_client() as client:
        # 1. Регистрация пользователя (в БД не дублируются 2000+ базовых предметов)
        reg = client.post(
            "/register",
            data={
                "username": "anders_mage",
                "password": "password123",
                "agree_terms": "y",
                "agree_privacy": "y",
            },
            follow_redirects=True,
        )
        assert reg.status_code == 200

        # 2. Запрос в чат в контексте DA2 проходит свободно
        ok_chat = client.post(
            "/chat",
            json={"message": "Ходячая бомба мага крови наносит урон духом 2.0x"},
        )
        assert ok_chat.status_code == 200

        # 3. Включаем режим технических работ и проверяем 503 + обход по токену
        monkeypatch.setenv("MAINTENANCE_MODE", "1")
        monkeypatch.setenv("MAINTENANCE_BYPASS_TOKEN", "secret-bypass-42")
        monkeypatch.setattr(web_module, "_ROOT_ENV", web_module._ROOT_ENV.with_name(".env.missing"))

        maint_resp = client.get("/")
        assert maint_resp.status_code == 503

        bypass_resp = client.get("/?bypass=secret-bypass-42")
        assert bypass_resp.status_code == 302
        assert client.get("/").status_code == 200

        monkeypatch.setenv("MAINTENANCE_MODE", "0")

        # 4. Отзыв согласия на обработку ПДн удаляет аккаунт и разлогинивает
        revoke_resp = client.post("/privacy/revoke", follow_redirects=False)
        assert revoke_resp.status_code == 302
        assert client.get("/profile").status_code == 302
