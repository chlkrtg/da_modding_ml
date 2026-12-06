"""Нативный парсер таблиц предметов DA2 (itm_base.gda, item_materials.gda, item_properties.gda)."""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from infrastructure.bioware import (
    DA2_SAVE_STAT_INDEX_MAP,
    load_tlk_strings,
    parse_uti_item,
    read_gda_to_dataframe,
)

ITEMS_GDA_DIR = Path(__file__).resolve().parents[1] / "data" / "gda" / "items"

STATIC_IMG_DIR = Path(__file__).resolve().parents[1] / "web" / "static" / "img"

GUICOLOR_TO_ICON_SUFFIX: dict[int, int] = {
    6229016: 0,  # Красный (Красная сталь / Красный кедр / Алая кожа/ткань)
    4144702: 1,  # Оникс / Бронза (Оникс / Чёрный орех / Чёрная кожа / Угольная ткань)
    7441566: 2,  # Серебро (Сильверит / Серебристый ясень / Серебряная кожа/ткань)
    10840320: 3,  # Золото (Золото / Золотистый бук / Золотая кожа/ткань)
}


@lru_cache(maxsize=1)
def _get_existing_png_stems() -> dict[str, str]:
    """Кэширует словарь {stem_lower: stem} всех PNG-иконок в web/static/img/."""
    if not STATIC_IMG_DIR.exists():
        return {}
    return {p.stem.lower(): p.stem for p in STATIC_IMG_DIR.glob("*.png")}


BASE_ID_TO_ICON_STEM: dict[int, str] = {
    1000: "ico_1h_sword",
    1001: "ico_2h_sword",
    1100: "ico_dagger",
    1101: "ico_longbow",
    1102: "ico_crossbow",
    1200: "ico_staff",
    2000: "ico_armor_medium",
    2100: "ico_helm_medium",
    2200: "ico_gloves_medium",
    2300: "ico_boots_med",
    2400: "ico_shield",
    2500: "ico_armor_medium",
    3000: "ico_amulet",
    3100: "ico_ring",
    3200: "ico_belt",
}


def _resolve_existing_icon(
        raw_icon: str,
        slot: str = "main_hand",
        guicolor: int = 0,
        is_unique: bool = False,
        base_item_id: int = 0,
) -> str:
    """Подбирает иконку _0.._5 из web/static/img/ по типу предмета, guicolor материала или редкости."""
    clean = (raw_icon.rsplit(".", 1)[0] if "." in raw_icon else raw_icon).strip()
    slot_stems = {
        "main_hand": "ico_1h_sword",
        "off_hand": "ico_shield",
        "armor": "ico_armor_medium",
        "helm": "ico_helm_medium",
        "gloves": "ico_gloves_medium",
        "boots": "ico_boots_med",
        "belt": "ico_belt",
        "amulet": "ico_amulet",
        "ring_1": "ico_ring",
        "ring_2": "ico_ring",
    }

    if is_unique:
        suffix = 4
    elif guicolor in GUICOLOR_TO_ICON_SUFFIX:
        suffix = GUICOLOR_TO_ICON_SUFFIX[guicolor]
    else:
        suffix = 5

    default_stem = BASE_ID_TO_ICON_STEM.get(base_item_id) or slot_stems.get(slot, "ico_1h_sword")

    if not clean:
        stem = default_stem
    else:
        normalized = clean.replace("ico_chest_", "ico_armor_")
        stem = (
            normalized[:-2]
            if len(normalized) > 2 and normalized[-2] == "_" and normalized[-1].isdigit()
            else normalized
        )

    candidates = [
        f"{stem}_{suffix}",
        f"{default_stem}_{suffix}",
        f"{stem}_2",
        f"{default_stem}_2",
        f"{stem}_1",
        f"{default_stem}_1",
        f"{stem}_5",
        f"{default_stem}_5",
        f"{stem}_0",
        f"{default_stem}_0",
    ]
    existing_lower = _get_existing_png_stems()
    for cand in candidates:
        if cand.lower() in existing_lower:
            return existing_lower[cand.lower()]
    if stem.lower().startswith("prty_"):
        for low_name, real_stem in existing_lower.items():
            if low_name.startswith(stem.lower()):
                return real_stem

    return f"{default_stem}_2"


