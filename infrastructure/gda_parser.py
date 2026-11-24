"""Парсер abi_*.xls(x) (Excel Dragon Age, 115 столбцов) → список Ability."""

from pathlib import Path
from typing import Any

import openpyxl

from domain.ability import Ability

_FIELD_MAP: dict[str, str] = {
    # Блок 1: Идентификация
    "ID": "id",
    "Label": "label",
    "string_name": "name_strref",
    "string_description": "desc_strref",
    "icon": "icon",
    # Блок 2: Дерево
    "$B2DE6B6B": "parent_1",
    "$99F338A8": "parent_2",
    "$80E809E9": "parent_3",
    "$0CA45F1D": "branch_prereq",
    "prereq_investment": "prereq_investment",
    "prereq_level": "prereq_level",
    "$AFE104A2": "tree_x",
    "$B6FA35E3": "tree_y",
    "upgrade_1": "upgrade_1",
    "upgrade_2": "upgrade_2",
    "upgrade_3": "upgrade_3",
    "upgrade_4": "upgrade_4",
    # Блок 3: Тип и стоимость
    "flags": "flags",
    "type_category": "type_category",
    "$C04C7DA3": "type_cost",
    "type_use": "type_use",
    "Cost": "cost",
    "cooldown": "cooldown",
    "cooldown_group": "cooldown_group",
    # Блок 3: Таргетинг
    "target_type": "target_type",
    "target_auto": "target_auto",
    "target_range": "target_range",
    "projectile": "projectile",
    "projectile_secondary": "projectile_secondary",
    "aoe_primary": "aoe_primary",
    "aoe_secondary": "aoe_secondary",
    # Блок 4: Анимация
    "Animation": "animation",
    "animation_base": "animation_base",
    "animation_override": "animation_override",
    "draw_weapon": "draw_weapon",
    "weapon_trail": "weapon_trail",
    "ai_threat": "ai_threat",
    # Блок 4: Скрипт
    "Script": "script",
    "$CAC62EDA": "script_flag_1",
    "$7F8EACFE": "script_flag_2",
    # Блок 5: Эффекты
    "effect_1": "effect_1",
    "effect_2": "effect_2",
    "effect_3": "effect_3",
    "effect_4": "effect_4",
    "effect_5": "effect_5",
    "effect_6": "effect_6",
    "effect_7": "effect_7",
    "effect_8": "effect_8",
    "effect_9": "effect_9",
    "effect_10": "effect_10",
    # Блок 5: Пассивки
    "passive_1": "passive_1",
    "passive_2": "passive_2",
    "passive_3": "passive_3",
    "passive_4": "passive_4",
    "passive_5": "passive_5",
    "passive_6": "passive_6",
    "passive_7": "passive_7",
    "passive_8": "passive_8",
    "passive_9": "passive_9",
    "passive_10": "passive_10",
    # Блок 5: Float-параметры
    "float_1": "damage_mult",
    "float_2": "hit_count",
    "float_3": "duration",
    "float_4": "float_4",
    "float_5": "modifier_pct",
    "float_6": "float_6",
    "float_7": "float_7",
    "float_8": "float_8",
    "float_9": "float_9",
    "float_10": "float_10",
    "float_11": "float_11",
    "float_12": "float_12",
    # Блок 5: Int-параметры
    "int_1": "element_type",
    "int_2": "combo_strike",
    "int_3": "max_targets",
    # Блок 6: Звук
    "$A3229E72": "sound_bank",
    "$47AEAB21": "sound_event",
}

_STRING_FIELDS = {
    "label",
    "icon",
    "animation_base",
    "animation_override",
    "script",
    "sound_bank",
    "sound_event",
}
_BOOL_FIELDS = {"target_auto", "script_flag_1", "script_flag_2"}
_FLOAT_FIELDS = {
    "damage_mult",
    "hit_count",
    "duration",
    "float_4",
    "modifier_pct",
    "float_6",
    "float_7",
    "float_8",
    "float_9",
    "float_10",
    "float_11",
    "float_12",
    "cost",
    "cooldown",
    "ai_threat",
}


