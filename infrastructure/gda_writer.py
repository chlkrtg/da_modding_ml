"""Бинарный генератор файлов BioWare GFF V4.0 G2DA V0.2 PC (.gda) для Dragon Age II."""

from __future__ import annotations

import struct
from typing import Any

# Точный список 115 колонок (hash_uint32, type_id) оригинального abi_base.gda из Dragon Age II
# type_id: 0 = string, 1 = int, 2 = float, 3 = bool
ABI_BASE_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),  # 0: ID
    (3030163814, 0),  # 1: Label
    (1463973815, 1),  # 2: string_name
    (3154183300, 1),  # 3: string_description
    (448620133, 1),  # 4: $1ABD6665
    (3168647281, 0),  # 5: icon
    (3193852695, 1),  # 6: $BE5E5317
    (889059708, 1),  # 7: $34FDF97C
    (3813617881, 1),  # 8: $E34F30D9
    (678550007, 0),  # 9: $2871D9F7
    (3000920939, 1),  # 10: $B2DE6B6B (req_1)
    (2582853800, 1),  # 11: $99F338A8 (req_2)
    (2162690537, 1),  # 12: prereq_investment
    (212098845, 1),  # 13: prereq_level
    (957029952, 1),  # 14
    (946347110, 1),  # 15
    (1398036717, 1),  # 16
    (558900090, 1),  # 17
    (2021198638, 1),  # 18
    (175993017, 1),  # 19
    (2950759586, 1),  # 20
    (3069851107, 1),  # 21
    (3540055257, 1),  # 22
    (4163741466, 1),  # 23
    (3778451035, 1),  # 24
    (2927034524, 1),  # 25
    (2142285471, 1),  # 26
    (1419640156, 1),  # 27
    (3648819397, 1),  # 28
    (269175082, 1),  # 29
    (3226238371, 1),  # 30
    (542698763, 1),  # 31
    (112745350, 1),  # 32
    (4030559806, 2),  # 33: Cost
    (401839034, 2),  # 34: cooldown
    (2415796435, 1),  # 35
    (2445837073, 3),  # 36
    (1298588368, 1),  # 37
    (2071093817, 3),  # 38
    (2818209673, 1),  # 39
    (1695438083, 1),  # 40
    (22033083, 1),  # 41
    (4200054996, 1),  # 42
    (1403560536, 1),  # 43
    (301958994, 1),  # 44
    (897077506, 1),  # 45
    (2227427034, 1),  # 46
    (1137236117, 1),  # 47
    (3494953481, 1),  # 48
    (3077785578, 1),  # 49
    (1108077533, 1),  # 50
    (624507011, 1),  # 51
    (3473853936, 0),  # 52
    (669915811, 0),  # 53
    (4208995734, 0),  # 54
    (2253622000, 3),  # 55
    (8937265, 1),  # 56
    (1559271881, 1),  # 57
    (1641977681, 2),  # 58
    (4080270857, 0),  # 59
    (3401985754, 3),  # 60
    (2140056830, 3),  # 61
    (3908029952, 1),  # 62
    (3155927935, 1),  # 63
    (2536960188, 1),  # 64
    (2385363453, 1),  # 65
    (3245102906, 1),  # 66
    (3631703675, 1),  # 67
    (4082775480, 1),  # 68
    (3930129657, 1),  # 69
    (1842944054, 1),  # 70
    (1958881655, 1),  # 71
    (2045185916, 1),  # 72
    (1627143741, 1),  # 73
    (1272016382, 1),  # 74
    (2969119054, 1),  # 75
    (2614393485, 1),  # 76
    (2194623436, 1),  # 77
    (3448691979, 1),  # 78
    (3566595146, 1),  # 79
    (4290297737, 1),  # 80
    (3869478600, 1),  # 81
    (1631293959, 1),  # 82
    (2015404870, 1),  # 83
    (3000462866, 1),  # 84
    (3058152331, 1),  # 85
    (2641027144, 1),  # 86
    (2222051593, 1),  # 87
    (3408938958, 1),  # 88
    (3526063759, 1),  # 89
    (4177929548, 1),  # 90
    (3760002061, 1),  # 91
    (1736771778, 1),  # 92
    (2124298627, 1),  # 93
    (343945725, 1),  # 94
    (1909535896, 2),  # 95: float_1
    (1526490971, 2),  # 96: float_2
    (1139234330, 2),  # 97: float_3
    (212254941, 2),  # 98: float_4
    (364769692, 2),  # 99: float_5
    (1049666143, 2),  # 100: float_6
    (663458590, 2),  # 101: float_7
    (2685636561, 2),  # 102: float_8
    (3104358032, 2),  # 103: float_9
    (112435578, 2),  # 104: float_10
    (531140667, 2),  # 105: float_11
    (881181688, 2),  # 106: float_12
    (3466175188, 1),  # 107: int_1
    (3853840663, 1),  # 108: int_2
    (4239376470, 1),  # 109: int_3
    (2736954994, 0),  # 110
    (1578992756, 0),  # 111
    (1202629409, 0),  # 112
    (696098097, 0),  # 113
    (135074868, 1),  # 114
]