def _load_gda_table(stem: str) -> pd.DataFrame | None:
    """Читает .gda напрямую (или .xlsx/.csv как запасной вариант) из data/gda/items/."""
    if not ITEMS_GDA_DIR.exists():
        return None
    gda_path = ITEMS_GDA_DIR / f"{stem}.gda"
    if gda_path.exists():
        return read_gda_to_dataframe(gda_path)
    for ext in (".xlsx", ".xls", ".csv"):
        candidate = ITEMS_GDA_DIR / f"{stem}{ext}"
        if not candidate.exists():
            continue
        raw_df = pd.read_csv(candidate) if ext == ".csv" else pd.read_excel(candidate)
        if len(raw_df) > 0 and str(raw_df.iloc[0, 0]).strip().lower() in ("int", "string"):
            raw_df = raw_df.iloc[1:].reset_index(drop=True)
        return raw_df
    return None


def _slot_from_equippable_bits(bits: int, base_id: int) -> str:
    """Определяет слот куклы по маске EquippableSlots из itm_base.gda."""
    if base_id == 2400 or (bits & 2 and base_id >= 2000):
        return "off_hand"
    if bits & 1 or bits & 3:
        return "main_hand"
    if bits & 16 or bits & 1048576:
        return "armor"
    if bits & 32:
        return "helm"
    if bits & 64:
        return "boots"
    if bits & 128:
        return "gloves"
    if bits & 1536:
        return "ring_1"
    if bits & 2048:
        return "amulet"
    if bits & 4096:
        return "belt"
    return "main_hand"


@lru_cache(maxsize=1)
def load_item_tables() -> (
        tuple[
            dict[int, dict[str, Any]],
            dict[int, dict[str, Any]],
            dict[int, dict[str, Any]],
        ]
):
    """Загружает и кэширует itm_base.gda, item_materials.gda и item_properties.gda."""
    base_map: dict[int, dict[str, Any]] = {}
    mat_map: dict[int, dict[str, Any]] = {}
    prop_map: dict[int, dict[str, Any]] = {}

    df_base = _load_gda_table("itm_base")
    if df_base is not None:
        for _, row in df_base.iterrows():
            rid = int(float(row.get("ID") or 0))
            if rid <= 0:
                continue
            eq_bits = int(float(row.get("EquippableSlots") or 0))
            base_map[rid] = {
                "label": str(row.get("Label") or "").strip(),
                "namestrref": int(float(row.get("namestrref") or 0)),
                "icon": str(row.get("DefaultIcon") or "").strip(),
                "slot": _slot_from_equippable_bits(eq_bits, rid),
                "powerscale": float(row.get("powerscale") or 1.0),
                "speed": float(row.get("$2F6F585B") or 1.0),
            }

    df_mat = _load_gda_table("item_materials")
    if df_mat is not None:
        for _, row in df_mat.iterrows():
            rid = int(float(row.get("ID") or 0))
            if rid <= 0:
                continue
            rgb_int = int(float(row.get("guicolor") or 0))
            hex_color = f"#{rgb_int & 0xFFFFFF:06x}" if rgb_int > 0 else "#c94a38"
            mat_map[rid] = {
                "label": str(row.get("Label") or "").strip(),
                "namestrref": int(float(row.get("namestrref") or 0)),
                "guicolor": rgb_int,
                "color": hex_color,
            }

    df_prop = _load_gda_table("item_properties")
    if df_prop is not None:
        for _, row in df_prop.iterrows():
            rid = int(float(row.get("ID") or 0))
            if rid <= 0:
                continue
            prop_map[rid] = {
                "label": str(row.get("Label") or "").strip(),
                "namestrref": int(float(row.get("namestrref") or 0)),
                "type": int(float(row.get("Type") or 0)),
                "effect": int(float(row.get("effect") or 0)),
                "int0": int(float(row.get("Int0") or 0)),
                "float0": float(row.get("Float0") or 0.0),
                "float1": float(row.get("Float1") or 0.0),
                "scaling": int(float(row.get("ScalingVector") or 0)),
            }

    return base_map, mat_map, prop_map

