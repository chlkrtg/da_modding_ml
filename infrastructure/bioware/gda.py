"""Бинарный ридер и генератор таблиц BioWare GFF V4.0 G2DA V0.2 (.gda) + парсеры таблиц DA2."""

from __future__ import annotations

import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

from domain.ability import Ability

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
    "namestrref",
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
    "DefaultIcon",
    "EquippableSlots",
    "istwohanded",
    "powerscale",
    "costmodifier",
    "Group",
    "TINTFILE",
    "guicolor",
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
    return zlib.crc32(name.lower().encode("utf-16-le")) & 0xFFFFFFFF


_HASH_TO_COL_NAME: dict[int, str] = {
    _da2_col_crc32(col_name): col_name for col_name in _KNOWN_GDA_COLUMN_NAMES
}

ABI_BASE_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),
    (3030163814, 0),
    (1463973815, 1),
    (3154183300, 1),
    (448620133, 1),
    (3168647281, 0),
    (3193852695, 1),
    (889059708, 1),
    (3813617881, 1),
    (678550007, 0),
    (3000920939, 1),
    (2582853800, 1),
    (2162690537, 1),
    (212098845, 1),
    (957029952, 1),
    (946347110, 1),
    (1398036717, 1),
    (558900090, 1),
    (2021198638, 1),
    (175993017, 1),
    (2950759586, 1),
    (3069851107, 1),
    (3540055257, 1),
    (4163741466, 1),
    (3778451035, 1),
    (2927034524, 1),
    (2142285471, 1),
    (1419640156, 1),
    (3648819397, 1),
    (269175082, 1),
    (3226238371, 1),
    (542698763, 1),
    (112745350, 1),
    (4030559806, 2),
    (401839034, 2),
    (2415796435, 1),
    (2445837073, 3),
    (1298588368, 1),
    (2071093817, 3),
    (2818209673, 1),
    (1695438083, 1),
    (22033083, 1),
    (4200054996, 1),
    (1403560536, 1),
    (301958994, 1),
    (897077506, 1),
    (2227427034, 1),
    (1137236117, 1),
    (3494953481, 1),
    (3077785578, 1),
    (1108077533, 1),
    (624507011, 1),
    (3473853936, 0),
    (669915811, 0),
    (4208995734, 0),
    (2253622000, 3),
    (8937265, 1),
    (1559271881, 1),
    (1641977681, 2),
    (4080270857, 0),
    (3401985754, 3),
    (2140056830, 3),
    (3908029952, 1),
    (3155927935, 1),
    (2536960188, 1),
    (2385363453, 1),
    (3245102906, 1),
    (3631703675, 1),
    (4082775480, 1),
    (3930129657, 1),
    (1842944054, 1),
    (1958881655, 1),
    (2045185916, 1),
    (1627143741, 1),
    (1272016382, 1),
    (2969119054, 1),
    (2614393485, 1),
    (2194623436, 1),
    (3448691979, 1),
    (3566595146, 1),
    (4290297737, 1),
    (3869478600, 1),
    (1631293959, 1),
    (2015404870, 1),
    (3000462866, 1),
    (3058152331, 1),
    (2641027144, 1),
    (2222051593, 1),
    (3408938958, 1),
    (3526063759, 1),
    (4177929548, 1),
    (3760002061, 1),
    (1736771778, 1),
    (2124298627, 1),
    (343945725, 1),
    (1909535896, 2),
    (1526490971, 2),
    (1139234330, 2),
    (212254941, 2),
    (364769692, 2),
    (1049666143, 2),
    (663458590, 2),
    (2685636561, 2),
    (3104358032, 2),
    (112435578, 2),
    (531140667, 2),
    (881181688, 2),
    (3466175188, 1),
    (3853840663, 1),
    (4239376470, 1),
    (2736954994, 0),
    (1578992756, 0),
    (1202629409, 0),
    (696098097, 0),
    (135074868, 1),
]

