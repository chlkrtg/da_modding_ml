"""Интеграционные тесты для FastAPI ML API."""

from __future__ import annotations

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
        assert len(data["prototypes"]) == 3
        assert data["suggested_prefix"].startswith("MAGE_")
        assert 0.0 <= data["lore_score"] <= 1.0
        assert data["balance_verdict"] in ("balanced", "overpowered", "underpowered")