# Официальная таблица PropertyData(LVL) из property_data.gda:
# ключ = уровень предмета, значение = (Armor, Resistance, Attack, Defense)
PROPERTY_DATA_BY_LEVEL: dict[int, tuple[int, int, int, int]] = {
    1: (90, 90, 60, 60),
    2: (98, 98, 64, 64),
    3: (107, 107, 68, 68),
    4: (116, 116, 73, 73),
    5: (126, 126, 78, 78),
    6: (137, 137, 83, 83),
    7: (149, 149, 89, 89),
    8: (162, 162, 95, 95),
    9: (177, 177, 102, 102),
    10: (193, 193, 109, 109),
    11: (211, 211, 117, 117),
    12: (230, 230, 125, 125),
    13: (251, 251, 134, 134),
    14: (274, 274, 143, 143),
    15: (299, 299, 153, 153),
    16: (326, 326, 164, 164),
    17: (356, 356, 176, 176),
    18: (389, 389, 189, 189),
    19: (425, 425, 203, 203),
    20: (464, 464, 218, 218),
    21: (507, 507, 234, 234),
    22: (554, 554, 251, 251),
    23: (605, 605, 269, 269),
    24: (661, 661, 289, 289),
    25: (722, 722, 310, 310),
    26: (789, 789, 333, 333),
    27: (862, 862, 357, 357),
    28: (942, 942, 383, 383),
    29: (1029, 1029, 411, 411),
    30: (1124, 1124, 441, 441),
}

