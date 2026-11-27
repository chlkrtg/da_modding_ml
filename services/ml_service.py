"""Сервисный слой для инференса ML-моделей Dragon Age."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import joblib
import numpy as np

logger = logging.getLogger(__name__)


class MLService:
    """Сервис загрузки моделей и выполнения предсказаний."""

    def __init__(self, models_dir: Path) -> None:
        self._models_dir = models_dir
        self._proto_bundle: dict[str, Any] | None = None
        self._prefix_clf: Any = None
        self._lore_detector: Any = None
        self._balance_clf: Any = None

    @property
    def is_loaded(self) -> bool:
        """Проверяет, что все 4 модели загружены."""
        return all(
            [
                self._proto_bundle is not None,
                self._prefix_clf is not None,
                self._lore_detector is not None,
                self._balance_clf is not None,
            ]
        )

    def load_models(self) -> None:
        """Загружает .joblib файлы моделей с диска."""
        try:
            self._proto_bundle = joblib.load(self._models_dir / "prototype_finder.joblib")
            self._prefix_clf = joblib.load(self._models_dir / "tlk_prefix_clf.joblib")
            self._lore_detector = joblib.load(self._models_dir / "lore_detector.joblib")
            self._balance_clf = joblib.load(self._models_dir / "balance_evaluator.joblib")
            logger.info("Все 4 ML-модели успешно загружены из %s", self._models_dir)
        except Exception as exc:
            logger.error("Ошибка загрузки ML-моделей из %s: %s", self._models_dir, exc)
            raise

    def get_model_info(self) -> dict[str, Any]:
        """Возвращает метаданные моделей для эндпоинта /model-info."""
        if not self.is_loaded or self._proto_bundle is None:
            raise RuntimeError("ML-модели не загружены")

        metadata: list[dict[str, Any]] = self._proto_bundle["metadata"]
        metrics: dict[str, Any] = dict(self._proto_bundle.get("metrics", {}))
        return {
            "service": "Dragon Age Modding ML Suite",
            "version": "1.0.0",
            "models": {
                "prototype_finder": "TfidfVectorizer + NearestNeighbors (cosine)",
                "tlk_prefix_generator": "TfidfVectorizer + LogisticRegression",
                "lore_anomaly_detector": "IsolationForest (n_estimators=200)",
                "balance_evaluator": "HistGradientBoostingClassifier",
            },
            "dataset_size": len(metadata),
            "metrics": metrics,
        }

    def predict(self, features: dict[str, Any]) -> dict[str, Any]:
        """Выполняет полный ML-анализ параметров способности."""
        if not self.is_loaded or self._proto_bundle is None:
            raise RuntimeError("ML-модели не загружены")

        label = str(features.get("label", "CUSTOM_ABILITY"))
        description = str(features.get("description", ""))
        type_category = int(features.get("type_category", 2))
        type_use = int(features.get("type_use", 1))
        element_type = int(features.get("element_type", 0))

        query_text = re.sub(r"[_.\-/]+", " ", f"{label} {description}").lower().strip()

        # 1. Поиск топ-3 прототипов
        vectorizer = self._proto_bundle["vectorizer"]
        nn = self._proto_bundle["nn"]
        metadata: list[dict[str, Any]] = self._proto_bundle["metadata"]

        vec = vectorizer.transform([query_text])
        distances, indices = nn.kneighbors(vec, n_neighbors=3)

        prototypes: list[dict[str, Any]] = []
        for dist, idx in zip(distances[0], indices[0], strict=True):
            item = dict(metadata[int(idx)])
            item["similarity"] = round(max(0.0, 1.0 - float(dist)), 4)
            prototypes.append(item)

        # 2. Генерация префикса и Label
        prefix_query = f"cat_{type_category} use_{type_use} elem_{element_type} {query_text}"
        suggested_prefix = str(self._prefix_clf.predict([prefix_query])[0])
        clean_slug = re.sub(r"[^A-Z0-9]+", "_", label.upper()).strip("_") or "NEW_SKILL"
        suggested_label = (
            clean_slug
            if clean_slug.startswith(suggested_prefix)
            else f"{suggested_prefix}{clean_slug}"
        )

        # 3. Оценка лорности
        x_num = np.array(
            [
                [
                    float(type_category),
                    float(type_use),
                    float(features.get("cost", 20.0)),
                    float(features.get("cooldown", 15.0)),
                    float(features.get("target_type", 4)),
                    float(features.get("target_range", 5)),
                    float(features.get("aoe_primary", 0)),
                    float(features.get("damage_mult", 1.5)),
                    float(features.get("hit_count", 1.0)),
                    float(features.get("duration", 0.0)),
                    float(features.get("modifier_pct", 0.0)),
                    float(element_type),
                    float(features.get("active_effects", 1)),
                    float(features.get("active_passives", 0)),
                ]
            ],
            dtype=np.float64,
        )

        raw_decision = float(self._lore_detector.decision_function(x_num)[0])
        lore_score = round(float(np.clip(0.5 + raw_decision * 1.8, 0.0, 1.0)), 3)
        is_lore_friendly = int(self._lore_detector.predict(x_num)[0]) == 1

        # 4. Оценка баланса
        balance_verdict = str(self._balance_clf.predict(x_num)[0])
        proba = self._balance_clf.predict_proba(x_num)[0]
        balance_confidence = round(float(np.max(proba)), 3)

        logger.info(
            "Выполнено предсказание для '%s': label=%s, lore=%.3f, balance=%s",
            label,
            suggested_label,
            lore_score,
            balance_verdict,
        )

        return {
            "prototypes": prototypes,
            "suggested_prefix": suggested_prefix,
            "suggested_label": suggested_label,
            "lore_score": lore_score,
            "is_lore_friendly": is_lore_friendly,
            "balance_verdict": balance_verdict,
            "balance_confidence": balance_confidence,
        }