PASSIVE_ABILITIES_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),
    (1343360548, 1),
    (684797042, 2),
    (3395271657, 1),
]

GUITYPES_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),
    (1463973815, 1),
    (1567942634, 1),
    (1524871084, 1),
    (305348204, 3),
    (3095726730, 3),
]

PERSISTENT_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),
    (1306988130, 1),
    (2908731896, 2),
    (2255678011, 2),
]

_G2DA_COLUMN_HASH = 10001
_G2DA_COLUMN_LIST = 10002
_G2DA_ROW_LIST = 10003
_G2DA_COLUMN_TYPE = 10999
_G2DA_COLUMN_1_LABEL = 10005

_G2DA_TO_GFF4_TYPE = {0: 14, 1: 5, 2: 8, 3: 0}


def read_gda_to_dataframe(path: Path) -> pd.DataFrame:
    """Читает бинарный .gda (GFF V4.0 G2DA V0.2) напрямую в DataFrame."""
    raw = path.read_bytes()
    if len(raw) < 28 or raw[:4] != b"GFF " or raw[12:16] != b"G2DA":
        raise ValueError(f"Файл {path.name} не является корректным GFF V4.0 G2DA")

    struct_count, data_offset = struct.unpack_from("<II", raw, 20)
    if struct_count < 3 or data_offset >= len(raw):
        return pd.DataFrame()

    structs: list[tuple[bytes, int, int, int]] = []
    for s_idx in range(struct_count):
        fourcc, f_count, f_offset, s_size = struct.unpack_from("<4sIII", raw, 28 + s_idx * 16)
        structs.append((fourcc, f_count, f_offset, s_size))

    col_list_rel, row_list_rel = struct.unpack_from("<II", raw, data_offset)
    if col_list_rel == 0xFFFFFFFF or data_offset + col_list_rel + 4 > len(raw):
        return pd.DataFrame()

    col_count = struct.unpack_from("<I", raw, data_offset + col_list_rel)[0]
    colm_size = structs[1][3] if len(structs) > 1 else 8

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

    columns: list[tuple[str, int, int]] = []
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
            if col_type in (0, 4):
                str_rel = struct.unpack_from("<I", raw, cell_pos)[0]
                row_dict[col_name] = _read_ecstring(str_rel)
            elif col_type == 2:
                row_dict[col_name] = struct.unpack_from("<f", raw, cell_pos)[0]
            elif col_type == 3:
                row_dict[col_name] = int(struct.unpack_from("<B", raw, cell_pos)[0])
            else:
                row_dict[col_name] = int(struct.unpack_from("<i", raw, cell_pos)[0])
        records.append(row_dict)

    return pd.DataFrame(records)


