"""Прямой бинарный парсер таблиц BioWare GFF V4.0 G2DA V0.2 (.gda) в pandas.DataFrame."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any

import pandas as pd

# Словарь всех известных имён колонок Dragon Age II для восстановления по CRC32 (UTF-16LE lower)
_KNOWN_GDA_COLUMN_NAMES: tuple[str, ...] = (
    "ID",
    "Label",
    "string_name",
    "string_description",
    "icon",
    "prereq_investment",
    "prereq_level",
    "upgrade_1",
    "upgrade_2",
    "upgrade_3",
    "upgrade_4",
    "flags",
    "SHAPE",
    "type_category",
    "type_use",
    "Cost",
    "cooldown",
    "cooldown_group",
    "target_type",
    "target_auto",
    "target_range",
    "projectile",
    "projectile_secondary",
    "aoe_primary",
    "aoe_secondary",
    "Animation",
    "animation_base",
    "animation_override",
    "draw_weapon",
    "weapon_trail",
    "ai_threat",
    "Script",
    *(f"effect_{i}" for i in range(1, 11)),
    *(f"passive_{i}" for i in range(1, 13)),
    *(f"float_{i}" for i in range(1, 13)),
    *(f"int_{i}" for i in range(1, 5)),
    "property",
    "modifier",
    "prerequisite",
    "root",
    "isspec",
    "Stat",
    "NameStrId",
    "BaseValue",
    "MinValue",
    "MaxValue",
    "Visible",
    "SortOrder",
    "Category",
    "SubCategory",
    "Default",
    "Value",
    "Name",
    "Description",
    "Comment",
    "Type",
    "Subtype",
    "ItemType",
    "Material",
    "Slot",
    "Tier",
    "Level",
    "Armor",
    "Damage",
    "Speed",
    "Range",
    "CritChance",
    "CritDamage",
    "Spellpower",
    "Attack",
    "Defense",
    "Health",
    "Mana",
    "Stamina",
    # itm_base.gda / item_materials.gda / item_properties.gda
    "DefaultIcon",
    "EquippableSlots",
    "istwohanded",
    "powerscale",
    "costmodifier",
    "Group",
    "TINTFILE",
    "guicolor",
    "Type",
    "effect",
    "Int0",
    "Int1",
    "Float0",
    "Float1",
    "ScalingVector",
    "BaseCost",
    "BaseDuration",
    "IsNegative",
    "ProcChance",
    "propertyflags",
)


def _da2_col_crc32(name: str) -> int:
    """Вычисляет BioWare CRC32 хэш имени колонки G2DA (UTF-16LE в нижнем регистре)."""
    return zlib.crc32(name.lower().encode("utf-16-le")) & 0xFFFFFFFF


_HASH_TO_COL_NAME: dict[int, str] = {
    _da2_col_crc32(col_name): col_name for col_name in _KNOWN_GDA_COLUMN_NAMES
}


def read_gda_to_dataframe(path: Path) -> pd.DataFrame:
    """Читает бинарный .gda (GFF V4.0 G2DA V0.2) напрямую в DataFrame."""
    raw = path.read_bytes()
    if len(raw) < 28 or raw[:4] != b"GFF " or raw[12:16] != b"G2DA":
        raise ValueError(f"Файл {path.name} не является корректным GFF V4.0 G2DA")

    struct_count, data_offset = struct.unpack_from("<II", raw, 20)
    if struct_count < 3 or data_offset >= len(raw):
        return pd.DataFrame()

    # Читаем описания структур (каждая 16 байт, начиная со смещения 28)
    structs: list[tuple[bytes, int, int, int]] = []
    for s_idx in range(struct_count):
        fourcc, f_count, f_offset, s_size = struct.unpack_from("<4sIII", raw, 28 + s_idx * 16)
        structs.append((fourcc, f_count, f_offset, s_size))

    # Смещения списков колонок (10002) и строк (10003) в корневой структуре gtop
    col_list_rel, row_list_rel = struct.unpack_from("<II", raw, data_offset)
    if col_list_rel == 0xFFFFFFFF or data_offset + col_list_rel + 4 > len(raw):
        return pd.DataFrame()

    col_count = struct.unpack_from("<I", raw, data_offset + col_list_rel)[0]
    colm_size = structs[1][3] if len(structs) > 1 else 8

    # Проверяем, есть ли в структуре colm поле 10000 (явное имя колонки ECString)
    colm_f_count, colm_f_offset = structs[1][1], structs[1][2]
    has_explicit_name = False
    hash_field_off = 0
    type_field_off = 4
    for f_i in range(colm_f_count):
        f_label, _f_type, f_off = struct.unpack_from("<III", raw, colm_f_offset + f_i * 12)
        if f_label == 10000:
            has_explicit_name = True
        elif f_label == 10001:
            hash_field_off = f_off
        elif f_label == 10999:
            type_field_off = f_off

    def _read_ecstring(rel_addr: int) -> str:
        if rel_addr == 0xFFFFFFFF or rel_addr == 0:
            return ""
        abs_pos = data_offset + rel_addr
        if abs_pos + 4 > len(raw):
            return ""
        char_len = struct.unpack_from("<I", raw, abs_pos)[0]
        if char_len == 0 or abs_pos + 4 + char_len * 2 > len(raw):
            return ""
        text_bytes = raw[abs_pos + 4 : abs_pos + 4 + char_len * 2]
        return text_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")

    columns: list[tuple[str, int, int]] = []  # (col_name, col_type, row_field_offset)
    rows_f_count, rows_f_offset = structs[2][1], structs[2][2]
    row_offsets_by_label: dict[int, int] = {}
    for f_i in range(rows_f_count):
        f_label, _f_type, f_off = struct.unpack_from("<III", raw, rows_f_offset + f_i * 12)
        row_offsets_by_label[f_label] = f_off

    col_cursor = data_offset + col_list_rel + 4
    for c_idx in range(col_count):
        c_pos = col_cursor + c_idx * colm_size
        col_hash = struct.unpack_from("<I", raw, c_pos + hash_field_off)[0]
        col_type = struct.unpack_from("<B", raw, c_pos + type_field_off)[0]

        col_name = ""
        if has_explicit_name:
            name_addr = struct.unpack_from("<I", raw, c_pos)[0]
            col_name = _read_ecstring(name_addr)
        if not col_name:
            col_name = _HASH_TO_COL_NAME.get(col_hash, f"${col_hash:08X}")

        f_off = row_offsets_by_label.get(10005 + c_idx, c_idx * 4)
        columns.append((col_name, col_type, f_off))

    if row_list_rel == 0xFFFFFFFF or data_offset + row_list_rel + 4 > len(raw):
        return pd.DataFrame(columns=[c[0] for c in columns])

    row_count = struct.unpack_from("<I", raw, data_offset + row_list_rel)[0]
    row_struct_size = structs[2][3] if len(structs) > 2 else col_count * 4
    row_cursor = data_offset + row_list_rel + 4

    records: list[dict[str, Any]] = []
    for r_idx in range(row_count):
        r_pos = row_cursor + r_idx * row_struct_size
        if r_pos + row_struct_size > len(raw):
            break
        row_dict: dict[str, Any] = {}
        for col_name, col_type, f_off in columns:
            cell_pos = r_pos + f_off
            if col_type in (0, 4):  # string / resource (ECString)
                str_rel = struct.unpack_from("<I", raw, cell_pos)[0]
                row_dict[col_name] = _read_ecstring(str_rel)
            elif col_type == 2:  # float
                row_dict[col_name] = struct.unpack_from("<f", raw, cell_pos)[0]
            elif col_type == 3:  # bool (uint8)
                row_dict[col_name] = int(struct.unpack_from("<B", raw, cell_pos)[0])
            else:  # int32
                row_dict[col_name] = int(struct.unpack_from("<i", raw, cell_pos)[0])
        records.append(row_dict)

    return pd.DataFrame(records)