def parse_xls(filepath: str | Path) -> list[Ability]:
    """Читает .xls или .xlsx (115 столбцов)."""
    path = Path(filepath)
    suffix = path.suffix.lower()
    if suffix == ".xls":
        return _parse_old_xls(path)
    return _parse_xlsx(path)


def _parse_xlsx(path: Path) -> list[Ability]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active

    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if header_row is None:
        wb.close()
        raise ValueError("Файл пустой")

    col_index: dict[str, int] = {}
    for idx, cell_val in enumerate(header_row):
        name = str(cell_val or "").strip()
        if name:
            col_index[name] = idx

    if "ID" not in col_index:
        wb.close()
        raise ValueError("Колонка 'ID' не найдена")

    # Пропускаем вторую строку (типы колонок)
    next(rows_iter, None)

    abilities: list[Ability] = []
    empty_streak = 0

    for row_vals in rows_iter:
        id_idx = col_index["ID"]
        raw_id = str(
            row_vals[id_idx] if id_idx < len(row_vals) and row_vals[id_idx] is not None else ""
        ).strip()
        if not raw_id:
            empty_streak += 1
            if empty_streak > 20:
                break
            continue

        empty_streak = 0
        values: dict[str, Any] = {}
        for excel_col, field in _FIELD_MAP.items():
            col = col_index.get(excel_col)
            if col is None or col >= len(row_vals):
                continue
            cell_val = row_vals[col]
            raw = str(cell_val if cell_val is not None else "").strip()

            if not raw:
                values[field] = _default_for(field)
            elif field in _STRING_FIELDS:
                values[field] = raw
            elif field in _BOOL_FIELDS:
                values[field] = raw == "1"
            elif field in _FLOAT_FIELDS:
                values[field] = float(raw.replace(",", "."))
            else:
                try:
                    values[field] = int(raw)
                except ValueError:
                    values[field] = int(float(raw.replace(",", ".")))

        try:
            abilities.append(Ability(**values))
        except TypeError as e:
            print(f"Warning: row ID={raw_id}: {e}")

    wb.close()
    return abilities


def _parse_old_xls(path: Path) -> list[Ability]:
    import xlrd

    wb = xlrd.open_workbook(str(path))
    sheet = wb.sheet_by_index(0)

    headers: dict[str, int] = {}
    for c in range(sheet.ncols):
        name = str(sheet.cell_value(0, c)).strip()
        if name:
            headers[name] = c

    if "ID" not in headers:
        raise ValueError("Колонка 'ID' не найдена")

    abilities: list[Ability] = []

    for row in range(2, sheet.nrows):
        raw_id = str(sheet.cell_value(row, headers["ID"])).strip()
        if not raw_id or raw_id in ("0.0", "0"):
            continue

        values: dict[str, Any] = {}
        for excel_col, field in _FIELD_MAP.items():
            col = headers.get(excel_col)
            if col is None:
                continue
            raw = str(sheet.cell_value(row, col)).strip()

            if not raw or raw in ("0.0", "0", ""):
                values[field] = _default_for(field)
            elif field in _STRING_FIELDS:
                values[field] = raw
            elif field in _BOOL_FIELDS:
                values[field] = raw in ("1", "1.0")
            elif field in _FLOAT_FIELDS:
                values[field] = float(raw.replace(",", "."))
            else:
                try:
                    values[field] = int(float(raw.replace(",", ".")))
                except ValueError:
                    values[field] = _default_for(field)

        try:
            abilities.append(Ability(**values))
        except TypeError as e:
            print(f"Warning: row ID={raw_id}: {e}")

    return abilities


def _default_for(field: str) -> Any:
    if field in _STRING_FIELDS:
        return ""
    if field in _BOOL_FIELDS:
        return False
    if field in _FLOAT_FIELDS:
        return 0.0
    return 0