def build_g2da_bytes(
    columns_spec: list[tuple[int, int]],
    rows_values: list[list[Any]],
) -> bytes:
    """Компилирует таблицу в бинарный формат BioWare GFF V4.0 G2DA V0.2 PC (.gda)."""
    data_section = bytearray()

    def _align_end(align: int = 4) -> int:
        offset = len(data_section)
        rem = offset % align
        if rem:
            pad = align - rem
            data_section.extend(b"\xff" * pad)
            offset += pad
        return offset

    def _allocate(size: int, align: int = 4) -> int:
        offset = _align_end(align)
        data_section.extend(b"\xff" * size)
        return offset

    def _write_ecstring(text: str) -> int:
        if not text:
            return 0xFFFFFFFF
        clean_text = text.rstrip("\x00")
        if not clean_text:
            return 0xFFFFFFFF
        offset = _align_end(4)
        encoded = (clean_text + "\x00").encode("utf-16-le")
        data_section.extend(struct.pack("<I", len(clean_text) + 1))
        data_section.extend(encoded)
        return offset

    _allocate(8, 4)

    col_count = len(columns_spec)
    col_list_addr = _align_end(4)
    struct.pack_into("<I", data_section, 0, col_list_addr)
    data_section.extend(struct.pack("<I", col_count))
    col_elem_offset = _allocate(col_count * 8, 1)
    for col_hash, col_type in columns_spec:
        struct.pack_into(
            "<IB", data_section, col_elem_offset, col_hash & 0xFFFFFFFF, col_type & 0xFF
        )
        col_elem_offset += 8

    row_count = len(rows_values)
    row_struct_size = col_count * 4
    if row_count == 0:
        struct.pack_into("<I", data_section, 4, 0xFFFFFFFF)
    else:
        row_list_addr = _align_end(4)
        struct.pack_into("<I", data_section, 4, row_list_addr)
        data_section.extend(struct.pack("<I", row_count))
        row_elem_offset = _allocate(row_count * row_struct_size, 1)

        for row in rows_values:
            for c_idx, (_col_hash, col_type) in enumerate(columns_spec):
                cell_offset = row_elem_offset + c_idx * 4
                val = row[c_idx] if c_idx < len(row) else 0
                if col_type == 0:
                    str_addr = _write_ecstring("" if val is None else str(val))
                    struct.pack_into("<I", data_section, cell_offset, str_addr)
                elif col_type == 2:
                    try:
                        fval = float(val) if val not in (None, "") else 0.0
                    except (TypeError, ValueError):
                        fval = 0.0
                    struct.pack_into("<f", data_section, cell_offset, fval)
                elif col_type == 3:
                    try:
                        bval = 1 if float(val) != 0 else 0
                    except (TypeError, ValueError):
                        bval = 0
                    struct.pack_into("<B", data_section, cell_offset, bval)
                else:
                    try:
                        ival = int(float(val)) if val not in (None, "") else 0
                    except (TypeError, ValueError):
                        ival = 0
                    struct.pack_into("<i", data_section, cell_offset, ival)
            row_elem_offset += row_struct_size

    fields_gtop = [
        struct.pack("<III", _G2DA_COLUMN_LIST, (0xC000 << 16) | 1, 0),
        struct.pack("<III", _G2DA_ROW_LIST, (0xC000 << 16) | 2, 4),
    ]
    fields_colm = [
        struct.pack("<III", _G2DA_COLUMN_HASH, 4, 0),
        struct.pack("<III", _G2DA_COLUMN_TYPE, 0, 4),
    ]
    fields_rows = []
    for c_idx, (_col_hash, col_type) in enumerate(columns_spec):
        gff_type_id = _G2DA_TO_GFF4_TYPE.get(col_type, 5)
        fields_rows.append(
            struct.pack("<III", _G2DA_COLUMN_1_LABEL + c_idx, gff_type_id, c_idx * 4)
        )

    all_fields_bytes = b"".join(fields_gtop + fields_colm + fields_rows)

    struct_offset = 28
    field_offset = struct_offset + 3 * 16
    data_offset = field_offset + len(all_fields_bytes)
    pad_to_16 = (16 - (data_offset % 16)) % 16
    data_offset += pad_to_16

    structs_bytes = (
        struct.pack("<4sIII", b"gtop", 2, field_offset, 8)
        + struct.pack("<4sIII", b"colm", 2, field_offset + 2 * 12, 8)
        + struct.pack("<4sIII", b"rows", col_count, field_offset + 4 * 12, row_struct_size)
    )

    header_bytes = struct.pack(
        "<4s4s4s4s4sII",
        b"GFF ",
        b"V4.0",
        b"PC  ",
        b"G2DA",
        b"V0.2",
        3,
        data_offset,
    )

    return (
        header_bytes
        + structs_bytes
        + all_fields_bytes
        + (b"\xff" * pad_to_16)
        + bytes(data_section)
    )