def resolve_uti_presentation(parsed: dict[str, Any]) -> dict[str, Any]:
    """Расшифровывает BaseItem, Material и PropertiesList .uti по таблицам .gda и TLK."""
    base_map, mat_map, prop_map = load_item_tables()
    tlk = load_tlk_strings()

    scalable_props: list[dict[str, Any]] = []
    base_item_id = int(parsed.get("base_item") or 0)
    material_id = int(parsed.get("material") or 0)
    raw_item_level = int(parsed.get("item_level") if parsed.get("item_level") is not None else parsed.get("level") or 0)
    is_unique = bool(int(parsed.get("unique") or 0))
    prop_ids_all = {int(p.get("property_id") or 0) for p in (parsed.get("properties") or [])}
    is_scalable = (9115 in prop_ids_all) and (base_item_id not in (4000, 4100))

    effective_level = max(1, raw_item_level)
    level_req = max(1, int(parsed.get("level_req") or 1))
    slot_hint = str(parsed.get("slot_hint") or "").strip()

    if base_item_id <= 0:
        prop_ids_set = {int(p.get("property_id") or 0) for p in (parsed.get("properties") or [])}
        if 5400 in prop_ids_set or 3002 in prop_ids_set:
            base_item_id = 1200  # Посох
        elif 5100 in prop_ids_set or 3000 in prop_ids_set:
            base_item_id = 1001  # Двуручное оружие
        elif 5200 in prop_ids_set or 3001 in prop_ids_set:
            base_item_id = 1100  # Кинжал
        elif 5300 in prop_ids_set or 3004 in prop_ids_set:
            base_item_id = 1101  # Лук
        elif 5000 in prop_ids_set:
            base_item_id = 1000  # Одноручное оружие
        elif 5600 in prop_ids_set or slot_hint == "amulet":
            base_item_id = 3000  # Амулет
        elif 5610 in prop_ids_set or slot_hint in ("ring_1", "ring_2"):
            base_item_id = 3100  # Кольцо
        elif 5620 in prop_ids_set or slot_hint == "belt":
            base_item_id = 3200  # Пояс
        elif slot_hint == "off_hand":
            base_item_id = 2400  # Щит
        elif slot_hint == "helm":
            base_item_id = 2100  # Шлем
        elif slot_hint == "gloves":
            base_item_id = 2200  # Перчатки
        elif slot_hint == "boots":
            base_item_id = 2300  # Сапоги
        elif any(p in prop_ids_set for p in (5500, 5501, 5502)) or slot_hint == "armor":
            base_item_id = 2000  # Доспех

    base_info = base_map.get(base_item_id) or {}
    mat_info = mat_map.get(material_id) or {}

    base_type_name = tlk.get(int(base_info.get("namestrref") or 0), "") or str(
        base_info.get("label") or f"BaseItem #{base_item_id}"
    )
    material_name = tlk.get(int(mat_info.get("namestrref") or 0), "") or str(
        mat_info.get("label") or (f"Material #{material_id}" if material_id else "")
    )
    material_color = str(mat_info.get("color") or "#c94a38")
    slot = slot_hint or str(base_info.get("slot") or "main_hand")
    if slot == "ring_2":
        slot = "ring_1"

    if parsed.get("host_powerscale") is not None:
        powerscale = float(parsed["host_powerscale"])
    else:
        powerscale = float(base_info.get("powerscale") or 1.0)
        if base_item_id == 3000 and powerscale >= 1.0:
            powerscale = 0.4
        elif base_item_id in (3100, 3200) and powerscale >= 1.0:
            powerscale = 0.3

    guicolor_int = int(mat_info.get("guicolor") or 0)
    raw_icon = str(parsed.get("icon") or "").strip() or str(base_info.get("icon") or "")
    icon = _resolve_existing_icon(
        raw_icon,
        slot=slot,
        guicolor=guicolor_int,
        is_unique=is_unique,
        base_item_id=base_item_id,
    )

    stat_bonuses: dict[str, float] = {}
    display_lines: list[str] = []

    base_speed = float(base_info.get("speed") or 1.0)
    p_arm, p_res, p_atk, p_def = PROPERTY_DATA_BY_LEVEL.get(
        min(30, max(1, effective_level)), PROPERTY_DATA_BY_LEVEL[1]
    )

    if slot == "main_hand" and base_item_id in (1000, 1001, 1100, 1101, 1102, 1200):
        weapon_curves: dict[int, tuple[float, float, float, float]] = {
            1000: (1.243, 1.342, 2.338, 2.523),  # Одноручное
            1001: (1.429, 1.543, 2.343, 2.530),  # Двуручное
            1100: (1.557, 1.682, 2.881, 3.111),  # Кинжал
            1101: (4.983, 5.381, 4.684, 5.059),  # Лук
            1102: (4.983, 5.381, 4.684, 5.059),  # Арбалет
            1200: (1.714, 1.851, 2.331, 2.518),  # Посох
        }
        b_dmg, l_dmg, b_dps, l_dps = weapon_curves[base_item_id]
        dmg_val = max(1, round(b_dmg + l_dmg * effective_level))
        dps_val = max(1, round(b_dps + l_dps * effective_level))
        elem_label = "дух" if base_item_id == 1200 else "физический"
        display_lines.append(f"{dmg_val} урона ({elem_label}) ({dps_val} в сек.)")

    if slot in ("armor", "helm", "gloves", "boots", "off_hand") and base_item_id in (2000, 2100, 2200, 2300, 2400):
        icon_low = icon.lower()
        if slot == "off_hand" or base_item_id == 2400:
            prop_scale = 0.5
        elif "heavy" in icon_low:
            prop_scale = 0.5
        elif "medium" in icon_low:
            prop_scale = 0.4625
        else:
            prop_scale = 0.425
        armor_val = max(1, round(p_arm * prop_scale * powerscale))
        stat_bonuses["Armor_Scaled"] = round(stat_bonuses.get("Armor_Scaled", 0.0) + armor_val, 2)
        display_lines.append(f"{armor_val} ед. брони")

    def _make_req_line(tpl: str, pwr: float) -> str:
        req_scale = 1.1 if (is_unique or powerscale > 1.05 or material_id > 0) else 1.0
        low_tpl = tpl.lower()
        if slot in ("armor", "helm", "gloves", "boots"):
            if any(w in low_tpl for w in ("телослож", "воли", "constitution", "willpower")):
                req_val = round((10.0 + 0.25 * effective_level) * req_scale)
            else:
                req_val = round((10.0 + 0.75 * effective_level) * req_scale)
        else:
            req_val = round((10.0 + effective_level) * req_scale * 1.1)
        return _format_property_line(float(req_val), tpl, power=pwr)

    for prop in parsed.get("properties") or []:
        pid = int(prop.get("property_id") or 0)
        power = float(prop.get("power") or 1.0)
        pmeta = prop_map.get(pid)
        if not pmeta:
            display_lines.append(f"PropertyID: {pid} (×{power:g})")
            continue

        sref = int(pmeta["namestrref"])
        ptype = int(pmeta["type"])
        effect_id = int(pmeta["effect"])
        int0 = int(pmeta["int0"])
        float0 = float(pmeta["float0"])
        float1 = float(pmeta["float1"])
        scaling_vec = int(pmeta["scaling"])

        tlk_template = tlk.get(sref, "").strip()
        if "(Base Item)" in tlk_template or "(Base Item)" in str(pmeta["label"]):
            continue

        skey_preview = DA2_SAVE_STAT_INDEX_MAP.get(int0, "") if effect_id == 104 else ""

        wiki_other_curves: dict[str, tuple[float, float]] = {
            "Strength": (1.0, 0.1),
            "Dexterity": (1.0, 0.1),
            "Magic": (1.0, 0.1),
            "Cunning": (1.0, 0.1),
            "Willpower": (1.0, 0.1),
            "Constitution": (1.0, 0.1),
            "Critical_Hit_Chance_Bonus": (4.0, 0.1),
            "Damage_Critical_Bonus_Factor": (10.0, 0.25),
            "Damage_Physical_Bonus_Factor": (8.0, 0.1),
            "Damage_Ability_Bonus_Factor": (8.0, 0.1),
            "Damage_Fire_Bonus_Factor": (10.0, 0.25),
            "Damage_Cold_Bonus_Factor": (10.0, 0.25),
            "Damage_Electricity_Bonus_Factor": (10.0, 0.25),
            "Damage_Nature_Bonus_Factor": (10.0, 0.25),
            "Damage_Spirit_Bonus_Factor": (10.0, 0.25),
            "Animation_Speed_Modifier": (4.0, 0.05),
            "Damage_Resistance": (5.0, 0.25),
            "Magic_Resistance": (5.0, 0.25),
            "Force_Resistance": (8.0, 0.25),
            "Threat_Modifier": (15.0, 0.25),
        }

        if int0 == -1000:
            raw_val = float(round((1.0 + 0.025 * effective_level) * powerscale * power))
        elif scaling_vec and skey_preview in ("Defense_Absolute", "Defense_Scaled"):
            raw_val = float(round(p_def * 0.25 * powerscale * power))
        elif scaling_vec and skey_preview in ("Attack_Absolute", "Attack_Scaled"):
            raw_val = float(round(p_atk * 0.5 * powerscale * power))
        elif scaling_vec and skey_preview.endswith("_Resistance_Scaled"):
            raw_val = float(round(p_res * powerscale * power))
        elif scaling_vec and skey_preview in ("Health", "Mana"):
            raw_val = float(round((2.0 + 2.0 * effective_level) * powerscale * power))
        elif skey_preview.startswith(("Health_Regeneration", "Mana_Regeneration")):
            base_regen = float1 if float1 > 0 else 5.0
            raw_val = float(round(base_regen * powerscale * power))
        elif scaling_vec and skey_preview in wiki_other_curves:
            b_val, l_val = wiki_other_curves[skey_preview]
            raw_val = float(round((b_val + l_val * effective_level) * powerscale * power))
        elif scaling_vec and "к урону от" in tlk_template.lower() and "%" not in tlk_template:
            weapon_base_dmg = (
                1.714 + 1.851 * effective_level
                if base_item_id == 1200
                else (1.429 + 1.543 * effective_level)
            )
            raw_val = float(round(weapon_base_dmg * 0.2 * powerscale * power))
        elif scaling_vec and tlk_template.lower().endswith("урона") and "%" in tlk_template:
            raw_val = float(round((8.0 + 0.1 * effective_level) * powerscale * power))
        else:
            raw_val = (float1 + effective_level * float0 * powerscale * power) if scaling_vec else float1
        val = round(raw_val, 2)

        stat_key_for_scale = ""
        if effect_id == 104 and ptype in (1, 5):
            if int0 == -1000:
                stat_key_for_scale = "ALL_ATTRIBUTES"
            elif int0 in DA2_SAVE_STAT_INDEX_MAP:
                stat_key_for_scale = DA2_SAVE_STAT_INDEX_MAP[int0]

        is_req_prop = bool(
            tlk_template
            and ("требование:" in tlk_template.lower() or "requires" in tlk_template.lower())
        )
        scalable_props.append(
            {
                "tlk_template": tlk_template,
                "label": str(pmeta["label"]),
                "stat_key": stat_key_for_scale,
                "int0": int0,
                "float0": float0,
                "float1": float1,
                "power": power,
                "scaling": scaling_vec,
                "is_req": is_req_prop,
            }
        )

        if is_req_prop:
            display_lines.append(_make_req_line(tlk_template, power))
        elif ptype in (1, 5) and effect_id == 104:
            if int0 == -1000:
                for attr in (
                        "Strength",
                        "Dexterity",
                        "Magic",
                        "Cunning",
                        "Willpower",
                        "Constitution",
                ):
                    stat_bonuses[attr] = round(stat_bonuses.get(attr, 0.0) + val, 2)
                display_lines.append(
                    _format_property_line(val, tlk_template, "ALL_ATTRIBUTES", str(pmeta["label"]), power=power)
                )
            elif int0 in DA2_SAVE_STAT_INDEX_MAP:
                skey = DA2_SAVE_STAT_INDEX_MAP[int0]
                stat_bonuses[skey] = round(stat_bonuses.get(skey, 0.0) + val, 2)
                display_lines.append(
                    _format_property_line(val, tlk_template, skey, str(pmeta["label"]), power=power)
                )
            else:
                display_lines.append(
                    _format_property_line(val, tlk_template, power=power) if tlk_template else str(pmeta["label"])
                )
        else:
            display_lines.append(
                _format_property_line(val, tlk_template, "", str(pmeta["label"]), power=power)
                if tlk_template
                else str(pmeta["label"])
            )

    if base_item_id == 1200 and display_lines:
        elem_words = ("огонь", "холод", "электричество", "силы природы", "дух")
        detected_elem = ""
        cleaned_lines: list[str] = []
        for ln in display_lines:
            low = ln.strip().lower()
            if low in elem_words:
                detected_elem = low
                continue
            cleaned_lines.append(ln)
        if detected_elem and cleaned_lines and "(дух)" in cleaned_lines[0]:
            cleaned_lines[0] = cleaned_lines[0].replace("(дух)", f"({detected_elem})")
        display_lines = cleaned_lines

    return {
        "slot": slot,
        "icon": icon,
        "base_type_name": base_type_name,
        "material_name": material_name,
        "material_color": material_color,
        "item_level": effective_level,
        "level_req": level_req,
        "is_scalable": is_scalable,
        "stat_bonuses": stat_bonuses,
        "display_lines": display_lines,
        "powerscale": powerscale,
        "base_speed": base_speed,
        "base_item_id": base_item_id,
        "is_unique": is_unique,
        "scalable_props": scalable_props,
    }


