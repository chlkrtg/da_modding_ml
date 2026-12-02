"""Бинарный генератор файлов локализации BioWare GFF V4.0 TLK V0.2 PC (.tlk) для Dragon Age II."""

from __future__ import annotations

import struct


def build_tlk_bytes(entries: list[tuple[int, str]]) -> bytes:
    """Компилирует список (strref_id, text) в бинарный формат
    BioWare GFF V4.0 TLK V0.2 PC (.tlk)."""
    sorted_entries = sorted(entries, key=lambda x: int(x[0]))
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
        offset = _align_end(4)
        text_z = text if text.endswith("\x00") else (text + "\x00")
        encoded = text_z.encode("utf-16-le")
        data_section.extend(struct.pack("<I", len(text_z)))
        data_section.extend(encoded)
        return offset

    # 1. Корневая структура 'TLK ' (4 байта: ссылка на список [STRN])
    _allocate(4, 4)

    count = len(sorted_entries)
    if count == 0:
        struct.pack_into("<I", data_section, 0, 0xFFFFFFFF)
    else:
        list_addr = _align_end(4)
        struct.pack_into("<I", data_section, 0, list_addr)
        data_section.extend(struct.pack("<I", count))
        elem_offset = _allocate(count * 8, 1)

        for str_id, text in sorted_entries:
            str_addr = _write_ecstring(text)
            struct.pack_into("<II", data_section, elem_offset, int(str_id) & 0xFFFFFFFF, str_addr)
            elem_offset += 8

    # 2. Заголовок и метаданные структур ('TLK ' и 'STRN')
    fields_bytes = (
        struct.pack("<III", 19001, (0xC000 << 16) | 1, 0)  # TALK_STRING_LIST: [STRN]
        + struct.pack("<III", 19002, 4, 0)  # TALK_STRING_ID: UINT32
        + struct.pack("<III", 19003, 14, 4)  # TALK_STRING: ECString
    )

    struct_offset = 28
    field_offset = struct_offset + 2 * 16  # 60
    data_offset = field_offset + len(fields_bytes)  # 96

    structs_bytes = struct.pack("<4sIII", b"TLK ", 1, field_offset, 4) + struct.pack(
        "<4sIII", b"STRN", 2, field_offset + 12, 8
    )

    header_bytes = struct.pack(
        "<4s4s4s4s4sII",
        b"GFF ",
        b"V4.0",
        b"PC  ",
        b"TLK ",
        b"V0.2",
        2,
        data_offset,
    )

    return header_bytes + structs_bytes + fields_bytes + bytes(data_section)
