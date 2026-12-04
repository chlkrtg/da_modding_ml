"""Низкоуровневые бинарные ридеры BioWare GFF V3.2 и GFF V4.0 / V4.1."""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, field
from typing import Any

# Ключевые бинарные GFF ID полей из BinaryGFFIDList.h
GFF_TAG = 1
GFF_NAME = 2
GFF_TEMPLATERESREF = 3
GFF_OBJECT_ID = 23

GFF_ITEM_BASEID = 1000
GFF_ITEM_COST = 1001
GFF_ITEM_STACKSIZE = 1002
GFF_ITEM_PLOT = 1004
GFF_ITEM_MODELVARIATION = 1007
GFF_ITEM_DESCRIPTION = 1008
GFF_ITEM_PROPERTYLIST = 1009
GFF_ITEM_MATERIAL = 1010
GFF_ITEM_ABILITYID = 1011
GFF_ITEM_PROPERTIES = 1013
GFF_ITEM_PROPERTY_POWERS = 1014
GFF_ITEM_PROPERTY_EFFECTID = 1015
GFF_ITEM_CRAFTINGRECIPEID = 1020

GFF_ITEM_PROP_PARAM1 = 2000
GFF_ITEM_PROP_PROPERTYNAME = 2001
GFF_ITEM_PROP_SUBTYPE = 2002
GFF_ITEM_PROP_COSTTABLE = 2003
GFF_ITEM_PROP_COSTVALUE = 2004
GFF_ITEM_PROP_PARAM1VALUE = 2005

GFF_SAVEGAME_CAMPAIGN = 16000
GFF_SAVEGAME_AREALIST = 16001
GFF_SAVEGAME_PLAYERCHAR = 16002
GFF_SAVEGAME_PARTYLIST = 16003
GFF_SAVEGAME_PARTYPOOLMEMBERS = 16204
GFF_SAVEGAME_PLAYERCHAR_CHAR = 16208
GFF_SAVEGAME_CREATURE_STATS = 16209
GFF_SAVEGAME_BACKPACK = 16210
GFF_SAVEGAME_PLOTITEMS = 16211
GFF_SAVEGAME_MONEY = 16212
GFF_SAVEGAME_EQUIPMENT_ITEMS = 16219
GFF_SAVEGAME_OBJECT_NAME = 16255

GFF_SAVEGAME_STATPROPERTY_BASE = 16300
GFF_SAVEGAME_STATPROPERTY_MODIFIER = 16301
GFF_SAVEGAME_STATPROPERTY_CURRENT = 16302
GFF_SAVEGAME_ABILITYLIST = 16309
GFF_SAVEGAME_STATLIST = 16350
GFF_SAVEGAME_STATPROPERTY_INDEX = 16353
GFF_SAVEGAME_CREATURE_CLASS_RANK_LIST = 16464
GFF_SAVEGAME_CREATURE_CLASS_ID = 16465
GFF_SAVEGAME_META_NAME = 16807

GFF_SCRIPTVARTABLE = 17000
GFF_SCRIPTVARTABLE_NAME = 17001
GFF_SCRIPTVARTABLE_VALUE = 17003

_PRIMITIVE_SPECS: dict[int, tuple[str, int]] = {
    0: ("B", 1),
    1: ("b", 1),
    2: ("H", 2),
    3: ("h", 2),
    4: ("I", 4),
    5: ("i", 4),
    6: ("Q", 8),
    7: ("q", 8),
    8: ("f", 4),
    9: ("d", 8),
    10: ("3f", 12),
    12: ("4f", 16),
    13: ("4f", 16),
    15: ("4f", 16),
    16: ("16f", 64),
}


@dataclass(slots=True)
class _GffFieldDef:
    label: int
    type_id: int
    is_list: bool
    is_struct: bool
    is_reference: bool
    offset: int


@dataclass(slots=True)
class _GffStructDef:
    fourcc: str
    size: int
    fields: list[_GffFieldDef] = field(default_factory=list)


@dataclass(slots=True)
class Gff4Document:
    """Разобранный бинарный документ GFF V4.0 / V4.1."""

    version: str
    platform: str
    file_type: str
    file_version: str
    root: dict[int, Any]


def _decode_utf16_str(buf: io.BytesIO) -> str:
    raw_len = buf.read(4)
    if len(raw_len) < 4:
        return ""
    (char_count,) = struct.unpack("<I", raw_len)
    if char_count <= 0:
        return ""
    raw_bytes = buf.read(char_count * 2)
    return raw_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")