UTI_SERVER_DIR = Path(__file__).resolve().parents[1] / "data" / "uti"
_UTI_SYNC_STATE: dict[int, tuple[int, float]] = {}
_UTI_SYNC_IN_PROGRESS: set[int] = set()
_UTI_SYNC_LOCK = threading.Lock()


def _run_uti_sync_for_user(
        session: Any, user_id: int, uti_files: list[Path], sig: tuple[int, float]
) -> int:
    """Выполняет пакетную синхронизацию .uti файлов в БД пользователя."""
    from sqlalchemy import select

    from infrastructure.models import EquipmentItemModel

    def _clean_str(val: Any, max_len: int = 250) -> str:
        return str(val or "").replace("\x00", "").strip()[:max_len]

    existing_by_tag = {
        row.item_tag: row
        for row in session.scalars(
            select(EquipmentItemModel).where(EquipmentItemModel.user_id == user_id)
        ).all()
        if row.item_tag
    }
    tlk = load_tlk_strings()
    changed_count = 0

    for fpath in uti_files:
        try:
            parsed = parse_uti_item(fpath.read_bytes())
        except Exception:
            continue

        tag_val = _clean_str(parsed.get("tag") or parsed.get("resref") or fpath.stem, 120)
        if not tag_val:
            continue

        resolved = resolve_uti_presentation(parsed)
        parsed["tag"] = _clean_str(parsed.get("tag"), 120)
        parsed["resref"] = _clean_str(parsed.get("resref"), 120)
        parsed["base_type_name"] = _clean_str(resolved["base_type_name"], 120)
        parsed["material_name"] = _clean_str(resolved["material_name"], 120)
        parsed["material_color"] = _clean_str(resolved["material_color"], 32)
        parsed["item_level"] = int(resolved["item_level"])
        parsed["level_req"] = int(resolved["level_req"])
        parsed["is_scalable"] = bool(resolved["is_scalable"])
        parsed["powerscale"] = float(resolved["powerscale"])
        parsed["base_speed"] = float(resolved["base_speed"])
        parsed["base_item_id"] = int(resolved["base_item_id"])
        parsed["is_unique"] = bool(resolved["is_unique"])
        parsed["scalable_props"] = resolved["scalable_props"]
        parsed["display_lines"] = [_clean_str(x, 250) for x in resolved["display_lines"]]
        parsed["name"] = _clean_str(parsed.get("name"), 250)
        parsed["description"] = str(parsed.get("description") or "").replace("\x00", "").strip()

        name_strref = int(parsed.get("name_strref") or 0)
        desc_strref = int(parsed.get("desc_strref") or 0)
        item_name = _clean_str(
            parsed["name"] or tlk.get(name_strref, "") or tag_val or parsed["base_type_name"],
            250,
        )
        item_desc = (
            str(parsed["description"] or tlk.get(desc_strref, "") or "").replace("\x00", "").strip()
        )
        item_slot = _clean_str(resolved["slot"], 32)
        item_type = _clean_str(resolved["base_type_name"], 64)
        item_icon = _clean_str(resolved["icon"], 120)
        item_level_req = int(resolved["level_req"])

        existing_row = existing_by_tag.get(tag_val)
        if existing_row is not None:
            old_raw = existing_row.raw_fields or {}
            if (
                    existing_row.icon != item_icon
                    or existing_row.name != item_name
                    or existing_row.description != item_desc
                    or existing_row.level_req != item_level_req
                    or existing_row.stats != resolved["stat_bonuses"]
                    or old_raw.get("item_level") != parsed["item_level"]
                    or old_raw.get("display_lines") != parsed["display_lines"]
                    or old_raw.get("scalable_props") != parsed["scalable_props"]
            ):
                existing_row.name = item_name
                existing_row.slot = item_slot
                existing_row.item_type = item_type
                existing_row.level_req = item_level_req
                existing_row.icon = item_icon
                existing_row.description = item_desc
                existing_row.stats = resolved["stat_bonuses"]
                existing_row.raw_fields = parsed
                changed_count += 1
            continue

        new_item = EquipmentItemModel(
            user_id=user_id,
            item_tag=tag_val,
            name=item_name,
            slot=item_slot,
            item_type=item_type,
            class_restriction="all",
            level_req=item_level_req,
            icon=item_icon,
            description=item_desc,
            stats=resolved["stat_bonuses"],
            raw_fields=parsed,
        )
        session.add(new_item)
        existing_by_tag[tag_val] = new_item
        changed_count += 1

    if changed_count > 0:
        session.commit()
    _UTI_SYNC_STATE[user_id] = sig
    return changed_count


