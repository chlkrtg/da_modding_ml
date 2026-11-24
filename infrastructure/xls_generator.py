"""Генератор .xlsx из Ability для официальной утилиты Bioware."""

from pathlib import Path

import openpyxl
import xlwt

from domain.ability import Ability

# Типы колонок в строке 2 (должны совпадать с оригиналом)
_TYPES: list[str] = [
    "int",  # 1  ID
    "string",  # 2  Label
    "int",  # 3  string_name
    "int",  # 4  string_description
    "int",  # 5  $1ABD6665
    "string",  # 6  icon
    "int",  # 7  $BE5E5317
    "int",  # 8  $34FDF97C
    "int",  # 9  $E34F30D9
    "string",  # 10 $2871D9F7
    "int",  # 11 $B2DE6B6B
    "int",  # 12 $99F338A8
    "int",  # 13 $80E809E9
    "int",  # 14 $0CA45F1D
    "int",  # 15 prereq_investment
    "int",  # 16 prereq_level
    "int",  # 17 $535458ED
    "int",  # 18 $2150237A
    "int",  # 19 $78790B2E
    "int",  # 20 $0A7D70B9
    "int",  # 21 $AFE104A2 (tree_x)
    "int",  # 22 $B6FA35E3 (tree_y)
    "int",  # 23 upgrade_1
    "int",  # 24 upgrade_2
    "int",  # 25 upgrade_3
    "int",  # 26 upgrade_4
    "int",  # 27 $7FB0AE9F
    "int",  # 28 $549DFD5C
    "int",  # 29 flags
    "int",  # 30 type_category
    "int",  # 31 $C04C7DA3
    "int",  # 32 type_cost
    "int",  # 33 type_use
    "float",  # 34 Cost
    "float",  # 35 cooldown
    "int",  # 36 cooldown_group
    "bool",  # 37 $91C88311
    "int",  # 38 target_type
    "bool",  # 39 target_auto
    "int",  # 40 target_range
    "int",  # 41 $650E5503
    "int",  # 42 projectile
    "int",  # 43 projectile_secondary
    "int",  # 44 aoe_primary
    "int",  # 45 $11FF8752
    "int",  # 46 aoe_secondary
    "int",  # 47 $84C3D6DA
    "int",  # 48 Animation
    "int",  # 49 $D050C209
    "int",  # 50 $B77347EA
    "int",  # 51 $420BEBDD
    "int",  # 52 $25393883
    "string",  # 53 animation_base
    "string",  # 54 animation_override
    "string",  # 55 $FAE02D96
    "bool",  # 56 $86538AF0
    "int",  # 57 draw_weapon
    "int",  # 58 weapon_trail
    "float",  # 59 ai_threat
    "string",  # 60 Script
    "bool",  # 61 $CAC62EDA
    "bool",  # 62 $7F8EACFE
    "int",  # 63 $E8EFCE00
    "int",  # 64 $BC1BA37F
    "int",  # 65 $9736F0BC
    "int",  # 66 $8E2DC1FD
    "int",  # 67 $C16C573A
    "int",  # 68 $D877667B
    "int",  # 69 $F35A35B8
    "int",  # 70 $EA4104F9
    "int",  # 71 $6DD91836
    "int",  # 72 $74C22977
    "int",  # 73 $79E70F7C
    "int",  # 74 $60FC3E3D
    "int",  # 75 $4BD16DFE
    "int",  # 76 effect_1
    "int",  # 77 effect_2
    "int",  # 78 effect_3
    "int",  # 79 effect_4
    "int",  # 80 effect_5
    "int",  # 81 effect_6
    "int",  # 82 effect_7
    "int",  # 83 effect_8
    "int",  # 84 effect_9
    "int",  # 85 effect_10
    "int",  # 86 passive_1
    "int",  # 87 passive_2
    "int",  # 88 passive_3
    "int",  # 89 passive_4
    "int",  # 90 passive_5
    "int",  # 91 passive_6
    "int",  # 92 passive_7
    "int",  # 93 passive_8
    "int",  # 94 passive_9
    "int",  # 95 passive_10
    "float",  # 96 float_1
    "float",  # 97 float_2
    "float",  # 98 float_3
    "float",  # 99 float_4
    "float",  # 100 float_5
    "float",  # 101 float_6
    "float",  # 102 float_7
    "float",  # 103 float_8
    "float",  # 104 float_9
    "float",  # 105 float_10
    "float",  # 106 float_11
    "float",  # 107 float_12
    "int",  # 108 int_1
    "int",  # 109 int_2
    "int",  # 110 int_3
    "string",  # 111 $A3229E72
    "string",  # 112 $5E1D8474
    "string",  # 113 $47AEAB21
    "string",  # 114 $297D9D31
    "int",  # 115 $080D1434
]