def read_gff4_bytes(blob: bytes) -> Gff4Document:
    """Читает бинарный поток GFF V4.0 или V4.1 в словарь вложенных структур."""
    buf = io.BytesIO(blob)
    magic = buf.read(4)
    if magic != b"GFF ":
        raise ValueError(f"Некорректная сигнатура GFF: {magic!r}")

    version = buf.read(4).decode("ascii", errors="replace")
    platform = buf.read(4).decode("ascii", errors="replace")
    if version not in ("V4.0", "V4.1"):
        raise ValueError(f"Неподдерживаемая версия GFF: {version}")

    endian = ">" if platform.strip() == "X360" else "<"
    use_cstring = version >= "V4.1" or platform.strip() == "X360"

    if use_cstring:
        file_type_b, file_ver_b, struct_count, string_count, string_offset, data_offset = (
            struct.unpack(f"{endian}4s4sIIII", buf.read(24))
        )
    else:
        file_type_b, file_ver_b, struct_count, data_offset = struct.unpack(
            f"{endian}4s4sII", buf.read(16)
        )
        string_count = 0
        string_offset = data_offset

    raw_structs: list[tuple[str, int, int, int]] = []
    for _ in range(struct_count):
        fourcc_b, field_count, field_offset, struct_size = struct.unpack(
            f"{endian}4sIII", buf.read(16)
        )
        raw_structs.append(
            (fourcc_b.decode("ascii", errors="replace"), field_count, field_offset, struct_size)
        )

    structs: list[_GffStructDef] = []
    for fourcc, field_count, field_offset, struct_size in raw_structs:
        buf.seek(field_offset)
        fdefs: list[_GffFieldDef] = []
        for _ in range(field_count):
            label, raw_type, offset = struct.unpack(f"{endian}III", buf.read(12))
            flags = raw_type >> 16
            type_id = raw_type & 0xFFFF
            fdefs.append(
                _GffFieldDef(
                    label=label,
                    type_id=type_id,
                    is_list=bool(flags & 0x8000),
                    is_struct=bool(flags & 0x4000),
                    is_reference=bool(flags & 0x2000),
                    offset=offset,
                )
            )
        structs.append(_GffStructDef(fourcc=fourcc, size=struct_size, fields=fdefs))

    string_cache: list[str] = []
    if use_cstring and string_count > 0:
        buf.seek(string_offset)
        raw_pool = buf.read(max(0, data_offset - string_offset))
        string_cache = [
            s.decode("utf-8", errors="replace") for s in raw_pool.split(b"\x00")[:string_count]
        ]

    def _read_ecstring() -> str:
        (addr,) = struct.unpack(f"{endian}I", buf.read(4))
        if addr == 0xFFFFFFFF:
            return ""
        if use_cstring:
            return string_cache[addr] if addr < len(string_cache) else ""
        saved = buf.tell()
        buf.seek(data_offset + addr)
        val = _decode_utf16_str(buf)
        buf.seek(saved)
        return val

    def _read_tlkstring() -> tuple[int, str]:
        if use_cstring:
            (addr,) = struct.unpack(f"{endian}I", buf.read(4))
            if addr == 0xFFFFFFFF:
                return 0, ""
            if addr < len(string_cache):
                return int(addr), string_cache[addr]
            return int(addr), ""
        strref, addr = struct.unpack(f"{endian}II", buf.read(8))
        if addr in (0xFFFFFFFF, 0):
            return int(strref), ""
        saved = buf.tell()
        buf.seek(data_offset + addr)
        val = _decode_utf16_str(buf)
        buf.seek(saved)
        return int(strref), val

    def _read_primitive(type_id: int) -> Any:
        if type_id == 14:
            return _read_ecstring()
        if type_id == 17:
            return _read_tlkstring()
        spec = _PRIMITIVE_SPECS.get(type_id)
        if spec is None:
            return None
        fmt, size = spec
        unpacked = struct.unpack(f"{endian}{fmt}", buf.read(size))
        return unpacked[0] if len(unpacked) == 1 else list(unpacked)

    def _read_struct(struct_idx: int) -> dict[int, Any]:
        sdef = structs[struct_idx]
        base_pos = buf.tell()
        out: dict[int, Any] = {}
        for fdef in sdef.fields:
            buf.seek(base_pos + fdef.offset)
            out[fdef.label] = _read_field(fdef)
        return out

    def _read_generic_item() -> Any:
        raw_type, addr = struct.unpack(f"{endian}II", buf.read(8))
        if addr == 0xFFFFFFFF:
            return None
        flags = raw_type >> 16
        type_id = raw_type & 0xFFFF
        is_struct = bool(flags & 0x4000)
        saved = buf.tell()
        buf.seek(data_offset + addr)
        if is_struct:
            val: Any = _read_struct(type_id)
        elif type_id == 14:
            val = _decode_utf16_str(buf)
        else:
            val = _read_primitive(type_id)
        buf.seek(saved)
        return val

    def _read_reference(fdef: _GffFieldDef) -> Any:
        if fdef.type_id == 0xFFFF:
            return _read_generic_item()
        (addr,) = struct.unpack(f"{endian}I", buf.read(4))
        if addr == 0xFFFFFFFF:
            return None
        saved = buf.tell()
        buf.seek(data_offset + addr)
        if fdef.is_struct:
            val: Any = _read_struct(fdef.type_id)
        elif fdef.type_id == 14:
            val = _decode_utf16_str(buf)
        else:
            val = _read_primitive(fdef.type_id)
        buf.seek(saved)
        return val

    def _read_list(fdef: _GffFieldDef) -> Any:
        (addr,) = struct.unpack(f"{endian}I", buf.read(4))
        if addr == 0xFFFFFFFF:
            return []
        buf.seek(data_offset + addr)
        (length,) = struct.unpack(f"{endian}I", buf.read(4))
        if length <= 0:
            return []

        if fdef.is_reference:
            if fdef.type_id == 0xFFFF:
                return [_read_generic_item() for _ in range(length)]
            addrs = [struct.unpack(f"{endian}I", buf.read(4))[0] for _ in range(length)]
            items: list[Any] = []
            for item_addr in addrs:
                if item_addr == 0xFFFFFFFF:
                    items.append(None)
                    continue
                buf.seek(data_offset + item_addr)
                if fdef.is_struct:
                    items.append(_read_struct(fdef.type_id))
                elif fdef.type_id == 14:
                    items.append(_decode_utf16_str(buf))
                else:
                    items.append(_read_primitive(fdef.type_id))
            return items

        if fdef.is_struct:
            sdef = structs[fdef.type_id]
            start = buf.tell()
            res: list[Any] = []
            for idx in range(length):
                buf.seek(start + idx * sdef.size)
                res.append(_read_struct(fdef.type_id))
            return res

        if fdef.type_id == 0:
            return buf.read(length)

        return [_read_primitive(fdef.type_id) for _ in range(length)]

    def _read_field(fdef: _GffFieldDef) -> Any:
        if fdef.is_list:
            return _read_list(fdef)
        if fdef.is_reference:
            return _read_reference(fdef)
        if fdef.is_struct:
            return _read_struct(fdef.type_id)
        return _read_primitive(fdef.type_id)

    buf.seek(data_offset)
    root_struct = _read_struct(0) if structs else {}
    return Gff4Document(
        version=version,
        platform=platform.strip(),
        file_type=file_type_b.decode("ascii", errors="replace").strip(),
        file_version=file_ver_b.decode("ascii", errors="replace").strip(),
        root=root_struct,
    )