def _uti_sync_background_worker(
        user_id: int, uti_files: list[Path], sig: tuple[int, float]
) -> None:
    """Фоновый воркер загрузки больших каталогов .uti без блокировки страницы /gear."""
    from infrastructure.db import SessionLocal

    try:
        with SessionLocal() as bg_session:
            _run_uti_sync_for_user(bg_session, user_id, uti_files, sig)
    finally:
        with _UTI_SYNC_LOCK:
            _UTI_SYNC_IN_PROGRESS.discard(user_id)


def sync_user_items_from_server(session: Any, user_id: int) -> int:
    """Синхронизирует предметы из data/uti/ (синхронно для <=50 файлов, в фоне для >50)."""
    if not UTI_SERVER_DIR.exists():
        return 0

    uti_files = sorted(list(UTI_SERVER_DIR.rglob("*.uti")) + list(UTI_SERVER_DIR.rglob("*.xml")))
    if not uti_files:
        return 0

    max_mtime = max(p.stat().st_mtime for p in uti_files)
    sig = (len(uti_files), max_mtime)
    if _UTI_SYNC_STATE.get(user_id) == sig:
        return 0

    if len(uti_files) <= 50:
        return _run_uti_sync_for_user(session, user_id, uti_files, sig)

    with _UTI_SYNC_LOCK:
        if user_id in _UTI_SYNC_IN_PROGRESS:
            return 0
        _UTI_SYNC_IN_PROGRESS.add(user_id)

    worker = threading.Thread(
        target=_uti_sync_background_worker,
        args=(user_id, uti_files, sig),
        daemon=True,
    )
    worker.start()
    return 0


