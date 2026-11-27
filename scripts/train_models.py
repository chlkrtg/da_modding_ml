"""Скрипт обучения 4 ML-моделей на объединённых данных abi_*.xlsx + TLK .xml + пассивках."""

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
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import Pipeline

from domain.ability import Ability
from infrastructure.gda_parser import _find_all_gda_tables, parse_xls
from infrastructure.tlk_parser import (
    format_da2_description,
    load_tlk_strings,
    resolve_ability_passives,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

MODELS_DIR = Path("ml_api/models")


def load_all_abilities() -> list[Ability]:
    """Загружает и дедуплицирует способности из всех abi_*.xlsx в data/gda/abilities/."""
    files = _find_all_gda_tables("abi_", sub_folder="abilities")
    if not files:
        fallback = Path("data/abi_base.xlsx")
        if fallback.exists():
            files = [fallback]

    by_id: dict[int, Ability] = {}
    for path in files:
        logger.info("Чтение таблицы способностей: %s", path)
        for ab in parse_xls(path):
            if ab.id > 0:
                by_id[ab.id] = ab
    return list(by_id.values())


def _ability_stats_dict(a: Ability) -> dict[str, Any]:
    """Собирает словарь числовых параметров для подстановки в TLK-описание."""
    stats: dict[str, Any] = {
        "float_1": a.damage_mult,
        "float_2": a.hit_count,
        "float_3": a.duration,
        "float_4": a.float_4,
        "float_5": a.modifier_pct,
        "float_6": a.float_6,
        "float_7": a.float_7,
        "float_8": a.float_8,
        "float_9": a.float_9,
        "float_10": a.float_10,
        "float_11": a.float_11,
        "float_12": a.float_12,
        "int_1": a.element_type,
        "int_2": a.combo_strike,
        "int_3": a.max_targets,
    }
    passives = a.get_passives()
    for idx, pid in enumerate(passives, start=1):
        stats[f"passive_{idx}"] = pid
    return stats


def build_localized_texts(
    abilities: list[Ability],
    tlk_strings: dict[int, str],
) -> tuple[dict[int, str], dict[int, str]]:
    """Возвращает словари {id: localized_name} и {id: full_search_text}
    с русским TLK и пассивками."""
    id_to_name: dict[int, str] = {}
    id_to_text: dict[int, str] = {}

    for a in abilities:
        loc_name = tlk_strings.get(a.name_strref, "").strip()
        raw_desc = tlk_strings.get(a.desc_strref, "").strip()
        stats_ctx = _ability_stats_dict(a)
        formatted_desc = format_da2_description(raw_desc, stats_ctx)
        passive_lines = resolve_ability_passives(stats_ctx)

        tech_tokens = re.sub(r"[_.\-/]+", " ", f"{a.label} {a.icon} {a.script} {a.sound_bank}")
        full_parts = [
            loc_name,
            formatted_desc,
            " ".join(passive_lines),
            tech_tokens,
        ]
        clean_text = re.sub(r"\s+", " ", " ".join(p for p in full_parts if p)).lower().strip()
        id_to_name[a.id] = loc_name or a.label
        id_to_text[a.id] = clean_text

    return id_to_name, id_to_text


def extract_prefix(label: str) -> str:
    """Извлекает префикс ветки (например, 'MAGE_PRIMAL_1_FIREBALL' -> 'MAGE_PRIMAL_')."""
    parts = [p for p in label.strip().upper().split("_") if p]
    if len(parts) >= 2:
        return "_".join(parts[:2]) + "_"
    if len(parts) == 1:
        return f"{parts.pop(0)}_"
    return "CUSTOM_ABILITY_"


def extract_numeric_features(a: Ability) -> list[float]:
    """Извлекает очищенный вектор числовых признаков (14 признаков)."""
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


def train_all(models_dir: Path = MODELS_DIR) -> dict[str, Any]:
    """Обучает, валидирует и сохраняет все 4 модели."""
    models_dir.mkdir(parents=True, exist_ok=True)
    abilities = load_all_abilities()
    if not abilities:
        logger.error("Датасет способностей пуст — проверьте data/gda/abilities/*.xlsx")
        raise RuntimeError("Не удалось загрузить способности из data/gda/abilities/")

    tlk_strings = load_tlk_strings()
    id_to_name, id_to_text = build_localized_texts(abilities, tlk_strings)

    player_abilities = [
        a for a in abilities if a.type_category in (1, 2, 3) and a.type_use in (1, 2, 3)
    ]
    logger.info(
        "Всего записей: %d | Игровых способностей: %d | TLK-строк: %d",
        len(abilities),
        len(player_abilities),
        len(tlk_strings),
    )

    # 1. Поиск прототипов (TF-IDF + NearestNeighbors)
    searchable = [
        a
        for a in player_abilities
        if a.label
        and a.label.startswith(("MAGE_", "WARRIOR_", "ROGUE_", "ABILITY_"))
        and not a.label.startswith("ABILITY_INVALID")
        and not a.label.endswith("_PREREQ")
        and a.name_strref > 0
    ]
    texts = [id_to_text[a.id] for a in searchable]
    tfidf_proto = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        max_features=8000,
    )
    x_text = tfidf_proto.fit_transform(texts)

    nn_model = NearestNeighbors(n_neighbors=min(5, len(searchable)), metric="cosine")
    nn_model.fit(x_text)

    # 2. Генератор префиксов .tlk (TF-IDF + LogisticRegression)
    prefixes = [extract_prefix(a.label) for a in player_abilities]
    prefix_counts: dict[str, int] = {}
    for p in prefixes:
        prefix_counts[p] = prefix_counts.get(p, 0) + 1

    x_prefix_texts = [
        f"cat_{a.type_category} use_{a.type_use} elem_{a.element_type} {id_to_text[a.id]}"
        for a, p in zip(player_abilities, prefixes, strict=True)
        if prefix_counts[p] >= 2
    ]
    y_prefixes = [p for p in prefixes if prefix_counts[p] >= 2]

    prefix_pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=5000)),
            ("clf", LogisticRegression(max_iter=1000, C=2.0, random_state=42)),
        ]
    )
    prefix_pipeline.fit(x_prefix_texts, y_prefixes)
    prefix_acc = float(accuracy_score(y_prefixes, prefix_pipeline.predict(x_prefix_texts)))
    joblib.dump(prefix_pipeline, models_dir / "tlk_prefix_clf.joblib")
    logger.info(
        "Модель 2 (tlk_prefix_clf) сохранена | классов: %d | train_acc=%.3f",
        len(set(y_prefixes)),
        prefix_acc,
    )

    # 3. Детектор лорности (IsolationForest)
    x_num = np.array([extract_numeric_features(a) for a in player_abilities], dtype=np.float64)
    iso_forest = IsolationForest(n_estimators=200, contamination=0.07, random_state=42)
    iso_forest.fit(x_num)
    inlier_ratio = float(np.mean(iso_forest.predict(x_num) == 1))
    joblib.dump(iso_forest, models_dir / "lore_detector.joblib")
    logger.info("Модель 3 (lore_detector) сохранена | inlier_ratio=%.3f", inlier_ratio)

    # 4. Оценка баланса (HistGradientBoostingClassifier + кросс-валидация)
    y_balance = [_compute_balance_label(a) for a in player_abilities]
    balance_clf = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.07,
        max_depth=5,
        random_state=42,
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(balance_clf, x_num, y_balance, cv=cv, scoring="f1_macro")
    balance_clf.fit(x_num, y_balance)
    train_f1 = float(f1_score(y_balance, balance_clf.predict(x_num), average="macro"))
    joblib.dump(balance_clf, models_dir / "balance_evaluator.joblib")
    logger.info(
        "Модель 4 (balance_evaluator) сохранена | CV F1-macro=%.3f | train F1-macro=%.3f",
        float(np.mean(cv_scores)),
        train_f1,
    )

    metrics = {
        "total_abilities": len(searchable),
        "player_abilities": len(player_abilities),
        "tlk_entries": len(tlk_strings),
        "prefix_classes": len(set(y_prefixes)),
        "prefix_train_accuracy": round(prefix_acc, 4),
        "lore_inlier_ratio": round(inlier_ratio, 4),
        "balance_cv_f1_macro": round(float(np.mean(cv_scores)), 4),
        "balance_train_f1_macro": round(train_f1, 4),
    }

    metadata: list[dict[str, Any]] = [
        {
            "id": a.id,
            "label": a.label,
            "name": id_to_name[a.id],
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
        {"vectorizer": tfidf_proto, "nn": nn_model, "metadata": metadata, "metrics": metrics},
        models_dir / "prototype_finder.joblib",
    )
    logger.info("Модель 1 (prototype_finder) сохранена | метрики: %s", metrics)
    return metrics


if __name__ == "__main__":
    train_all()