def read_gff3_bytes(blob: bytes) -> dict[str, Any]:
    """Читает корневую структуру бинарного файла BioWare GFF V3.2."""
    if len(blob) < 56:
        raise ValueError("Файл GFF V3.2 слишком короткий")

    (
        _sig,
        _ver,
        struct_off,
        struct_cnt,
        field_off,
        _field_cnt,
        label_off,
        label_cnt,
        field_data_off,
        _field_data_cnt,
        field_idx_off,
        _field_idx_cnt,
        list_idx_off,
        _list_idx_cnt,
    ) = struct.unpack_from("<4s4s12I", blob, 0)

    labels: list[str] = []
    for i in range(label_cnt):
        off = label_off + i * 16
        if off + 16 > len(blob):
            break
        raw_lbl = blob[off : off + 16]
        labels.append(raw_lbl.rstrip(b"\x00").decode("ascii", errors="replace"))

    def _read_field(f_idx: int) -> tuple[str, Any]:
        foff = field_off + f_idx * 12
        if foff + 12 > len(blob):
            return f"field_{f_idx}", None
        ftype, lbl_idx, data_or_off = struct.unpack_from("<III", blob, foff)
        lbl = labels[lbl_idx] if lbl_idx < len(labels) else f"field_{lbl_idx}"

        if ftype in (0, 2, 4):
            return lbl, int(data_or_off)
        if ftype == 1:
            return lbl, struct.unpack("<b", struct.pack("<I", data_or_off)[:1])[0]
        if ftype == 3:
            return lbl, struct.unpack("<h", struct.pack("<I", data_or_off)[:2])[0]
        if ftype == 5:
            return lbl, struct.unpack("<i", struct.pack("<I", data_or_off))[0]
        if ftype == 8:
            return lbl, struct.unpack("<f", struct.pack("<I", data_or_off))[0]
        if ftype == 10:
            pos = field_data_off + data_or_off
            if pos + 4 > len(blob):
                return lbl, ""
            (slen,) = struct.unpack_from("<I", blob, pos)
            end = min(len(blob), pos + 4 + slen)
            return lbl, blob[pos + 4 : end].decode("utf-8", errors="replace").rstrip("\x00")
        if ftype == 11:
            pos = field_data_off + data_or_off
            if pos + 1 > len(blob):
                return lbl, ""
            slen = blob[pos]
            if slen == 0 and pos + 4 <= len(blob):
                (slen32,) = struct.unpack_from("<I", blob, pos)
                if 0 < slen32 <= 64 and pos + 4 + slen32 <= len(blob):
                    return lbl, blob[pos + 4 : pos + 4 + slen32].decode(
                        "ascii", errors="replace"
                    ).rstrip("\x00")
            end = min(len(blob), pos + 1 + slen)
            return lbl, blob[pos + 1 : end].decode("ascii", errors="replace").rstrip("\x00")
        if ftype == 12:
            pos = field_data_off + data_or_off
            if pos + 12 > len(blob):
                return lbl, (0, "")
            tot_size, strref, str_cnt = struct.unpack_from("<III", blob, pos)
            if strref == 0xFFFFFFFF:
                strref = 0
            end_pos = min(len(blob), pos + 4 + tot_size)
            text_val = ""
            cur = pos + 12
            for _ in range(min(str_cnt, 32)):
                if cur + 8 > end_pos:
                    break
                _lang_id, slen = struct.unpack_from("<II", blob, cur)
                if not text_val and slen > 0 and cur + 8 + slen <= end_pos:
                    text_val = (
                        blob[cur + 8 : cur + 8 + slen]
                        .decode("utf-8", errors="replace")
                        .rstrip("\x00")
                    )
                cur += 8 + slen
            return lbl, (int(strref), text_val)
        if ftype == 14:
            return lbl, _read_struct(data_or_off)
        if ftype == 15:
            pos = list_idx_off + data_or_off
            if pos + 4 > len(blob):
                return lbl, []
            (lcnt,) = struct.unpack_from("<I", blob, pos)
            if lcnt == 0 or pos + 4 + lcnt * 4 > len(blob):
                return lbl, []
            s_indices = struct.unpack_from(f"<{lcnt}I", blob, pos + 4)
            return lbl, [_read_struct(si) for si in s_indices]
        if ftype == 17:  # TLKString / StrRef напрямую в DA2 GFF V3.2
            sref = 0 if data_or_off == 0xFFFFFFFF else int(data_or_off)
            return lbl, (sref, "")
        return lbl, None

    def _read_struct(s_idx: int) -> dict[str, Any]:
        soff = struct_off + s_idx * 12
        if s_idx >= struct_cnt or soff + 12 > len(blob):
            return {}
        _sid, data_or_idx, f_cnt = struct.unpack_from("<III", blob, soff)
        if f_cnt == 0:
            return {}
        if f_cnt == 1:
            k, v = _read_field(data_or_idx)
            return {k: v}
        idx_pos = field_idx_off + data_or_idx
        if idx_pos + f_cnt * 4 > len(blob):
            return {}
        f_indices = struct.unpack_from(f"<{f_cnt}I", blob, idx_pos)
        res: dict[str, Any] = {}
        for fi in f_indices:
            k, v = _read_field(fi)
            res[k] = v
        return res

    return _read_struct(0)