STAT_KEY_TO_RU: dict[str, tuple[str, bool]] = {
    "Strength": ("к силе", False),
    "Dexterity": ("к ловкости", False),
    "Magic": ("к магии", False),
    "Cunning": ("к хитрости", False),
    "Willpower": ("к силе воли", False),
    "Constitution": ("к телосложению", False),
    "Health": ("к здоровью", False),
    "Mana": ("к мане / выносливости", False),
    "Attack_Absolute": ("к атаке", False),
    "Defense_Absolute": ("к защите", False),
    "Armor_Scaled": ("к броне", False),
    "Critical_Hit_Chance_Bonus": ("шанса критического удара", True),
    "Damage_Critical_Bonus_Factor": ("критического урона", True),
    "Animation_Speed_Modifier": ("скорости атаки", True),
    "Damage_Physical_Bonus_Factor": ("физического урона", True),
    "Damage_Ability_Bonus_Factor": ("урона от способностей", True),
    "Damage_Resistance": ("сопротивления урону", True),
    "Magic_Resistance": ("сопротивления магии", True),
    "Force_Resistance": ("устойчивости к отбрасыванию", False),
    "Fire_Resistance_Scaled": ("сопротивления огню", False),
    "Cold_Resistance_Scaled": ("сопротивления холоду", False),
    "Electricity_Resistance_Scaled": ("сопротивления электричеству", False),
    "Nature_Resistance_Scaled": ("сопротивления силам природы", False),
    "Spirit_Resistance_Scaled": ("сопротивления магии духа", False),
    "Damage_Fire_Bonus_Factor": ("урона от огня", True),
    "Damage_Cold_Bonus_Factor": ("урона от холода", True),
    "Damage_Electricity_Bonus_Factor": ("урона от электричества", True),
    "Damage_Nature_Bonus_Factor": ("урона от сил природы", True),
    "Damage_Spirit_Bonus_Factor": ("урона от магии духа", True),
    "Health_Regeneration": ("восстановления здоровья", False),
    "Mana_Regeneration": ("восстановления маны / выносливости", False),
    "Threat_Modifier": ("уровня угрозы", True),
    "Money_Drop_Bonus": ("находимого золота", True),
    "XP_Bonus": ("получаемого опыта", True),
    "Defense_Scaled": ("к защите", False),
    "Attack_Scaled": ("к атаке", False),
    "Health_Regeneration_Combat": ("к восстановлению здоровья в бою", False),
    "Health_Regeneration_Out_Of_Combat": ("к восстановлению здоровья вне боя", False),
    "Mana_Regeneration_Combat": ("к восстановлению маны / выносливости в бою", False),
    "Mana_Regeneration_Out_Of_Combat": ("к восстановлению маны / выносливости вне боя", False),
}


