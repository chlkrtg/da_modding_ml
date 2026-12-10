"""Сбор обучающего датасета описаний и параметров способностей из всех abi_*.gda и .tlk."""

from __future__ import annotations

import csv
import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd

from infrastructure.bioware.gda import load_abi_base_df
from infrastructure.bioware.tlk import format_da2_description, load_tlk_strings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _to_int(val: Any, default: int = 0) -> int:
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return default
        s = str(val).strip()
        return int(float(s)) if s else default
    except (TypeError, ValueError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return default
        s = str(val).strip().replace(",", ".")
        return float(s) if s else default
    except (TypeError, ValueError):
        return default


def _clean_plain_text(formatted: str) -> str:
    """Убирает служебные маркеры иконок и лишние переносы из отформатированного текста."""
    txt = re.sub(r"\[\[ICON:[^\]]+\]\]", "", formatted)
    txt = re.sub(r"\s+", " ", txt)
    return txt.strip()


def extract_dataset(out_dir: Path) -> list[dict[str, Any]]:
    """Объединяет записи из всех abi_*.gda с русским и английским TLK."""
    df = load_abi_base_df()
    if df.empty:
        logger.error("Таблицы abi_*.gda / abi_*.xlsx не найдены в data/gda/")
        return []

    tlk_ru = load_tlk_strings("ru")
    tlk_en = load_tlk_strings("en")
    logger.info(
        "Загружено строк из abi_*: %d | TLK RU: %d | TLK EN: %d",
        len(df),
        len(tlk_ru),
        len(tlk_en),
    )

    records: list[dict[str, Any]] = []
    seen_desc_ids: set[int] = set()

    for _, row in df.iterrows():
        abi_id = _to_int(row.get("ID"), 0)
        label = str(row.get("Label") or "").strip()
        name_strref = _to_int(row.get("string_name"), 0)
        desc_strref = _to_int(row.get("string_description"), 0)

        if abi_id <= 0 or desc_strref <= 0:
            continue

        raw_ru = tlk_ru.get(desc_strref, "").strip()
        raw_en = tlk_en.get(desc_strref, "").strip()
        if not raw_ru and not raw_en:
            continue

        stats: dict[str, Any] = {
            "type_use": _to_int(row.get("type_use"), 0),
            "cost": _to_float(row.get("Cost"), 0.0),
            "cooldown": _to_float(row.get("cooldown"), 0.0),
            "prereq_level": _to_int(row.get("prereq_level"), 0),
            "prereq_investment": _to_int(row.get("prereq_investment"), 0),
        }
        for i in range(1, 13):
            stats[f"float_{i}"] = _to_float(row.get(f"float_{i}"), 0.0)
        for i in range(1, 4):
            stats[f"int_{i}"] = _to_int(row.get(f"int_{i}"), 0)
        for i in range(1, 11):
            stats[f"passive_{i}"] = _to_int(row.get(f"passive_{i}"), 0)

        formatted_ru = format_da2_description(raw_ru, stats, lang="ru") if raw_ru else ""
        formatted_en = format_da2_description(raw_en, stats, lang="en") if raw_en else ""

        non_zero_stats = {
            k: v
            for k, v in stats.items()
            if (isinstance(v, float) and abs(v) > 1e-9) or (isinstance(v, int) and v != 0)
        }

        records.append(
            {
                "ability_id": abi_id,
                "label": label,
                "name_strref": name_strref,
                "desc_strref": desc_strref,
                "is_unique_desc_strref": desc_strref not in seen_desc_ids,
                "name_ru": tlk_ru.get(name_strref, "").strip(),
                "name_en": tlk_en.get(name_strref, "").strip(),
                "raw_tlk_ru": raw_ru,
                "raw_tlk_en": raw_en,
                "formatted_ru": formatted_ru,
                "formatted_en": formatted_en,
                "clean_ru": _clean_plain_text(formatted_ru),
                "clean_en": _clean_plain_text(formatted_en),
                "stats": stats,
                "non_zero_stats": non_zero_stats,
            }
        )
        seen_desc_ids.add(desc_strref)

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "ability_descriptions_dataset.json"
    json_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_path = out_dir / "ability_descriptions_dataset.csv"
    csv_fields = [
        "ability_id",
        "label",
        "name_strref",
        "desc_strref",
        "is_unique_desc_strref",
        "name_ru",
        "name_en",
        "raw_tlk_ru",
        "raw_tlk_en",
        "clean_ru",
        "clean_en",
        "non_zero_stats",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for rec in records:
            row_out = {k: rec[k] for k in csv_fields}
            row_out["non_zero_stats"] = json.dumps(rec["non_zero_stats"], ensure_ascii=False)
            writer.writerow(row_out)

    logger.info(
        "Сохранено %d записей (уникальных desc_strref: %d) -> %s и %s",
        len(records),
        len(seen_desc_ids),
        json_path,
        csv_path,
    )
    return records


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    extract_dataset(base_dir / "data")
