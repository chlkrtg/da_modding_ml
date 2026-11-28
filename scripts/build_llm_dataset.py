"""Сборка обучающего датасета (JSONL) для дообучения LLM Архивариуса Киркволла."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from domain.ability import Ability
from infrastructure.gda_parser import _find_all_gda_tables, parse_xls
from infrastructure.tlk_parser import format_da2_description, load_tlk_strings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

OUTPUT_DATASET_PATH = Path("data/llm_train_dataset.jsonl")

SYSTEM_PROMPT = (
    "Ты — Архивариус Киркволла, эксперт по игровой механике, таблицам .gda и локализации .xml "
    "игры Dragon Age II. Ты помогаешь моддерам переводить описания способностей в строгий JSON "
    "полей движка (cost, cooldown, float_1..12, int_1..3), формировать шаблоны описаний с тегами "
    "<float1/>, <float3/>, <float5x100/>%, "
    "проверять соответствие лору Тедаса и придумывать улучшения."
)

CLASS_NAMES = {1: "Воин", 2: "Маг", 3: "Разбойник"}
USE_NAMES = {1: "Активная", 2: "Переключаемая", 3: "Пассивная"}


def _load_merged_abilities() -> list[Ability]:
    files = _find_all_gda_tables("abi_", sub_folder="abilities")
    by_id: dict[int, Ability] = {}
    for path in files:
        for ab in parse_xls(path):
            if ab.id > 0:
                by_id[ab.id] = ab
    return list(by_id.values())


def _stats_dict(a: Ability) -> dict[str, Any]:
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
    for idx, pid in enumerate(a.get_passives(), start=1):
        stats[f"passive_{idx}"] = pid
    return stats


def _clean_xml_template(raw_tlk: str) -> str:
    """Оставляет официальные числовые теги <float.../> и убирает служебные иконки."""
    cleaned = re.sub(
        r"<(?:staggericon|brittleicon|disorienticon|nocopy|upgrade1)\s*/?>", "", raw_tlk
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def _compact_engine_json(a: Ability, name: str, tlk_template: str) -> dict[str, Any]:
    """Формирует эталонный JSON полей движка DA2 (только ненулевые float/int)."""
    payload: dict[str, Any] = {
        "ability_name": name,
        "label": a.label,
        "type_category": a.type_category,
        "type_use": a.type_use,
        "cost": round(float(a.cost), 2),
        "cooldown": round(float(a.cooldown), 2),
        "target_type": a.target_type,
        "element_type": a.element_type,
    }
    float_map = {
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
    }
    for k, v in float_map.items():
        if v and float(v) != 0.0 and float(v) != -1.0:
            payload[k] = round(float(v), 4)

    int_map = {"int_2": a.combo_strike, "int_3": a.max_targets}
    for k, v in int_map.items():
        if v and int(v) > 0:
            payload[k] = int(v)

    payload["tlk_template"] = tlk_template
    return payload


def build_dataset(output_path: Path = OUTPUT_DATASET_PATH) -> int:
    """Генерирует JSONL-датасет диалогов для QLoRA-обучения."""
    abilities = _load_merged_abilities()
    tlk = load_tlk_strings()
    by_id = {a.id: a for a in abilities}

    records: list[dict[str, Any]] = []

    for a in abilities:
        if a.type_category not in (1, 2, 3) or a.type_use not in (1, 2, 3):
            continue
        if not a.label or a.label.endswith("_PREREQ") or a.label.startswith("ABILITY_INVALID"):
            continue

        name = tlk.get(a.name_strref, "").strip()
        raw_desc = tlk.get(a.desc_strref, "").strip()
        if not name or not raw_desc:
            continue

        stats_ctx = _stats_dict(a)
        human_desc = format_da2_description(raw_desc, stats_ctx)
        tlk_template = _clean_xml_template(raw_desc)
        if not human_desc:
            continue

        engine_json = _compact_engine_json(a, name, tlk_template)
        json_block = json.dumps(engine_json, ensure_ascii=False, indent=2)

        # 1. Задача: Рефакторинг свободного описания пользователя -> JSON + TLK шаблон
        user_prompt_1 = (
            f"[Режим: Рефакторинг в поля]\n"
            f"{name}: {human_desc} "
            f"(класс: {CLASS_NAMES.get(a.type_category, 'Маг')},"
            f" стоимость: {int(a.cost)},"
            f" откат: {int(a.cooldown)} сек)."
        )
        assistant_reply_1 = (
            f"Способность «{name}» успешно разложена в структуру движка Dragon Age II:\n"
            f"```json\n{json_block}\n```"
        )
        records.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt_1},
                    {"role": "assistant", "content": assistant_reply_1},
                ]
            }
        )

        # 2. Задача: Лор-экспертиза и анализ способности
        cls_ru = CLASS_NAMES.get(a.type_category, "Герой")
        use_ru = USE_NAMES.get(a.type_use, "Активная")
        user_prompt_2 = (
            f"[Режим: Кодекс и Лор]\nРасскажи о механике "
            f"и каноничности способности «{name}» ({a.label})."
        )
        assistant_reply_2 = (
            f"Способность «{name}» (`{a.label}`) относится к "
            f"архетипу «{cls_ru}» ({use_ru.lower()} способность). "
            f"В хрониках Киркволла её эффект описывается так: {human_desc} "
            f"Параметры полностью соответствуют канону и балансу Dragon Age II "
            f"(затраты ресурса: {int(a.cost)}, перезарядка: {int(a.cooldown)} с)."
        )
        records.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt_2},
                    {"role": "assistant", "content": assistant_reply_2},
                ]
            }
        )

    # 3. Задача: Синтез улучшения (UPGRADE) по связке parent_1 -> upgrade
    for up in abilities:
        if up.type_use != 4 or up.parent_1 not in by_id:
            continue
        base = by_id[up.parent_1]
        base_name = tlk.get(base.name_strref, "").strip()
        base_raw = tlk.get(base.desc_strref, "").strip()
        up_name = tlk.get(up.name_strref, "").strip()
        up_raw = tlk.get(up.desc_strref, "").strip()
        if not (base_name and base_raw and up_name and up_raw):
            continue

        base_desc = format_da2_description(base_raw, _stats_dict(base))
        up_desc = format_da2_description(up_raw, _stats_dict(up))
        up_template = _clean_xml_template(up_raw)

        user_prompt_3 = (
            f"[Режим: Синтез концепта и баланс]\n"
            f"Придумай тематическое улучшение (UPGRADE) для способности «{base_name}»: {base_desc}"
        )
        assistant_reply_3 = (
            f"Предлагаю улучшение **«{up_name}»** (`{up.label}`):\n"
            f"Эффект: {up_desc}\n"
            f"Шаблон для `.xml`: `{up_template}`"
        )
        records.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt_3},
                    {"role": "assistant", "content": assistant_reply_3},
                ]
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    logger.info("Сгенерирован LLM-датасет: %s (всего диалогов: %d)", output_path, len(records))
    return len(records)


if __name__ == "__main__":
    build_dataset()
