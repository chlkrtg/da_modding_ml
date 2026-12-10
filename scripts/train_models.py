"""Обучение ML-моделей на датасете способностей DA2 (abi_*.gda + RU/EN TLK + пассивки)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import Pipeline

from infrastructure.bioware.gda import load_abi_base_df
from infrastructure.bioware.tlk import (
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
DATASET_JSON = Path("data/ability_descriptions_dataset.json")


def _to_int(val: Any, default: int = 0) -> int:
    try:
        if val is None or (isinstance(val, float) and val != val):
            return default
        s = str(val).strip()
        return int(float(s)) if s else default
    except (TypeError, ValueError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or (isinstance(val, float) and val != val):
            return default
        s = str(val).strip().replace(",", ".")
        return float(s) if s else default
    except (TypeError, ValueError):
        return default


def load_training_records() -> list[dict[str, Any]]:
    """Загружает объединённые записи из data/ability_descriptions_dataset.json или abi_*.gda."""
    df = load_abi_base_df()
    if df.empty:
        raise RuntimeError("Не удалось загрузить таблицы способностей из data/gda/")

    tlk_ru = load_tlk_strings("ru")
    tlk_en = load_tlk_strings("en")

    ds_by_id: dict[int, dict[str, Any]] = {}
    if DATASET_JSON.exists():
        try:
            raw_list = json.loads(DATASET_JSON.read_text(encoding="utf-8"))
            if isinstance(raw_list, list):
                ds_by_id = {
                    int(item["ability_id"]): item for item in raw_list if "ability_id" in item
                }
        except Exception as exc:
            logger.warning(
                "Не удалось прочитать %s (%s), собираем напрямую из GDA/TLK", DATASET_JSON, exc
            )

    records: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        abi_id = _to_int(row.get("ID"), 0)
        if abi_id <= 0:
            continue

        label = str(row.get("Label") or "").strip()
        icon = str(row.get("icon") or "").strip()
        script = str(row.get("Script") or "").strip()
        sound_bank = str(row.get("$A3229E72") or "").strip()
        name_strref = _to_int(row.get("string_name"), 0)
        desc_strref = _to_int(row.get("string_description"), 0)

        type_category = _to_int(row.get("type_category"), 0)
        type_use = _to_int(row.get("type_use"), 0)
        cost = _to_float(row.get("Cost"), 0.0)
        cooldown = _to_float(row.get("cooldown"), 0.0)
        target_type = _to_int(row.get("target_type"), 1)
        target_range = _to_int(row.get("target_range"), 0)
        aoe_primary = _to_int(row.get("aoe_primary"), 0)

        floats = [_to_float(row.get(f"float_{i}"), 0.0) for i in range(1, 13)]
        ints = [_to_int(row.get(f"int_{i}"), 0) for i in range(1, 4)]
        effects = [_to_int(row.get(f"effect_{i}"), 0) for i in range(1, 11)]
        passives = [_to_int(row.get(f"passive_{i}"), 0) for i in range(1, 11)]

        stats_ctx: dict[str, Any] = {
            "cost": cost,
            "cooldown": cooldown,
            **{f"float_{i}": floats[i - 1] for i in range(1, 13)},
            **{f"int_{i}": ints[i - 1] for i in range(1, 4)},
            **{f"passive_{i}": passives[i - 1] for i in range(1, 11)},
        }

        ds_item = ds_by_id.get(abi_id)
        if ds_item:
            name_ru = str(ds_item.get("name_ru") or "").strip()
            name_en = str(ds_item.get("name_en") or "").strip()
            raw_tlk_ru = str(ds_item.get("raw_tlk_ru") or "").strip()
            raw_tlk_en = str(ds_item.get("raw_tlk_en") or "").strip()
            formatted_ru = str(ds_item.get("formatted_ru") or "").strip()
            formatted_en = str(ds_item.get("formatted_en") or "").strip()
        else:
            name_ru = tlk_ru.get(name_strref, "").strip()
            name_en = tlk_en.get(name_strref, "").strip()
            raw_tlk_ru = tlk_ru.get(desc_strref, "").strip()
            raw_tlk_en = tlk_en.get(desc_strref, "").strip()
            formatted_ru = (
                format_da2_description(raw_tlk_ru, stats_ctx, lang="ru") if raw_tlk_ru else ""
            )
            formatted_en = (
                format_da2_description(raw_tlk_en, stats_ctx, lang="en") if raw_tlk_en else ""
            )

        passives_ru = resolve_ability_passives(stats_ctx, lang="ru")
        passives_en = resolve_ability_passives(stats_ctx, lang="en")
        tech_tokens = re.sub(r"[_.\-/]+", " ", f"{label} {icon} {script} {sound_bank}")

        full_text = (
            re.sub(
                r"\s+",
                " ",
                " ".join(
                    p
                    for p in (
                        name_ru,
                        name_en,
                        formatted_ru,
                        formatted_en,
                        " ".join(passives_ru),
                        " ".join(passives_en),
                        tech_tokens,
                    )
                    if p
                ),
            )
            .lower()
            .strip()
        )

        records.append(
            {
                "id": abi_id,
                "label": label,
                "name": name_ru or name_en or label,
                "name_ru": name_ru or label,
                "name_en": name_en or label,
                "icon": icon,
                "script": script,
                "name_strref": name_strref,
                "desc_strref": desc_strref,
                "type_category": type_category,
                "type_use": type_use,
                "cost": cost,
                "cooldown": cooldown,
                "target_type": target_type,
                "target_range": target_range,
                "aoe_primary": aoe_primary,
                "damage_mult": floats[0],
                "hit_count": floats[1],
                "duration": floats[2],
                "modifier_pct": floats[4],
                "element_type": ints[0],
                "floats": floats,
                "ints": ints,
                "effects": effects,
                "passives": passives,
                "raw_tlk_ru": raw_tlk_ru,
                "raw_tlk_en": raw_tlk_en,
                "formatted_ru": formatted_ru,
                "formatted_en": formatted_en,
                "search_text": full_text,
            }
        )

    return records


def extract_prefix(label: str) -> str:
    """Извлекает префикс ветки (например, 'MAGE_PRIMAL_1_FIREBALL' -> 'MAGE_PRIMAL_')."""
    parts = [p for p in label.strip().upper().split("_") if p]
    if len(parts) >= 2:
        return "_".join(parts[:2]) + "_"
    if len(parts) == 1:
        return f"{parts[0]}_"
    return "CUSTOM_ABILITY_"


def extract_numeric_features(rec: dict[str, Any]) -> list[float]:
    """Извлекает очищенный вектор числовых признаков (14 признаков)."""
    active_effects = sum(1 for e in rec["effects"] if e > 0)
    active_passives = sum(1 for p in rec["passives"] if p > 0)
    dmg = max(float(rec["damage_mult"]), 0.0)
    hits = max(float(rec["hit_count"]), 0.0)
    dur = max(float(rec["duration"]), 0.0)
    mod_raw = float(rec["modifier_pct"])
    mod = mod_raw if mod_raw != -1.0 else 0.0

    return [
        float(rec["type_category"]),
        float(rec["type_use"]),
        max(float(rec["cost"]), 0.0),
        max(float(rec["cooldown"]), 0.0),
        float(rec["target_type"]),
        float(rec["target_range"]),
        float(rec["aoe_primary"]),
        dmg,
        hits,
        dur,
        mod,
        float(max(int(rec["element_type"]), 0)),
        float(active_effects),
        float(active_passives),
    ]


def _compute_balance_label(rec: dict[str, Any]) -> str:
    """Разметка баланса на основе игровых параметров DA2."""
    dmg = max(float(rec["damage_mult"]), 0.0)
    hits = max(float(rec["hit_count"]), 1.0)
    cost = max(float(rec["cost"]), 0.0)
    cd = max(float(rec["cooldown"]), 0.0)
    dur = max(float(rec["duration"]), 0.0)
    mod = float(rec["modifier_pct"])

    if int(rec["type_use"]) in (2, 3):
        if abs(mod) > 50.0 or dmg > 2.5:
            return "overpowered"
        return "balanced"

    effective_dmg = dmg * hits
    if effective_dmg == 0.0:
        if cost > 45.0 and cd > 45.0 and dur < 5.0:
            return "underpowered"
        if cost == 0.0 and cd < 10.0 and dur > 15.0:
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
    records = load_training_records()
    if not records:
        raise RuntimeError("Датасет способностей пуст — проверьте data/gda/abilities/")

    player_abilities = [
        r for r in records if r["type_category"] in (1, 2, 3) and r["type_use"] in (1, 2, 3)
    ]
    logger.info(
        "Всего записей: %d | Игровых способностей: %d",
        len(records),
        len(player_abilities),
    )

    # 1. Двуязычный поиск прототипов и шаблонов .xml (TF-IDF + NearestNeighbors)
    searchable = [
        r
        for r in player_abilities
        if r["label"]
        and r["label"].startswith(("MAGE_", "WARRIOR_", "ROGUE_", "ABILITY_"))
        and not r["label"].startswith("ABILITY_INVALID")
        and not r["label"].endswith("_PREREQ")
        and r["name_strref"] > 0
    ]
    texts = [r["search_text"] for r in searchable]
    tfidf_proto = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        sublinear_tf=True,
        min_df=1,
        max_features=18000,
    )
    x_text = tfidf_proto.fit_transform(texts)

    nn_model = NearestNeighbors(n_neighbors=min(5, len(searchable)), metric="cosine")
    nn_model.fit(x_text)

    # 2. Классификатор префиксов .tlk / веток (TF-IDF + LogisticRegression)
    prefixes = [extract_prefix(r["label"]) for r in player_abilities]
    prefix_counts: dict[str, int] = {}
    for p in prefixes:
        prefix_counts[p] = prefix_counts.get(p, 0) + 1

    x_prefix_texts = [
        f"cat_{r['type_category']} use_{r['type_use']} elem_{r['element_type']} {r['search_text']}"
        for r, p in zip(player_abilities, prefixes, strict=True)
        if prefix_counts[p] >= 2
    ]
    y_prefixes = [p for p in prefixes if prefix_counts[p] >= 2]

    prefix_pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=6000)),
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

    # 3. Детектор соответствия механике и стилю игры
    # (текст + 14 числовых признаков -> IsolationForest)
    x_num = np.array([extract_numeric_features(r) for r in player_abilities], dtype=np.float64)
    lore_tfidf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=1500)
    x_lore_text = lore_tfidf.fit_transform([r["search_text"] for r in player_abilities])
    x_lore_combined = hstack([x_lore_text, csr_matrix(x_num * 0.05)]).toarray()

    iso_forest = IsolationForest(n_estimators=250, contamination=0.07, random_state=42)
    iso_forest.fit(x_lore_combined)
    inlier_ratio = float(np.mean(iso_forest.predict(x_lore_combined) == 1))
    joblib.dump(
        {"detector": iso_forest, "vectorizer": lore_tfidf, "num_weight": 0.05},
        models_dir / "lore_detector.joblib",
    )
    logger.info("Модель 3 (lore_detector) сохранена | inlier_ratio=%.3f", inlier_ratio)

    # 4. Оценка баланса (HistGradientBoostingClassifier + кросс-валидация)
    y_balance = [_compute_balance_label(r) for r in player_abilities]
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
        "tlk_entries": sum(1 for r in records if r["raw_tlk_ru"] or r["raw_tlk_en"]),
        "prefix_classes": len(set(y_prefixes)),
        "prefix_train_accuracy": round(prefix_acc, 4),
        "lore_inlier_ratio": round(inlier_ratio, 4),
        "balance_cv_f1_macro": round(float(np.mean(cv_scores)), 4),
        "balance_train_f1_macro": round(train_f1, 4),
    }

    metadata: list[dict[str, Any]] = [
        {
            "id": r["id"],
            "label": r["label"],
            "name": r["name"],
            "name_ru": r["name_ru"],
            "name_en": r["name_en"],
            "icon": r["icon"],
            "type_category": r["type_category"],
            "type_use": r["type_use"],
            "cost": r["cost"],
            "cooldown": r["cooldown"],
            "damage_mult": r["damage_mult"],
            "hit_count": r["hit_count"],
            "duration": r["duration"],
            "modifier_pct": r["modifier_pct"],
            "element_type": r["element_type"],
            "script": r["script"],
            "raw_tlk_ru": r["raw_tlk_ru"],
            "raw_tlk_en": r["raw_tlk_en"],
            "formatted_ru": r["formatted_ru"],
        }
        for r in searchable
    ]
    joblib.dump(
        {"vectorizer": tfidf_proto, "nn": nn_model, "metadata": metadata, "metrics": metrics},
        models_dir / "prototype_finder.joblib",
    )
    logger.info("Модель 1 (prototype_finder) сохранена | метрики: %s", metrics)
    return metrics


if __name__ == "__main__":
    train_all()