# Порядок колонок (115) в том же порядке, что и в оригинале
_HEADERS: list[str] = [
    "ID",
    "Label",
    "string_name",
    "string_description",
    "$1ABD6665",
    "icon",
    "$BE5E5317",
    "$34FDF97C",
    "$E34F30D9",
    "$2871D9F7",
    "$B2DE6B6B",
    "$99F338A8",
    "$80E809E9",
    "$0CA45F1D",
    "prereq_investment",
    "prereq_level",
    "$535458ED",
    "$2150237A",
    "$78790B2E",
    "$0A7D70B9",
    "$AFE104A2",
    "$B6FA35E3",
    "upgrade_1",
    "upgrade_2",
    "upgrade_3",
    "upgrade_4",
    "$7FB0AE9F",
    "$549DFD5C",
    "flags",
    "type_category",
    "$C04C7DA3",
    "type_cost",
    "type_use",
    "Cost",
    "cooldown",
    "cooldown_group",
    "$91C88311",
    "target_type",
    "target_auto",
    "target_range",
    "$650E5503",
    "projectile",
    "projectile_secondary",
    "aoe_primary",
    "$11FF8752",
    "aoe_secondary",
    "$84C3D6DA",
    "Animation",
    "$D050C209",
    "$B77347EA",
    "$420BEBDD",
    "$25393883",
    "animation_base",
    "animation_override",
    "$FAE02D96",
    "$86538AF0",
    "draw_weapon",
    "weapon_trail",
    "ai_threat",
    "Script",
    "$CAC62EDA",
    "$7F8EACFE",
    "$E8EFCE00",
    "$BC1BA37F",
    "$9736F0BC",
    "$8E2DC1FD",
    "$C16C573A",
    "$D877667B",
    "$F35A35B8",
    "$EA4104F9",
    "$6DD91836",
    "$74C22977",
    "$79E70F7C",
    "$60FC3E3D",
    "$4BD16DFE",
    "effect_1",
    "effect_2",
    "effect_3",
    "effect_4",
    "effect_5",
    "effect_6",
    "effect_7",
    "effect_8",
    "effect_9",
    "effect_10",
    "passive_1",
    "passive_2",
    "passive_3",
    "passive_4",
    "passive_5",
    "passive_6",
    "passive_7",
    "passive_8",
    "passive_9",
    "passive_10",
    "float_1",
    "float_2",
    "float_3",
    "float_4",
    "float_5",
    "float_6",
    "float_7",
    "float_8",
    "float_9",
    "float_10",
    "float_11",
    "float_12",
    "int_1",
    "int_2",
    "int_3",
    "$A3229E72",
    "$5E1D8474",
    "$47AEAB21",
    "$297D9D31",
    "$080D1434",
]


def generate_xls(
    abilities: list[Ability],
    filepath: str | Path,
) -> Path:
    """Создаёт .xls (старый бинарный формат) для ExcelProcessor."""

    path = Path(filepath)
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sheet1")

    # Строка 1: заголовки
    for col_idx, header in enumerate(_HEADERS):
        ws.write(0, col_idx, header)

    # Строка 2: типы
    for col_idx, col_type in enumerate(_TYPES):
        ws.write(1, col_idx, col_type)

    # Данные
    for row_offset, ability in enumerate(abilities):
        row = 2 + row_offset
        values = _ability_to_values(ability)
        for col_idx, val in enumerate(values):
            ws.write(row, col_idx, val)

    wb.save(str(path))
    return path


