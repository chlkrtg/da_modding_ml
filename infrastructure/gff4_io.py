"""Нативный парсер бинарных файлов BioWare GFF V4.0 / V4.1 (.das, .das.met, .uti) для DA2."""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, field
from typing import Any

# Все 59 характеристик Dragon Age II из StatPropertyNames2.txt (индексы 1..59)
DA2_STAT_NAMES: tuple[str, ...] = (
    "Strength",
    "Dexterity",
    "Willpower",
    "Magic",
    "Cunning",
    "Constitution",
    "Health",
    "Mana_Stamina",
    "Attack",
    "Defense",
    "Armor",
    "DamageScale",
    "SpellPower",
    "Regeneration_Health",
    "Level",
    "Displacement",
    "Inventory_Size",
    "AI_BEHAVIOR",
    "Experience",
    "Flanking_Angle",
    "Melee_Crit_Modifier",
    "Missile_Shield",
    "Ranged_Crit_Modifier",
    "Ranged_Aim_Speed",
    "BaseAttackRating",
    "BaseDefenseRating",
    "CurrentClass",
    "Regeneration_Health_Combat",
    "Regeneration_Stamina",
    "Regeneration_Stamina_Combat",
    "AttackSpeedModifier",
    "Resistance_Mind",
    "Resistance_Physical",
    "Attribute_points",
    "Skill_points",
    "talent_spell_points",
    "Background",
    "specialization_points",
    "DamageBonus",
    "Threat_Decrease_Rate",
    "Fatique",
    "Damage_Resistance_Fire",
    "Damage_Resistance_Cold",
    "Damage_Resistance_Electricity",
    "Damage_Resistance_Nature",
    "Damage_Resistance_Spirit",
    "Damage_Shield_points",
    "Damage_Shield_strength",
    "Damage_OffHand",
    "Damage_MainHand",
    "Healing_Effect_Factor",
    "Spell_resistance",
    "AP_BONUS",
    "CriticalRange",
    "Fire_Damage_Bonus",
    "Spirit_Damage_Bonus",
    "Cold_Damage_Bonus",
    "Nature_Damage_Bonus",
    "Electricity_Damage_Bonus",
)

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
GFF_SAVEGAME_EQUIPMENT = 16214
GFF_SAVEGAME_EQUIPMENTSET = 16215
GFF_SAVEGAME_EQUIPMENTSET_SLOT = 16216
GFF_SAVEGAME_EQUIPMENTSET_OBJECT = 16217
GFF_SAVEGAME_EQUIPMENT_ACTIVESET = 16218
GFF_SAVEGAME_EQUIPMENT_ITEMS = 16219
GFF_SAVEGAME_MAX_ITEMS = 16226
GFF_SAVEGAME_OBJECT_NAME = 16255
GFF_SAVEGAME_PARTY_APPROVAL_LIST = 16275
GFF_SAVEGAME_PARTY_APPROVAL_ID = 16276
GFF_SAVEGAME_PARTY_APPROVAL_LEVEL = 16277
GFF_SAVEGAME_PLAYER_TIME_PLAYED = 16298

GFF_SAVEGAME_STATPROPERTY_BASE = 16300
GFF_SAVEGAME_STATPROPERTY_MODIFIER = 16301
GFF_SAVEGAME_STATPROPERTY_CURRENT = 16302
GFF_SAVEGAME_STATPROPERTY_COMREGEN = 16303
GFF_SAVEGAME_STATPROPERTY_REGEN = 16304
GFF_SAVEGAME_SPELLLIST = 16305
GFF_SAVEGAME_TALENTLIST = 16306
GFF_SAVEGAME_SKILLLIST = 16307
GFF_SAVEGAME_ABILITYLIST = 16309
GFF_SAVEGAME_APPEARANCE = 16320
GFF_SAVEGAME_APPEARANCE_GENDER = 16322
GFF_SAVEGAME_STATLIST = 16350
GFF_SAVEGAME_STATPROPERTY_INDEX = 16353
GFF_SAVEGAME_CREATURE_RACE = 16460
GFF_SAVEGAME_CREATURE_CLASS_RANK_LIST = 16464
GFF_SAVEGAME_CREATURE_CLASS_ID = 16465
GFF_SAVEGAME_CREATURE_CLASS_RANK = 16466

