"""Доменная логика расчёта характеристик снаряжения и скейлинга предметов Dragon Age II."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from domain.i18n import get_translator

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

WEAPON_SCALING_CURVES: dict[int, tuple[float, float, float, float]] = {
    1000: (1.243, 1.342, 2.338, 2.523),  # Одноручное
    1001: (1.429, 1.543, 2.343, 2.530),  # Двуручное
    1100: (1.557, 1.682, 2.881, 3.111),  # Кинжал
    1101: (4.983, 5.381, 4.684, 5.059),  # Лук
    1102: (4.983, 5.381, 4.684, 5.059),  # Арбалет
    1200: (1.714, 1.851, 2.331, 2.518),  # Посох
}

STAT_SCALING_CURVES: dict[str, tuple[float, float]] = {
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

PRIMARY_ATTRIBUTES: tuple[str, ...] = (
    "Strength",
    "Dexterity",
    "Magic",
    "Cunning",
    "Willpower",
    "Constitution",
)


@dataclass(frozen=True)
class ScaledItemEvaluation:
    """Результат расчёта характеристик предмета для конкретного уровня."""

    effective_level: int
    stat_bonuses: dict[str, float] = field(default_factory=dict)
    display_lines: list[str] = field(default_factory=list)


def get_property_data_row(level: int) -> tuple[int, int, int, int]:
    """Возвращает (Armor, Resistance, Attack, Defense) из таблицы property_data.gda."""
    clamped = min(30, max(1, int(level)))
    return PROPERTY_DATA_BY_LEVEL[clamped]


def compute_property_magnitude(
    *,
    effective_level: int,
    powerscale: float,
    power: float,
    scaling_vec: int,
    int0: int,
    float0: float,
    float1: float,
    stat_key: str = "",
    tlk_template: str = "",
    base_item_id: int = 0,
) -> float:
    """Вычисляет величину бонуса свойства предмета DA2 по уровню предмета."""
    lvl = max(1, int(effective_level))
    _, p_res, p_atk, p_def = get_property_data_row(lvl)

    if int0 == -1000:
        raw_val = float(round((1.0 + 0.025 * lvl) * powerscale * power))
    elif scaling_vec and stat_key in ("Defense_Absolute", "Defense_Scaled"):
        raw_val = float(round(p_def * 0.25 * powerscale * power))
    elif scaling_vec and stat_key in ("Attack_Absolute", "Attack_Scaled"):
        raw_val = float(round(p_atk * 0.5 * powerscale * power))
    elif scaling_vec and stat_key.endswith("_Resistance_Scaled"):
        rune_mult = 2.0 if int(base_item_id) in (4000, 4100) else 1.0
        raw_val = float(round(p_res * rune_mult * powerscale * power))
    elif scaling_vec and stat_key in ("Health", "Mana"):
        raw_val = float(round((2.0 + 2.0 * lvl) * powerscale * power))
    elif stat_key.startswith(("Health_Regeneration", "Mana_Regeneration")):
        base_regen = float1 if float1 > 0 else 5.0
        raw_val = float(round(base_regen * powerscale * power))
    elif scaling_vec and stat_key in STAT_SCALING_CURVES:
        b_val, l_val = STAT_SCALING_CURVES[stat_key]
        raw_val = float(round((b_val + l_val * lvl) * powerscale * power))
    elif (
        scaling_vec
        and ("к урону от" in tlk_template.lower() or tlk_template.lower().endswith(" damage"))
        and "%" not in tlk_template
    ):
        weapon_base_dmg = 1.714 + 1.851 * lvl if base_item_id == 1200 else (1.429 + 1.543 * lvl)
        raw_val = float(round(weapon_base_dmg * 0.2 * powerscale * power))
    elif (
        scaling_vec
        and (tlk_template.lower().endswith("урона") or tlk_template.lower().endswith("damage"))
        and "%" in tlk_template
    ):
        raw_val = float(round((8.0 + 0.1 * lvl) * powerscale * power))
    else:
        raw_val = (float1 + lvl * float0 * powerscale * power) if scaling_vec else float1

    return round(raw_val, 2)


def calculate_character_stats(
    base_attributes: dict[str, Any],
    equipped_items: list[dict[str, Any]],
    learned_ability_ids: list[int],
    passive_bonuses: dict[int, dict[str, float]],
    hero_level: int = 1,
) -> dict[str, float]:
    """Суммирует базовые характеристики, пассивные умения и надетые предметы."""
    totals: dict[str, float] = {}

    for k, entry in (base_attributes or {}).items():
        if isinstance(entry, dict):
            totals[k] = float(entry.get("base") or 0.0)
        else:
            totals[k] = float(entry or 0.0)

    for ab_id in learned_ability_ids or []:
        for sk, val in (passive_bonuses.get(int(ab_id)) or {}).items():
            totals[sk] = totals.get(sk, 0.0) + float(val or 0.0)

    for item in equipped_items or []:
        stats_map = item.get("stats") or {}
        for sk, val in stats_map.items():
            totals[sk] = totals.get(sk, 0.0) + float(val or 0.0)

    return {k: round(v, 2) for k, v in totals.items()}


ARMOR_BASE_IDS: frozenset[int] = frozenset({2000, 2100, 2200, 2300, 2400})
ARMOR_SLOTS: frozenset[str] = frozenset({"armor", "helm", "gloves", "boots", "off_hand"})


def compute_weapon_damage_dps(
    base_item_id: int, effective_level: int, lang: str = "ru"
) -> tuple[int, int, str] | None:
    """Возвращает (урон, урон_в_сек, стихия) для оружия по BaseItem и уровню предмета."""
    curve = WEAPON_SCALING_CURVES.get(int(base_item_id))
    if curve is None:
        return None
    tr = get_translator(lang)
    lvl = max(1, int(effective_level))
    b_dmg, l_dmg, b_dps, l_dps = curve
    dmg_val = max(1, round(b_dmg + l_dmg * lvl))
    dps_val = max(1, round(b_dps + l_dps * lvl))
    elem_label = tr["gear_elem_spirit"] if int(base_item_id) == 1200 else tr["gear_elem_phys"]
    return dmg_val, dps_val, elem_label


def compute_armor_rating(
    slot: str,
    base_item_id: int,
    effective_level: int,
    powerscale: float,
    icon_name: str = "",
) -> int | None:
    """Возвращает рейтинг брони для доспеха, шлема, перчаток, сапог или щита."""
    if slot not in ARMOR_SLOTS or int(base_item_id) not in ARMOR_BASE_IDS:
        return None
    p_arm, _, _, _ = get_property_data_row(effective_level)
    icon_low = icon_name.lower()
    if slot == "off_hand" or int(base_item_id) == 2400 or "heavy" in icon_low:
        prop_scale = 0.5
    elif "medium" in icon_low:
        prop_scale = 0.4625
    else:
        prop_scale = 0.425
    return max(1, round(p_arm * prop_scale * float(powerscale)))


def compute_requirement_value(
    slot: str,
    effective_level: int,
    tlk_template: str,
    is_unique: bool,
    powerscale: float,
    material_id: int,
) -> int:
    low = tlk_template.lower()
    if "уровен" in low or "level" in low:
        return int(effective_level)
    req_scale = 1.1 if is_unique else 1.05
    if slot == "main_hand":
        return int(round((10.0 + effective_level) * req_scale * 1.1))
    if any(
        w in low for w in ("телослож", "хитрост", "воли", "constitution", "cunning", "willpower")
    ):
        return int(round((10.0 + 0.25 * effective_level) * req_scale))
    return int(round((10.0 + 0.75 * effective_level) * req_scale))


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

STAT_KEY_TO_EN: dict[str, tuple[str, bool]] = {
    "Strength": ("to Strength", False),
    "Dexterity": ("to Dexterity", False),
    "Magic": ("to Magic", False),
    "Cunning": ("to Cunning", False),
    "Willpower": ("to Willpower", False),
    "Constitution": ("to Constitution", False),
    "Health": ("to Health", False),
    "Mana": ("to Mana / Stamina", False),
    "Attack_Absolute": ("to Attack", False),
    "Defense_Absolute": ("to Defense", False),
    "Armor_Scaled": ("to Armor", False),
    "Critical_Hit_Chance_Bonus": ("Critical Hit Chance", True),
    "Damage_Critical_Bonus_Factor": ("Critical Damage", True),
    "Animation_Speed_Modifier": ("Attack Speed", True),
    "Damage_Physical_Bonus_Factor": ("Physical Damage", True),
    "Damage_Ability_Bonus_Factor": ("Ability Damage", True),
    "Damage_Resistance": ("Damage Resistance", True),
    "Magic_Resistance": ("Magic Resistance", True),
    "Force_Resistance": ("Force Resistance", False),
    "Fire_Resistance_Scaled": ("Fire Resistance", False),
    "Cold_Resistance_Scaled": ("Cold Resistance", False),
    "Electricity_Resistance_Scaled": ("Electricity Resistance", False),
    "Nature_Resistance_Scaled": ("Nature Resistance", False),
    "Spirit_Resistance_Scaled": ("Spirit Resistance", False),
    "Damage_Fire_Bonus_Factor": ("Fire Damage", True),
    "Damage_Cold_Bonus_Factor": ("Cold Damage", True),
    "Damage_Electricity_Bonus_Factor": ("Electricity Damage", True),
    "Damage_Nature_Bonus_Factor": ("Nature Damage", True),
    "Damage_Spirit_Bonus_Factor": ("Spirit Damage", True),
    "Health_Regeneration": ("Health Regeneration", False),
    "Mana_Regeneration": ("Mana / Stamina Regeneration", False),
    "Threat_Modifier": ("Threat Generation", True),
    "Money_Drop_Bonus": ("Gold Found", True),
    "XP_Bonus": ("XP Gain", True),
    "Defense_Scaled": ("to Defense", False),
    "Attack_Scaled": ("to Attack", False),
    "Health_Regeneration_Combat": ("Combat Health Regeneration", False),
    "Health_Regeneration_Out_Of_Combat": ("Out-of-Combat Health Regeneration", False),
    "Mana_Regeneration_Combat": ("Combat Mana / Stamina Regeneration", False),
    "Mana_Regeneration_Out_Of_Combat": ("Out-of-Combat Mana / Stamina Regeneration", False),
}


def get_stat_key_map(lang: str = "ru") -> dict[str, tuple[str, bool]]:
    """Возвращает словарь переводов бонусных статов для 'ru' или 'en'."""
    return STAT_KEY_TO_EN if str(lang).strip().lower() == "en" else STAT_KEY_TO_RU