def generate_xlsx(
    abilities: list[Ability],
    filepath: str | Path,
    *,
    include_types_row: bool = True,
) -> Path:
    """Создаёт .xlsx-файл из списка способностей.

    Args:
        abilities: список Ability
        filepath: путь для сохранения
        include_types_row: добавить строку типов (строка 2)
    """
    path = Path(filepath)

    wb = openpyxl.Workbook()
    ws = wb.active

    # Строка 1: заголовки
    for col_idx, header in enumerate(_HEADERS, start=1):
        ws.cell(row=1, column=col_idx, value=header)

    # Строка 2: типы — ТОЧНЫЕ, как в оригинале
    if include_types_row:
        for col_idx, col_type in enumerate(_TYPES, start=1):
            ws.cell(row=2, column=col_idx, value=col_type)

    # Строки данных, начиная с 3
    for row_offset, ability in enumerate(abilities):
        row = 3 + row_offset
        _write_ability_row(ws, row, ability)

    wb.save(path)
    return path


def _write_ability_row(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    row: int,
    a: Ability,
) -> None:
    """Записывает одну способность в строку."""
    values = _ability_to_values(a)
    for col_idx, val in enumerate(values, start=1):
        if col_idx <= len(_HEADERS):
            ws.cell(row=row, column=col_idx, value=val)


def _ability_to_values(a: Ability) -> list[object]:
    """Преобразует Ability → список значений для 115 столбцов."""
    effects = a.get_effects()
    passives = a.get_passives()
    floats = a.get_floats()
    ints = a.get_ints()

    return [
        # 1-5: ID, Label, strref'ы
        a.id,
        a.label,
        a.name_strref,
        a.desc_strref,
        0,
        # 6-10: иконка, хэши
        a.icon,
        0,
        0,
        0,
        "",
        # 11-16: родители, требования
        a.parent_1,
        a.parent_2,
        a.parent_3,
        a.branch_prereq,
        a.prereq_investment,
        a.prereq_level,
        # 17-20: резерв
        0,
        0,
        0,
        0,
        # 21-22: координаты дерева
        a.tree_x,
        a.tree_y,
        # 23-26: улучшения
        a.upgrade_1,
        a.upgrade_2,
        a.upgrade_3,
        a.upgrade_4,
        # 27-28: иммунитеты
        0,
        0,
        # 29-36: тип и стоимость
        a.flags,
        a.type_category,
        a.type_cost,
        a.type_cost,
        a.type_use,
        a.cost,
        a.cooldown,
        a.cooldown_group,
        # 37-47: таргетинг
        0,
        a.target_type,
        int(a.target_auto),
        a.target_range,
        0,
        a.projectile,
        a.projectile_secondary,
        a.aoe_primary,
        0,
        a.aoe_secondary,
        0,
        # 48-59: анимация
        a.animation,
        0,
        0,
        0,
        0,
        a.animation_base,
        a.animation_override,
        "",
        0,
        a.draw_weapon,
        a.weapon_trail,
        a.ai_threat,
        # 60-75: скрипт, VFX
        a.script,
        int(a.script_flag_1),
        int(a.script_flag_2),
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        # Пропускаем хэши $BC1BA37F-$4BD16DFE (столбцы 64-75: 12 нулей)
        0,
        0,
        0,
        0,
        # 76-85: эффекты
        *effects,
        # 86-95: пассивки
        *passives,
        # 96-107: float'ы
        *floats,
        # 108-110: int'ы
        *ints,
        # 111-115: звук и призыв
        a.sound_bank,
        "",
        a.sound_event,
        "",
        0,
    ]
