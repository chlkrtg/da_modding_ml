"""Доменная модель предсказания ML."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Prediction:
    """Запись об одном предсказании ML-модели."""

    user_id: int
    input_data: dict[str, Any]
    prediction: dict[str, Any]
    id: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)

    def get_prototypes(self) -> list[dict[str, Any]]:
        """Возвращает топ-3 прототипа из предсказания."""
        prototypes: Any = self.prediction.get("prototypes", [])
        if isinstance(prototypes, list):
            return [p if isinstance(p, dict) else {} for p in prototypes]
        return []

    def get_lore_score(self) -> float:
        """Возвращает оценку лорности."""
        score: Any = self.prediction.get("lore_score", 0.0)
        return float(score)

    def get_balance_verdict(self) -> str:
        """Возвращает вердикт по балансу."""
        verdict: Any = self.prediction.get("balance_verdict", "unknown")
        return str(verdict)
