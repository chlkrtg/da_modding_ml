"""Парсер бинарных сохранений Dragon Age II (.das, GFF V4.1 SAVE V2.0)."""

from __future__ import annotations

import struct
from typing import Any

from infrastructure.bioware.gff import (
    GFF_OBJECT_ID,
    GFF_SAVEGAME_ABILITYLIST,
    GFF_SAVEGAME_CAMPAIGN,
    GFF_SAVEGAME_CREATURE_CLASS_ID,
    GFF_SAVEGAME_CREATURE_CLASS_RANK_LIST,
    GFF_SAVEGAME_CREATURE_STATS,
    GFF_SAVEGAME_EQUIPMENT_ITEMS,
    GFF_SAVEGAME_META_NAME,
    GFF_SAVEGAME_MONEY,
    GFF_SAVEGAME_OBJECT_NAME,
    GFF_SAVEGAME_PARTYLIST,
    GFF_SAVEGAME_PARTYPOOLMEMBERS,
    GFF_SAVEGAME_PLAYERCHAR,
    GFF_SAVEGAME_PLAYERCHAR_CHAR,
    GFF_SAVEGAME_STATLIST,
    GFF_SAVEGAME_STATPROPERTY_BASE,
    GFF_SAVEGAME_STATPROPERTY_CURRENT,
    GFF_SAVEGAME_STATPROPERTY_INDEX,
    GFF_SAVEGAME_STATPROPERTY_MODIFIER,
    GFF_SCRIPTVARTABLE,
    GFF_SCRIPTVARTABLE_NAME,
    GFF_SCRIPTVARTABLE_VALUE,
    GFF_TAG,
    GFF_TEMPLATERESREF,
    read_gff4_bytes,
)
from infrastructure.bioware.tlk import load_tlk_strings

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

DA2_STAT_NAMES: tuple[str, ...] = tuple(DA2_SAVE_STAT_INDEX_MAP.values())


def extract_creature_stats(creature_struct: dict[int, Any]) -> dict[str, dict[str, float]]:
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

    hero_stats = extract_creature_stats(player_char)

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

    _DAS_EQUIP_SLOT_BY_POS_X: dict[int, str] = {
        0: "main_hand",
        1: "off_hand",
        4: "armor",
        5: "helm",
        6: "boots",
        7: "gloves",
        8: "belt",
        9: "amulet",
        10: "ring_1",
        11: "ring_2",
    }

    equipped_raw: list[dict[str, Any]] = []
    for eq_struct in player_char.get(GFF_SAVEGAME_EQUIPMENT_ITEMS) or []:
        if not isinstance(eq_struct, dict):
            continue

        pos_vec = eq_struct.get(4)
        slot_from_pos = ""
        if isinstance(pos_vec, (list, tuple)) and len(pos_vec) >= 1:
            slot_from_pos = _DAS_EQUIP_SLOT_BY_POS_X.get(int(round(float(pos_vec[0]))), "")

        prop_ids = eq_struct.get(1013) or []
        prop_powers_raw = eq_struct.get(1014) or []
        eq_props: list[dict[str, Any]] = []

        for idx_p, pid_raw in enumerate(prop_ids):
            pid = int(pid_raw or 0)
            if pid <= 0:
                continue
            pwr = 1.0
            if idx_p < len(prop_powers_raw):
                raw_bits = int(prop_powers_raw[idx_p] or 0)
                if raw_bits != 0:
                    pwr = float(struct.unpack("<f", struct.pack("<I", raw_bits & 0xFFFFFFFF))[0])
            eq_props.append({"property_id": pid, "power": round(pwr, 4)})

        var_table: dict[str, Any] = {}
        for v in eq_struct.get(GFF_SCRIPTVARTABLE) or []:
            if isinstance(v, dict):
                vname = str(v.get(GFF_SCRIPTVARTABLE_NAME) or "").strip("\x00")
                if vname:
                    var_table[vname] = v.get(GFF_SCRIPTVARTABLE_VALUE)

        tag_str = str(eq_struct.get(16222) or eq_struct.get(GFF_TAG) or "").strip("\x00")
        resref_str = str(eq_struct.get(GFF_TEMPLATERESREF) or "").strip("\x00")
        raw_subitems = eq_struct.get(1019) or []
        subitems: list[str] = [
            str(s).strip("\x00").strip()
            for s in raw_subitems
            if str(s).strip("\x00").strip()
        ]

        equipped_raw.append(
            {
                "tag": tag_str or resref_str,
                "resref": resref_str,
                "slot_hint": slot_from_pos,
                "material": int(eq_struct.get(16230) or 0),
                "level": int(eq_struct.get(16238) or level),
                "cost": int(eq_struct.get(1001) or 0),
                "properties": eq_props,
                "var_table": var_table,
                "subitems": subitems,
                "item_level": int(eq_struct.get(16238) or 0),
            }
        )

    companions: list[dict[str, Any]] = []
    for member in party_list.get(GFF_SAVEGAME_PARTYPOOLMEMBERS) or []:
        if not isinstance(member, dict):
            continue
        m_name_raw = member.get(GFF_SAVEGAME_OBJECT_NAME)
        if isinstance(m_name_raw, tuple):
            m_sref, m_txt = int(m_name_raw[0] or 0), str(m_name_raw[1] or "").strip("\x00").strip()
            m_name = m_txt or tlk_map.get(m_sref, "")
        else:
            m_name = str(m_name_raw or "").strip("\x00").strip()
        m_name = m_name or str(member.get(GFF_TEMPLATERESREF) or "Спутник").strip("\x00")
        m_stats = extract_creature_stats(member)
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
            "equipped_raw": equipped_raw,
            "abilities": sorted(set(abilities)),
        },
        "money_copper": money_copper,
        "companions": companions,
    }
