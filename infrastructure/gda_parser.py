"""Парсер abi_base.xls (Excel Dragon Age, 115 столбцов) → список Ability."""

from pathlib import Path

import openpyxl

from domain.ability import Ability

# Полный маппинг: оригинальное имя колонки → поле Ability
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
    """Читает .xls с таблицей способностей (115 столбцов).

    Строка 1 — заголовки, строка 2 — типы, строки 3+ — данные.
    """
    wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    ws = wb.active

    col_index: dict[str, int] = {}
    for c in range(1, (ws.max_column or 0) + 1):
        name = str(ws.cell(row=1, column=c).value or "").strip()
        if name:
            col_index[name] = c

    if "ID" not in col_index:
        wb.close()
        raise ValueError("Колонка 'ID' не найдена в строке 1")

    abilities: list[Ability] = []

    for row in range(3, (ws.max_row or 0) + 1):
        raw_id = str(ws.cell(row=row, column=col_index["ID"]).value or "")
        if not raw_id.strip():
            continue

        values: dict[str, object] = {}

        for excel_col, field in _FIELD_MAP.items():
            col = col_index.get(excel_col)
            if col is None:
                continue
            raw = str(ws.cell(row=row, column=col).value or "").strip()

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
            abilities.append(Ability(**values))  # type: ignore[arg-type]
        except TypeError as e:
            print(f"Warning: row ID={raw_id}: {e}")

    wb.close()
    return abilities


def _default_for(field: str) -> object:
    if field in _STRING_FIELDS:
        return ""
    if field in _BOOL_FIELDS:
        return False
    if field in _FLOAT_FIELDS:
        return 0.0
    return 0