GFF_SAVEGAME_META_AREANAME = 16800
GFF_SAVEGAME_META_TIMEPLAYED = 16801
GFF_SAVEGAME_META_LEVEL = 16802
GFF_SAVEGAME_META_CLASS = 16803
GFF_SAVEGAME_META_GENDER = 16804
GFF_SAVEGAME_META_RACE = 16805
GFF_SAVEGAME_META_BACKGROUND = 16806
GFF_SAVEGAME_META_NAME = 16807
GFF_SAVEGAME_META_SAVENAME = 16808

GFF_SCRIPTVARTABLE = 17000
GFF_SCRIPTVARTABLE_NAME = 17001
GFF_SCRIPTVARTABLE_TYPE = 17002
GFF_SCRIPTVARTABLE_VALUE = 17003

_PRIMITIVE_SPECS: dict[int, tuple[str, int]] = {
    0: ("B", 1),  # UINT8
    1: ("b", 1),  # INT8
    2: ("H", 2),  # UINT16
    3: ("h", 2),  # INT16
    4: ("I", 4),  # UINT32
    5: ("i", 4),  # INT32
    6: ("Q", 8),  # UINT64
    7: ("q", 8),  # INT64
    8: ("f", 4),  # FLOAT32
    9: ("d", 8),  # FLOAT64
    10: ("3f", 12),  # Vector3f
    12: ("4f", 16),  # Vector4f
    13: ("4f", 16),  # Quaternionf
    15: ("4f", 16),  # Color4f
    16: ("16f", 64),  # Matrix4x4f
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


# Официальная таблица ID свойств из properties.gda (Dragon Age II)
DA2_SAVE_STAT_INDEX_MAP: dict[int, str] = {
    1: "Strength",
    2: "Dexterity",
    3: "Magic",
    4: "Cunning",
    5: "Willpower",
    6: "Constitution",
    7: "Health",
    8: "Health_Reserve_Percentage",
    9: "Health_Regeneration_Combat",
    10: "Mana",
    11: "Mana_Reserve_Percentage",
    12: "Mana_Regeneration_Combat",
    13: "Attack_Scaled",
    14: "Attack_Absolute",
    15: "Critical_Hit_Chance_Bonus",
    16: "Damage_Critical_Bonus_Factor",
    17: "Damage_Physical_Bonus_Factor",
    18: "Damage_Fire_Bonus_Factor",
    19: "Damage_Cold_Bonus_Factor",
    20: "Damage_Electricity_Bonus_Factor",
    21: "Damage_Nature_Bonus_Factor",
    22: "Damage_Spirit_Bonus_Factor",
    23: "Armor_Penetration",
    24: "Defense_Scaled",
    25: "Defense_Absolute",
    26: "Armor_Scaled",
    27: "Fire_Resistance_Scaled",
    28: "Cold_Resistance_Scaled",
    29: "Electricity_Resistance_Scaled",
    30: "Nature_Resistance_Scaled",
    31: "Spirit_Resistance_Scaled",
    32: "Damage_Resistance",
    33: "Magic_Resistance",
    34: "Force_Resistance",
    35: "Experience",
    36: "Level",
    37: "Inventory_Size",
    38: "Attribute_Points",
    39: "Talent_Points",
    40: "Specialization_Points",
    41: "Threat_Decay_Rate",
    42: "Animation_Speed_Modifier",
    43: "AI_Behaviour",
    44: "Armor_Absolute",
    45: "Fire_Resistance_Absolute",
    46: "Cold_Resistance_Absolute",
    47: "Electricity_Resistance_Absolute",
    48: "Nature_Resistance_Absolute",
    49: "Spirit_Resistance_Absolute",
    50: "Primary_Attribute",
    51: "Displacement",
    52: "Damage_Ability_Bonus_Factor",
    53: "Threat_Modifier",
    54: "Hate_Modifier",
}


def _extract_creature_stats(creature_struct: dict[int, Any]) -> dict[str, dict[str, float]]:
    """Извлекает словарь всех характеристик существа из SAVEGAME_CREATURE_STATS."""
    stats_block = creature_struct.get(GFF_SAVEGAME_CREATURE_STATS) or {}
    stat_entries = stats_block.get(GFF_SAVEGAME_STATLIST) or []
    result: dict[str, dict[str, float]] = {
        name: {"base": 0.0, "modifier": 0.0, "current": 0.0}
        for name in DA2_SAVE_STAT_INDEX_MAP.values()
    }
    for entry in stat_entries:
        if not isinstance(entry, dict):
            continue
        idx = int(entry.get(GFF_SAVEGAME_STATPROPERTY_INDEX) or 0)
        stat_name = DA2_SAVE_STAT_INDEX_MAP.get(idx)
        if not stat_name:
            continue

        base_v = float(entry.get(GFF_SAVEGAME_STATPROPERTY_BASE) or 0.0)
        mod_v = float(entry.get(GFF_SAVEGAME_STATPROPERTY_MODIFIER) or 0.0)
        raw_cur = entry.get(GFF_SAVEGAME_STATPROPERTY_CURRENT)
        cur_v = float(raw_cur) if raw_cur is not None else (base_v + mod_v)
        result[stat_name] = {
            "base": base_v,
            "modifier": mod_v,
            "current": cur_v,
        }
    return result


def parse_das_save(blob: bytes) -> dict[str, Any]:
    """Разбирает бинарный файл сохранения Dragon Age II (.das) в профиль героя и отряда."""
    doc = read_gff4_bytes(blob)
    root = doc.root

    party_list = root.get(GFF_SAVEGAME_PARTYLIST) or {}
    player_wrap = root.get(GFF_SAVEGAME_PLAYERCHAR) or {}
    player_char = player_wrap.get(GFF_SAVEGAME_PLAYERCHAR_CHAR) or player_wrap

    from infrastructure.tlk_parser import load_tlk_strings

    tlk_map = load_tlk_strings()
    meta_name = root.get(GFF_SAVEGAME_META_NAME)
    if not meta_name and isinstance(root.get(GFF_SAVEGAME_CAMPAIGN), dict):
        meta_name = root[GFF_SAVEGAME_CAMPAIGN].get(GFF_SAVEGAME_META_NAME)

    raw_name = meta_name or player_char.get(GFF_SAVEGAME_OBJECT_NAME)
    if isinstance(raw_name, tuple):
        strref_val, str_text = int(raw_name[0] or 0), str(raw_name[1] or "").strip("\x00").strip()
        hero_name = (
            str_text
            or tlk_map.get(strref_val, "")
            or (f"Хоук #{strref_val}" if strref_val else "Хоук")
        )
    else:
        hero_name = str(raw_name or "Хоук").strip("\x00").strip() or "Хоук"

    hero_stats = _extract_creature_stats(player_char)

    # Определяем класс из SavegameCreatureClassRankList (16464) или Primary_Attribute (50)
    class_id = 0
    for crank in player_char.get(GFF_SAVEGAME_CREATURE_CLASS_RANK_LIST) or []:
        if isinstance(crank, dict):
            cid = int(crank.get(GFF_SAVEGAME_CREATURE_CLASS_ID) or 0)
            if cid > 0:
                class_id = cid
                break
    if class_id == 0:
        prim = int((hero_stats.get("Primary_Attribute") or {}).get("base") or 0)
        class_id = {1: 1, 2: 2, 3: 3}.get(prim, 3)

    # В DA2: 1 = Воин, 2 = Разбойник, 3 = Маг
    class_map = {1: "warrior", 2: "rogue", 3: "mage"}
    class_key = class_map.get(class_id, "mage")

    exp_val = int((hero_stats.get("Experience") or {}).get("base") or 0)
    raw_lvl = int((hero_stats.get("Level") or {}).get("base") or 0)
    if raw_lvl <= 1 and exp_val > 0:
        calc_lvl = 1
        while calc_lvl < 50 and exp_val >= 1000 * calc_lvl * (calc_lvl + 1):
            calc_lvl += 1
        level = calc_lvl
        hero_stats["Level"] = {"base": float(level), "modifier": 0.0, "current": float(level)}
    else:
        level = max(1, raw_lvl)

    money_copper = int(
        party_list.get(GFF_SAVEGAME_MONEY) or player_char.get(GFF_SAVEGAME_MONEY) or 0
    )

    stats_block = player_char.get(GFF_SAVEGAME_CREATURE_STATS) or {}
    abilities: list[int] = []
    for raw_ab in stats_block.get(GFF_SAVEGAME_ABILITYLIST) or []:
        if isinstance(raw_ab, int) and raw_ab > 0:
            abilities.append(raw_ab)

    companions: list[dict[str, Any]] = []
    for member in party_list.get(GFF_SAVEGAME_PARTYPOOLMEMBERS) or []:
        if not isinstance(member, dict):
            continue
        m_name_raw = member.get(GFF_SAVEGAME_OBJECT_NAME)
        m_name = m_name_raw[1] if isinstance(m_name_raw, tuple) else str(m_name_raw or "")
        m_name = m_name.strip("\x00").strip() or str(
            member.get(GFF_TEMPLATERESREF) or "Спутник"
        ).strip("\x00")
        m_stats = _extract_creature_stats(member)
        companions.append(
            {
                "object_id": int(member.get(GFF_OBJECT_ID) or 0),
                "name": m_name,
                "resref": str(member.get(GFF_TEMPLATERESREF) or "").strip("\x00"),
                "level": int((m_stats.get("Level") or {}).get("current") or level),
                "stats": m_stats,
            }
        )

    return {
        "file_type": doc.file_type,
        "version": doc.version,
        "hero": {
            "name": hero_name,
            "class_key": class_key,
            "level": level,
            "experience": exp_val,
            "stats": hero_stats,
            "abilities": sorted(set(abilities)),
        },
        "money_copper": money_copper,
        "companions": companions,
    }


def _parse_gff3_uti_bytes(blob: bytes) -> dict[str, Any]:
    """Читает бинарный файл предмета BioWare GFF V3.2 (UTI V3.2)."""
    if len(blob) < 56:
        raise ValueError("Файл UTI слишком короткий")

    (
        _sig,
        _ver,
        struct_off,
        struct_cnt,
        field_off,
        field_cnt,
        label_off,
        label_cnt,
        field_data_off,
        _field_data_cnt,
        field_idx_off,
        _field_idx_cnt,
        list_idx_off,
        _list_idx_cnt,
    ) = struct.unpack_from("<4s4s12I", blob, 0)

    # В Dragon Age II GFF V3.2 длина каждой записи в таблице
    # меток — 32 байта (в отличие от 16 в NWN)
    labels: list[str] = []
    for i in range(label_cnt):
        off = label_off + i * 16
        if off + 16 > len(blob):
            break
        raw_lbl = blob[off : off + 16]
        labels.append(raw_lbl.rstrip(b"\x00").decode("ascii", errors="replace"))

    def _read_gff3_field(f_idx: int) -> tuple[str, Any]:
        foff = field_off + f_idx * 12
        if foff + 12 > len(blob):
            return f"field_{f_idx}", None
        ftype, lbl_idx, data_or_off = struct.unpack_from("<III", blob, foff)
        lbl = labels[lbl_idx] if lbl_idx < len(labels) else f"field_{lbl_idx}"

        if ftype in (0, 2, 4):  # BYTE, WORD, DWORD
            return lbl, int(data_or_off)
        if ftype == 1:  # CHAR
            return lbl, struct.unpack("<b", struct.pack("<I", data_or_off)[:1])[0]
        if ftype == 3:  # SHORT
            return lbl, struct.unpack("<h", struct.pack("<I", data_or_off)[:2])[0]
        if ftype == 5:  # INT
            return lbl, struct.unpack("<i", struct.pack("<I", data_or_off))[0]
        if ftype == 8:  # FLOAT
            return lbl, struct.unpack("<f", struct.pack("<I", data_or_off))[0]
        if ftype == 10:  # CExoString
            pos = field_data_off + data_or_off
            if pos + 4 > len(blob):
                return lbl, ""
            (slen,) = struct.unpack_from("<I", blob, pos)
            end = min(len(blob), pos + 4 + slen)
            return lbl, blob[pos + 4 : end].decode("utf-8", errors="replace").rstrip("\x00")
        if ftype == 11:  # CResRef (в DA2 GFF3 может быть 1-байтовый или 4-байтовый префикс длины)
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
        if ftype == 12:  # CExoLocString
            pos = field_data_off + data_or_off
            if pos + 12 > len(blob):
                return lbl, (0, "")
            tot_size, strref, str_cnt = struct.unpack_from("<III", blob, pos)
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
        if ftype == 14:  # Struct
            return lbl, _read_gff3_struct(data_or_off)
        if ftype == 15:  # List
            pos = list_idx_off + data_or_off
            if pos + 4 > len(blob):
                return lbl, []
            (lcnt,) = struct.unpack_from("<I", blob, pos)
            if lcnt == 0 or pos + 4 + lcnt * 4 > len(blob):
                return lbl, []
            s_indices = struct.unpack_from(f"<{lcnt}I", blob, pos + 4)
            return lbl, [_read_gff3_struct(si) for si in s_indices]
        return lbl, None

    def _read_gff3_struct(s_idx: int) -> dict[str, Any]:
        soff = struct_off + s_idx * 12
        if s_idx >= struct_cnt or soff + 12 > len(blob):
            return {}
        _sid, data_or_idx, f_cnt = struct.unpack_from("<III", blob, soff)
        if f_cnt == 0:
            return {}
        if f_cnt == 1:
            k, v = _read_gff3_field(data_or_idx)
            return {k: v}
        idx_pos = field_idx_off + data_or_idx
        if idx_pos + f_cnt * 4 > len(blob):
            return {}
        f_indices = struct.unpack_from(f"<{f_cnt}I", blob, idx_pos)
        res: dict[str, Any] = {}
        for fi in f_indices:
            k, v = _read_gff3_field(fi)
            res[k] = v
        return res

    top = _read_gff3_struct(0)
    loc_name = top.get("LocalizedName")
    name_strref, name_text = loc_name if isinstance(loc_name, tuple) else (0, str(loc_name or ""))
    loc_desc = top.get("Description")
    desc_strref, desc_text = loc_desc if isinstance(loc_desc, tuple) else (0, str(loc_desc or ""))

    props: list[dict[str, Any]] = []
    for p in top.get("PropertiesList") or []:
        if isinstance(p, dict):
            props.append(
                {
                    "property_id": int(p.get("PropertyID") or 0),
                    "power": float(p.get("PropertyPower") or 1.0),
                }
            )

    var_table: dict[str, Any] = {}
    for v in top.get("VarTable") or []:
        if isinstance(v, dict) and v.get("Name"):
            var_table[str(v["Name"])] = v.get("Value")

    return {
        "tag": str(top.get("Tag") or ""),
        "resref": str(top.get("TemplateResRef") or ""),
        "name": name_text,
        "name_strref": name_strref,
        "description": desc_text,
        "desc_strref": desc_strref,
        "base_item": int(top.get("BaseItem") or 0),
        "material": int(top.get("Material") or 0),
        "level": int(top.get("Level") or 1),
        "cost": int(top.get("CostModifier") or 0),
        "model_variation": int(top.get("ModelVariation") or 0),
        "unique": int(top.get("Unique") or 0),
        "icon": str(top.get("Icon") or ""),
        "properties": props,
        "var_table": var_table,
    }


def parse_uti_item(blob: bytes) -> dict[str, Any]:
    """Разбирает бинарный (.uti) или XML (<gff3 type='UTI'>) предмет снаряжения DA2."""
    stripped = blob.lstrip()
    if stripped.startswith(b"<"):
        import xml.etree.ElementTree as ET

        xml_root = ET.fromstring(stripped.decode("utf-8", errors="replace"))
        top_struct = xml_root.find("./struct")
        fields_by_label: dict[str, Any] = {}
        props_xml: list[dict[str, Any]] = []
        vars_xml: dict[str, Any] = {}
        name_strref = 0
        desc_strref = 0

        if top_struct is not None:
            for elem in top_struct:
                lbl = elem.attrib.get("label", "")
                if elem.tag == "locstring":
                    sref = int(elem.attrib.get("strref") or 0)
                    if lbl == "LocalizedName":
                        name_strref = sref
                    elif lbl == "Description":
                        desc_strref = sref
                    fields_by_label[lbl] = (elem.text or "").strip()
                elif elem.tag == "list" and lbl == "PropertiesList":
                    for st in elem.findall("./struct"):
                        p_entry: dict[str, Any] = {}
                        for pe in st:
                            plbl = pe.attrib.get("label", "")
                            if plbl == "PropertyID":
                                p_entry["property_id"] = int(pe.text or 0)
                            elif plbl == "PropertyPower":
                                p_entry["power"] = float(pe.text or 1.0)
                        if p_entry:
                            props_xml.append(p_entry)
                elif elem.tag == "list" and lbl == "VarTable":
                    for st in elem.findall("./struct"):
                        vname = ""
                        vval: Any = None
                        for ve in st:
                            vlbl = ve.attrib.get("label", "")
                            if vlbl == "Name":
                                vname = (ve.text or "").strip()
                            elif vlbl == "Value":
                                vval = (ve.text or "").strip()
                        if vname:
                            vars_xml[vname] = vval
                else:
                    fields_by_label[lbl] = (elem.text or "").strip()

        return {
            "tag": str(fields_by_label.get("Tag") or ""),
            "resref": str(fields_by_label.get("TemplateResRef") or ""),
            "name": str(fields_by_label.get("LocalizedName") or ""),
            "name_strref": name_strref,
            "description": str(fields_by_label.get("Description") or ""),
            "desc_strref": desc_strref,
            "base_item": int(fields_by_label.get("BaseItem") or 0),
            "material": int(fields_by_label.get("Material") or 0),
            "level": int(fields_by_label.get("Level") or 1),
            "cost": int(fields_by_label.get("CostModifier") or 0),
            "model_variation": int(fields_by_label.get("ModelVariation") or 0),
            "unique": int(fields_by_label.get("Unique") or 0),
            "icon": str(fields_by_label.get("Icon") or ""),
            "properties": props_xml,
            "var_table": vars_xml,
        }

    if blob[:4] == b"UTI " and blob[4:8] == b"V3.2":
        return _parse_gff3_uti_bytes(blob)

    doc = read_gff4_bytes(blob)
    root = doc.root

    loc_name = root.get(GFF_NAME)
    name_strref, name_text = loc_name if isinstance(loc_name, tuple) else (0, str(loc_name or ""))
    loc_desc = root.get(GFF_ITEM_DESCRIPTION)
    desc_strref, desc_text = loc_desc if isinstance(loc_desc, tuple) else (0, str(loc_desc or ""))

    props: list[dict[str, Any]] = []
    for p in root.get(GFF_ITEM_PROPERTYLIST) or []:
        if isinstance(p, dict):
            pid = int(p.get(GFF_ITEM_PROPERTY_EFFECTID) or p.get(GFF_ITEM_PROP_PROPERTYNAME) or 0)
            power = float(p.get(GFF_ITEM_PROPERTY_POWERS) or 1.0)
            props.append({"property_id": pid, "power": power})

    var_table: dict[str, Any] = {}
    for v in root.get(GFF_SCRIPTVARTABLE) or []:
        if isinstance(v, dict):
            vname = str(v.get(GFF_SCRIPTVARTABLE_NAME) or "").strip("\x00")
            if vname:
                var_table[vname] = v.get(GFF_SCRIPTVARTABLE_VALUE)

    return {
        "tag": str(root.get(GFF_TAG) or "").strip("\x00"),
        "resref": str(root.get(GFF_TEMPLATERESREF) or "").strip("\x00"),
        "name": name_text.strip("\x00"),
        "name_strref": name_strref,
        "description": desc_text.strip("\x00"),
        "desc_strref": desc_strref,
        "base_item": int(root.get(GFF_ITEM_BASEID) or 0),
        "material": int(root.get(GFF_ITEM_MATERIAL) or 0),
        "level": int(root.get(1025) or 1),
        "cost": int(root.get(GFF_ITEM_COST) or 0),
        "model_variation": int(root.get(GFF_ITEM_MODELVARIATION) or 0),
        "unique": int(root.get(1021) or 0),
        "icon": str(root.get(1018) or "").strip("\x00"),
        "properties": props,
        "var_table": var_table,
    }