# Точные колонки passive_abilities.gda из оригинального Dragon Age II (4 колонки, без Label)
PASSIVE_ABILITIES_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),  # 0: ID (int)
    (1343360548, 1),  # 1: property (int)
    (684797042, 2),  # 2: modifier (float)
    (3395271657, 1),  # 3: string_id / extra (int)
]

# Точные колонки guitypes_*.gda из оригинального Dragon Age II (6 колонок)
GUITYPES_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),  # 0: ID (int)
    (1463973815, 1),  # 1: string_name (int)
    (1567942634, 1),  # 2: prerequisite (int)
    (1524871084, 1),  # 3: root (int)
    (305348204, 3),  # 4: $12333E6C (bool)
    (3095726730, 3),  # 5: isspec (bool)
]

# Точные колонки persistent.gda из оригинального Dragon Age II (4 колонки)
PERSISTENT_GDA_COLUMNS: list[tuple[int, int]] = [
    (1727777078, 1),  # ID (int)
    (1306988130, 1),  # Shape/Type (int)
    (2908731896, 2),  # Radius (float)
    (2255678011, 2),  # Param2 / Angle / Duration (float)
]

# Константы формата BioWare GFF V4.0 G2DA V0.2 (по спецификации g2da.py)
_G2DA_COLUMN_HASH = 10001
_G2DA_COLUMN_LIST = 10002
_G2DA_ROW_LIST = 10003
_G2DA_COLUMN_TYPE = 10999
_G2DA_COLUMN_1_LABEL = 10005

# Соответствие типов G2DA (0=string, 1=int, 2=float, 3=bool)
# типам GFF4 (14=ECString, 5=INT32, 8=FLOAT32, 0=UINT8)
_G2DA_TO_GFF4_TYPE = {
    0: 14,  # ECString
    1: 5,  # INT32
    2: 8,  # FLOAT32
    3: 0,  # UINT8 (bool)
}


def build_g2da_bytes(
    columns_spec: list[tuple[int, int]],
    rows_values: list[list[Any]],
) -> bytes:
    """Компилирует таблицу в точный бинарный формат BioWare GFF V4.0 G2DA V0.2 PC (.gda)."""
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

    # 1. Выделяем место под корневую структуру gtop
    # (8 байт: [10002: ListStructcolm, 10003: ListStructrows])
    _allocate(8, 4)

    # 2. Записываем список колонок (10002 -> ListStructcolm, размер элемента = 8 байт)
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

    # 3. Записываем список строк (10003 -> ListStructrows, размер элемента = col_count * 4 байт)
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
                if col_type == 0:  # ECString
                    str_addr = _write_ecstring("" if val is None else str(val))
                    struct.pack_into("<I", data_section, cell_offset, str_addr)
                elif col_type == 2:  # FLOAT32
                    try:
                        fval = float(val) if val not in (None, "") else 0.0
                    except (TypeError, ValueError):
                        fval = 0.0
                    struct.pack_into("<f", data_section, cell_offset, fval)
                elif col_type == 3:  # UINT8 (bool)
                    try:
                        bval = 1 if float(val) != 0 else 0
                    except (TypeError, ValueError):
                        bval = 0
                    struct.pack_into("<B", data_section, cell_offset, bval)
                else:  # INT32
                    try:
                        ival = int(float(val)) if val not in (None, "") else 0
                    except (TypeError, ValueError):
                        ival = 0
                    struct.pack_into("<i", data_section, cell_offset, ival)
            row_elem_offset += row_struct_size

    # 4. Собираем описания полей для 3 структур (gtop, colm, rows)
    # List flag = 0x8000 (в 32-битном поле flags << 16 | type_id -> 0x80000000 | struct_idx)
    fields_gtop = [
        struct.pack("<III", _G2DA_COLUMN_LIST, (0xC000 << 16) | 1, 0),
        struct.pack("<III", _G2DA_ROW_LIST, (0xC000 << 16) | 2, 4),
    ]
    fields_colm = [
        struct.pack("<III", _G2DA_COLUMN_HASH, 4, 0),  # UINT32 (id=4)
        struct.pack("<III", _G2DA_COLUMN_TYPE, 0, 4),  # UINT8 (id=0)
    ]
    fields_rows = []
    for c_idx, (_col_hash, col_type) in enumerate(columns_spec):
        gff_type_id = _G2DA_TO_GFF4_TYPE.get(col_type, 5)
        fields_rows.append(
            struct.pack("<III", _G2DA_COLUMN_1_LABEL + c_idx, gff_type_id, c_idx * 4)
        )

    all_fields_bytes = b"".join(fields_gtop + fields_colm + fields_rows)

    struct_offset = 28  # 12 ('GFF V4.0PC  ') + 16 (Header40Format)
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