def _format_property_line(
        val: float,
        tlk_template: str,
        stat_key: str = "",
        fallback_label: str = "",
        power: float = 1.0,
) -> str:
    """Форматирует строку свойства предмета из TLK-шаблона (namestrref) или русского словаря статов."""
    val_str = f"{abs(val):g}"
    pow_str = f"{abs(power):g}"
    sign = "+" if val >= 0 else "-"

    if tlk_template:
        tpl = tlk_template.strip()
        if tpl.lower().startswith(("требование:", "ограничение:", "requires", "restriction")):
            for placeholder in ("<powervalue/>", "<PowerValue/>", "<Value>", "<value>", "#Value#", "%d", "%s"):
                tpl = tpl.replace(placeholder, val_str)
            return tpl

        if "<powervalue/>" in tpl.lower() and "<powervaluex100/>" in tpl.lower():
            tpl = (
                tpl.replace("<powervalue/>", pow_str)
                .replace("<PowerValue/>", pow_str)
                .replace("<powervaluex100/>", val_str)
                .replace("<PowerValuex100/>", val_str)
            )
            return tpl

        for placeholder in (
                "<powervalue/>",
                "<PowerValue/>",
                "<powervaluex100/>",
                "<PowerValuex100/>",
                "<Value>",
                "<value>",
                "#Value#",
                "#value#",
                "%d",
                "%s",
                "%f",
        ):
            if placeholder in tpl:
                return tpl.replace(placeholder, val_str)
        if abs(val) < 1e-9 or tpl.startswith(("+", "-")):
            return tpl
        return f"{sign}{val_str} {tpl}"

    if stat_key == "ALL_ATTRIBUTES":
        return f"{sign}{val_str} ко всем характеристикам"
    if stat_key in STAT_KEY_TO_RU:
        ru_name, is_pct = STAT_KEY_TO_RU[stat_key]
        pct = "%" if is_pct else ""
        return f"{sign}{val_str}{pct} {ru_name}"

    return f"{sign}{val_str} {fallback_label}" if fallback_label else f"{sign}{val_str}"
