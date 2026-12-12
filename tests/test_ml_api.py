"""Интеграционные тесты для FastAPI ML API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ml_api.app import app


def test_health_endpoint() -> None:
    """Проверка GET /health."""
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["models_loaded"] is True


def test_model_info_endpoint() -> None:
    """Проверка GET /model-info."""
    with TestClient(app) as client:
        response = client.get("/model-info")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "Dragon Age Modding ML Suite"
        assert data["dataset_size"] > 0
        assert "prototype_finder" in data["models"]


def test_predict_endpoint() -> None:
    """Проверка POST /predict на реальных параметрах способности."""
    payload = {
        "label": "FIRE_METEOR",
        "description": "Вызывает огненный метеорит по площади",
        "type_category": 2,
        "type_use": 1,
        "cost": 35.0,
        "cooldown": 25.0,
        "target_type": 12,
        "target_range": 5,
        "aoe_primary": 301030,
        "damage_mult": 2.5,
        "hit_count": 1.0,
        "duration": 0.0,
        "modifier_pct": 0.0,
        "element_type": 2,
        "active_effects": 1,
        "active_passives": 0,
    }
    with TestClient(app) as client:
        response = client.post("/predict", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert len(data["prototypes"]) >= 1
        assert data["suggested_label"].startswith("MAGE_")
        assert 0.0 <= data["lore_score"] <= 1.0
        assert data["balance_verdict"] in ("balanced", "overpowered", "underpowered")


def test_predict_local_refactor_and_chat_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверка локального ML-рефакторинга с тегами .tlk и режима лор-чата при выключенной LLM."""
    monkeypatch.setenv("LLM_API_URL", "")
    with TestClient(app) as client:
        # 1. Режим рефакторинга способности без LLM
        resp_ref = client.post(
            "/predict",
            json={
                "mode": "refactor",
                "description": "Огненное копьё наносит 2.2x урона "
                "огнём и поджигает на 6 сек. Мана 30, откат 15 сек.",
            },
        )
        assert resp_ref.status_code == 200
        ref_data = resp_ref.json()
        assert ref_data["suggested_label"].startswith("MAGE_")
        assert len(ref_data["llm_reply"]) > 10
        llm_fields = ref_data.get("llm_fields") or {}
        tpl = str(llm_fields.get("tlk_template") or "")
        assert "<damage/>" in tpl

        # 2. Режим вопроса по лору (mode="lore") при выключенной LLM
        resp_chat = client.post(
            "/predict",
            json={
                "mode": "lore",
                "description": "Кто такой рыцарь-командор Мередит "
                "и где находится Круг магов Киркволла?",
            },
        )
        assert resp_chat.status_code == 200
        chat_data = resp_chat.json()
        assert chat_data["is_ability_analysis"] is False
        assert chat_data["balance_verdict"] in ("balanced", "overpowered", "underpowered")