_FIELD_MAP: dict[str, str] = {
    "ID": "id",
    "Label": "label",
    "string_name": "name_strref",
    "string_description": "desc_strref",
    "icon": "icon",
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
    "flags": "flags",
    "type_category": "type_category",
    "$C04C7DA3": "type_cost",
    "type_use": "type_use",
    "Cost": "cost",
    "cooldown": "cooldown",
    "cooldown_group": "cooldown_group",
    "target_type": "target_type",
    "target_auto": "target_auto",
    "target_range": "target_range",
    "projectile": "projectile",
    "projectile_secondary": "projectile_secondary",
    "aoe_primary": "aoe_primary",
    "aoe_secondary": "aoe_secondary",
    "Animation": "animation",
    "animation_base": "animation_base",
    "animation_override": "animation_override",
    "draw_weapon": "draw_weapon",
    "weapon_trail": "weapon_trail",
    "ai_threat": "ai_threat",
    "Script": "script",
    "$CAC62EDA": "script_flag_1",
    "$7F8EACFE": "script_flag_2",
    **{f"effect_{i}": f"effect_{i}" for i in range(1, 11)},
    **{f"passive_{i}": f"passive_{i}" for i in range(1, 11)},
    "float_1": "damage_mult",
    "float_2": "hit_count",
    "float_3": "duration",
    "float_4": "float_4",
    "float_5": "modifier_pct",
    **{f"float_{i}": f"float_{i}" for i in range(6, 13)},
    "int_1": "element_type",
    "int_2": "combo_strike",
    "int_3": "max_targets",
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


def _default_for(field: str) -> Any:
    if field in _STRING_FIELDS:
        return ""
    if field in _BOOL_FIELDS:
        return False
    if field in _FLOAT_FIELDS:
        return 0.0
    return 0


def parse_xls(filepath: str | Path) -> list[Ability]:
    """Читает .xls или .xlsx (115 столбцов) в список Ability."""
    path = Path(filepath)
    if path.suffix.lower() == ".xls":
        import xlrd

        wb = xlrd.open_workbook(str(path))
        sheet = wb.sheet_by_index(0)
        headers = {
            str(sheet.cell_value(0, c)).strip(): c
            for c in range(sheet.ncols)
            if str(sheet.cell_value(0, c)).strip()
        }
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
                if not raw or raw in ("0.0", "0"):
                    values[field] = _default_for(field)
                elif field in _STRING_FIELDS:
                    values[field] = raw
                elif field in _BOOL_FIELDS:
                    values[field] = raw in ("1", "1.0")
                elif field in _FLOAT_FIELDS:
                    values[field] = float(raw.replace(",", "."))
                else:
                    values[field] = int(float(raw.replace(",", ".")))
            abilities.append(Ability(**values))
        return abilities

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if header_row is None:
        wb.close()
        raise ValueError("Файл пустой")
    col_index = {str(v or "").strip(): i for i, v in enumerate(header_row) if str(v or "").strip()}
    if "ID" not in col_index:
        wb.close()
        raise ValueError("Колонка 'ID' не найдена")
    next(rows_iter, None)
    abilities = []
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
        values = {}
        for excel_col, field in _FIELD_MAP.items():
            col = col_index.get(excel_col)
            if col is None or col >= len(row_vals):
                continue
            raw = str(row_vals[col] if row_vals[col] is not None else "").strip()
            if not raw:
                values[field] = _default_for(field)
            elif field in _STRING_FIELDS:
                values[field] = raw
            elif field in _BOOL_FIELDS:
                values[field] = raw == "1"
            elif field in _FLOAT_FIELDS:
                values[field] = float(raw.replace(",", "."))
            else:
                values[field] = int(float(raw.replace(",", ".")))
        abilities.append(Ability(**values))
    wb.close()
    return abilities


def find_abi_table() -> Path | None:
    """Ищет таблицу abi_base в корне проекта и в папке data/."""
    base_dir = Path(__file__).resolve().parents[2]
    candidates = [
        base_dir / "data" / "abi_base.csv",
        base_dir / "data" / "abi_base.xlsx",
        base_dir / "data" / "abi_base.xls",
        base_dir / "abi_base.csv",
        base_dir / "abi_base.xlsx",
        base_dir / "data" / "raw" / "abi_base.csv",
        base_dir / "data" / "raw" / "abi_base.xlsx",
    ]
    for p in candidates:
        if p.exists():
            return p
    for p in base_dir.rglob("abi_base.*"):
        if p.suffix.lower() in {".csv", ".xlsx", ".xls"}:
            return p
    return None


def _read_gda_table(path: Path) -> pd.DataFrame:
    """Читает бинарный .gda напрямую или таблицу .xlsx (убирая строку типов BioWare)."""
    if path.suffix.lower() == ".gda":
        return read_gda_to_dataframe(path)

    df = pd.read_excel(path, engine="openpyxl")
    if len(df) > 0 and str(df.iloc[0].get("ID", "")).strip().lower() == "int":
        df = df.iloc[1:].reset_index(drop=True)
    return df


def _find_all_gda_tables(prefix_or_keyword: str, sub_folder: str | None = None) -> list[Path]:
    """Ищет все .gda и .xlsx файлы по подпапке или ключевому слову в data/gda/."""
    base_dir = Path(__file__).resolve().parents[2]
    gda_dir = base_dir / "data" / "gda"
    if not gda_dir.exists():
        return []

    found: list[Path] = []
    exts = (".gda", ".xlsx")

    if sub_folder and (gda_dir / sub_folder).exists():
        for ext in exts:
            for p in sorted((gda_dir / sub_folder).rglob(f"*{ext}")):
                if p.is_file() and not p.name.startswith("~$") and p not in found:
                    found.append(p)

    for ext in exts:
        for p in sorted(gda_dir.rglob(f"*{prefix_or_keyword}*{ext}")):
            if p.is_file() and not p.name.startswith("~$") and p not in found:
                found.append(p)

    found.sort(
        key=lambda p: (
            0 if "base" in p.stem.lower() else 1,
            p.stem.lower(),
            0 if p.suffix.lower() == ".gda" else 1,
        )
    )
    return found


def load_abi_base_df() -> pd.DataFrame:
    """Загружает и объединяет все таблицы способностей из data/gda/."""
    files = _find_all_gda_tables("abi_", sub_folder="abilities")
    if not files:
        return pd.DataFrame()

    frames: list[pd.DataFrame] = []
    for path in files:
        try:
            df = _read_gda_table(path)
            if not df.empty and "ID" in df.columns:
                frames.append(df)
        except Exception:
            continue

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    combined["_num_id"] = pd.to_numeric(combined["ID"], errors="coerce")
    combined = combined.dropna(subset=["_num_id"]).drop_duplicates(subset=["_num_id"], keep="last")
    return combined.drop(columns=["_num_id"]).reset_index(drop=True)


@lru_cache(maxsize=1)
def load_passive_abilities_map() -> dict[int, dict[str, Any]]:
    """Объединяет {passive_id: {'property': int, 'modifier': float}} из всех passive_abilities.*."""
    files = _find_all_gda_tables("passive", sub_folder="passives")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns or "property" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        df["property"] = pd.to_numeric(df["property"], errors="coerce").fillna(0).astype(int)
        df["modifier"] = (
            pd.to_numeric(df["modifier"], errors="coerce").fillna(0.0).astype(float)
            if "modifier" in df.columns
            else 0.0
        )

        for _, r in df.iterrows():
            pid = int(r["ID"])
            if pid > 0:
                result[pid] = {
                    "property": int(r["property"]),
                    "modifier": float(r["modifier"]),
                }
    return result


@lru_cache(maxsize=1)
def load_effects_map() -> dict[int, dict[str, Any]]:
    """Объединяет {effect_id: {'label': str, 'name_strref': int, 'desc_strref': int}}
    из effects_*."""
    files = _find_all_gda_tables("effect", sub_folder="effects")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        df["string_name"] = (
            pd.to_numeric(df["string_name"], errors="coerce").fillna(0).astype(int)
            if "string_name" in df.columns
            else 0
        )
        df["$1ABD6665"] = (
            pd.to_numeric(df["$1ABD6665"], errors="coerce").fillna(0).astype(int)
            if "$1ABD6665" in df.columns
            else 0
        )

        for _, r in df.iterrows():
            eid = int(r["ID"])
            if eid > 0:
                result[eid] = {
                    "label": str(r["Label"]).strip() if "Label" in df.columns else "",
                    "name_strref": int(r["string_name"]),
                    "desc_strref": int(r["$1ABD6665"]),
                }
    return result


@lru_cache(maxsize=1)
def load_properties_map() -> dict[int, dict[str, Any]]:
    """Объединяет {property_id: {'stat': str, 'name_strref': int}} из всех properties.*."""
    files = _find_all_gda_tables("propert", sub_folder="properties")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        str_col = "string_name" if "string_name" in df.columns else "NameStrId"
        label_col = "Label" if "Label" in df.columns else "Stat"
        df[str_col] = (
            pd.to_numeric(df[str_col], errors="coerce").fillna(0).astype(int)
            if str_col in df.columns
            else 0
        )

        for _, r in df.iterrows():
            pid = int(r["ID"])
            if pid > 0:
                result[pid] = {
                    "stat": str(r.get(label_col, "")).strip(),
                    "name_strref": int(r[str_col]),
                }
    return result


@lru_cache(maxsize=1)
def load_guitypes_list() -> list[dict[str, int]]:
    """Загружает список веток и специализаций из data/gda/guitypes/guitypes*."""
    files = _find_all_gda_tables("guitypes", sub_folder="guitypes")
    if not files:
        return []

    def _as_int(val: Any, default: int = 0) -> int:
        try:
            if val is None or (isinstance(val, float) and val != val):
                return default
            s = str(val).strip()
            return int(float(s)) if s else default
        except (TypeError, ValueError):
            return default

    rows_out: list[dict[str, int]] = []
    for fpath in files:
        df = _read_gda_table(fpath)
        if df.empty or "ID" not in df.columns:
            continue
        for _, r in df.iterrows():
            gid = _as_int(r.get("ID"), 0)
            if gid <= 0:
                continue
            rows_out.append(
                {
                    "id": gid,
                    "string_name": _as_int(r.get("string_name"), 0),
                    "prerequisite": _as_int(r.get("prerequisite"), 0),
                    "root": _as_int(r.get("root"), 0),
                    "visible": _as_int(r.get("$12333E6C"), 1),
                    "isspec": _as_int(r.get("isspec"), 0),
                }
            )
    rows_out.sort(key=lambda x: x["id"])
    return rows_out


@lru_cache(maxsize=1)
def load_persistent_map() -> dict[int, dict[str, Any]]:
    """Загружает справочник областей действия {id: {'shape_type', 'radius', 'param_2'}}."""
    files = _find_all_gda_tables("persistent", sub_folder="persistent")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or len(df.columns) < 3:
            continue

        cols = list(df.columns)
        id_col = "ID" if "ID" in df.columns else cols[0]
        type_col = "SHAPE" if "SHAPE" in df.columns else cols[1]
        rad_col = "$AD5FB9F8" if "$AD5FB9F8" in df.columns else cols[2]
        p2_col = "$8672EA3B" if "$8672EA3B" in df.columns else (cols[3] if len(cols) > 3 else None)

        df[id_col] = pd.to_numeric(df[id_col], errors="coerce").fillna(-1).astype(int)
        df[type_col] = pd.to_numeric(df[type_col], errors="coerce").fillna(1).astype(int)
        df[rad_col] = pd.to_numeric(df[rad_col], errors="coerce").fillna(0.0).astype(float)
        if p2_col:
            df[p2_col] = pd.to_numeric(df[p2_col], errors="coerce").fillna(0.0).astype(float)

        for _, r in df.iterrows():
            aid = int(r[id_col])
            if aid > 0:
                result[aid] = {
                    "id": aid,
                    "shape_type": int(r[type_col]),
                    "radius": round(float(r[rad_col]), 2),
                    "param_2": round(float(r[p2_col]), 2) if p2_col else 0.0,
                }
    return result
