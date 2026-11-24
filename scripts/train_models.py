"""Скрипт обучения 4 ML-моделей на реальных данных из abi_base.xlsx."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import Pipeline

from domain.ability import Ability
from infrastructure.gda_parser import parse_xls

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

DATA_PATH = Path("data/abi_base.xlsx")
MODELS_DIR = Path("ml_api/models")


def ability_to_text(a: Ability) -> str:
    """Формирует текстовое представление способности для TF-IDF."""
    parts = [a.label, a.icon, a.script, a.sound_bank]
    raw = " ".join(p for p in parts if p)
    tokens = re.sub(r"[_.\-/]+", " ", raw)
    return tokens.lower().strip()


def extract_prefix(label: str) -> str:
    """Извлекает префикс ветки (например, 'MAGE_PRIMAL_1_FIREBALL' -> 'MAGE_PRIMAL_1_')."""
    parts = label.strip().upper().split("_")
    if len(parts) >= 3:
        return f"{parts[0]}_{parts[1]}_"
    if len(parts) == 2:
        return f"{parts[0]}_"
    return "CUSTOM_ABILITY_"


def extract_numeric_features(a: Ability) -> list[float]:
    """Извлекает очищенный вектор числовых признаков (заменяя -1 на 0)."""
    active_effects = sum(1 for e in a.get_effects() if e > 0)
    active_passives = sum(1 for p in a.get_passives() if p > 0)
    dmg = max(float(a.damage_mult), 0.0)
    hits = max(float(a.hit_count), 0.0)
    dur = max(float(a.duration), 0.0)
    mod = float(a.modifier_pct) if a.modifier_pct != -1.0 else 0.0

    return [
        float(a.type_category),
        float(a.type_use),
        max(float(a.cost), 0.0),
        max(float(a.cooldown), 0.0),
        float(a.target_type),
        float(a.target_range),
        float(a.aoe_primary),
        dmg,
        hits,
        dur,
        mod,
        float(max(a.element_type, 0)),
        float(active_effects),
        float(active_passives),
    ]


def _compute_balance_label(a: Ability) -> str:
    """Разметка баланса на основе игровых параметров DA2."""
    dmg = max(float(a.damage_mult), 0.0)
    hits = max(float(a.hit_count), 1.0)
    cost = max(float(a.cost), 0.0)
    cd = max(float(a.cooldown), 0.0)

    if a.type_use in (2, 3):
        if abs(a.modifier_pct) > 50.0 or dmg > 2.5:
            return "overpowered"
        return "balanced"

    effective_dmg = dmg * hits
    if effective_dmg == 0.0:
        if cost > 45.0 and cd > 45.0 and a.duration < 5.0:
            return "underpowered"
        if cost == 0.0 and cd < 10.0 and a.duration > 15.0:
            return "overpowered"
        return "balanced"

    resource_factor = (cost / 20.0) + (cd / 15.0) + 0.5
    power_ratio = effective_dmg / resource_factor

    if power_ratio > 2.4 or (cost == 0.0 and cd < 5.0 and effective_dmg > 2.0):
        return "overpowered"
    if power_ratio < 0.35:
        return "underpowered"
    return "balanced"


def train_all(data_path: Path = DATA_PATH, models_dir: Path = MODELS_DIR) -> None:
    """Обучает и сохраняет все 4 модели."""
    models_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Загрузка датасета из %s", data_path)
    abilities = parse_xls(data_path)
    if not abilities:
        logger.error("Датасет пуст или не прочитан: %s", data_path)
        raise RuntimeError(f"Не удалось загрузить способности из {data_path}")

    player_abilities = [
        a for a in abilities if a.type_category in (1, 2, 3) and a.type_use in (1, 2, 3)
    ]
    logger.info(
        "Всего записей: %d | Игровых способностей: %d",
        len(abilities),
        len(player_abilities),
    )

    # 1. Поиск прототипов (TF-IDF + NearestNeighbors)
    searchable = [a for a in abilities if a.label and not a.label.startswith("ABILITY_INVALID")]
    texts = [ability_to_text(a) for a in searchable]
    tfidf_proto = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=3000)
    x_text = tfidf_proto.fit_transform(texts)

    nn_model = NearestNeighbors(n_neighbors=min(5, len(searchable)), metric="cosine")
    nn_model.fit(x_text)

    metadata: list[dict[str, Any]] = [
        {
            "id": a.id,
            "label": a.label,
            "icon": a.icon,
            "type_category": a.type_category,
            "type_use": a.type_use,
            "cost": a.cost,
            "cooldown": a.cooldown,
            "damage_mult": a.damage_mult,
            "element_type": a.element_type,
            "script": a.script,
        }
        for a in searchable
    ]
    joblib.dump(
        {"vectorizer": tfidf_proto, "nn": nn_model, "metadata": metadata},
        models_dir / "prototype_finder.joblib",
    )
    logger.info("Модель 1 (prototype_finder) сохранена")

    # 2. Генератор префиксов .tlk (TF-IDF + LogisticRegression)
    prefixes = [extract_prefix(a.label) for a in player_abilities]
    prefix_counts: dict[str, int] = {}
    for p in prefixes:
        prefix_counts[p] = prefix_counts.get(p, 0) + 1

    x_prefix_texts = [
        f"cat_{a.type_category} use_{a.type_use} elem_{a.element_type} {ability_to_text(a)}"
        for a, p in zip(player_abilities, prefixes, strict=True)
        if prefix_counts[p] >= 2
    ]
    y_prefixes = [p for p in prefixes if prefix_counts[p] >= 2]

    prefix_pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=2000)),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
    prefix_pipeline.fit(x_prefix_texts, y_prefixes)
    joblib.dump(prefix_pipeline, models_dir / "tlk_prefix_clf.joblib")
    logger.info("Модель 2 (tlk_prefix_clf) сохранена (классов: %d)", len(set(y_prefixes)))

    # 3. Детектор лорности (IsolationForest)
    x_num = np.array([extract_numeric_features(a) for a in player_abilities], dtype=np.float64)
    iso_forest = IsolationForest(n_estimators=150, contamination=0.07, random_state=42)
    iso_forest.fit(x_num)
    joblib.dump(iso_forest, models_dir / "lore_detector.joblib")
    logger.info("Модель 3 (lore_detector) сохранена")

    # 4. Оценка баланса (HistGradientBoostingClassifier)
    y_balance = [_compute_balance_label(a) for a in player_abilities]
    balance_clf = HistGradientBoostingClassifier(
        max_iter=150,
        learning_rate=0.08,
        random_state=42,
    )
    balance_clf.fit(x_num, y_balance)
    joblib.dump(balance_clf, models_dir / "balance_evaluator.joblib")
    logger.info("Модель 4 (balance_evaluator) сохранена")


if __name__ == "__main__":
    train_all()
