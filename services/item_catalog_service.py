"""Нативный парсер таблиц предметов DA2 (itm_base.gda, item_materials.gda, item_properties.gda)."""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from domain.equipment import (
    PRIMARY_ATTRIBUTES,
    compute_armor_rating,
    compute_property_magnitude,
    compute_requirement_value,
    compute_weapon_damage_dps,
    get_stat_key_map,
)
from domain.i18n import get_translator
from infrastructure.bioware import (
    DA2_SAVE_STAT_INDEX_MAP,
    ErfArchive,
    build_erf,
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
    """Подбирает иконку _0.._5 из web/static/img/ по типу предмета,
    guicolor материала или редкости."""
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


def resolve_uti_presentation(parsed: dict[str, Any], lang: str = "ru") -> dict[str, Any]:
    """Расшифровывает BaseItem, Material и PropertiesList .uti по таблицам .gda и TLK."""
    norm_lang = "en" if str(lang).strip().lower() == "en" else "ru"
    base_map, mat_map, prop_map = load_item_tables()
    tlk = load_tlk_strings(norm_lang)

    scalable_props: list[dict[str, Any]] = []
    base_item_id = int(parsed.get("base_item") or 0)
    material_id = int(parsed.get("material") or 0)
    raw_lvl_val = parsed.get("item_level")
    if raw_lvl_val is None:
        raw_lvl_val = parsed.get("level")
    raw_item_level = int(raw_lvl_val or 0)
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

    tr = get_translator(norm_lang)

    damage_type_pids = {
        10000: "physical",
        10001: "fire",
        10002: "cold",
        10004: "electricity",
        10005: "nature",
        10006: "spirit",
    }
    staff_element_key = ""
    if base_item_id == 1200:
        for d_pid, d_elem in damage_type_pids.items():
            if d_pid in prop_ids_all:
                staff_element_key = d_elem
                break

    if slot == "main_hand":
        dmg_info = compute_weapon_damage_dps(base_item_id, effective_level, lang=norm_lang)
        if dmg_info is not None:
            dmg_val, dps_val, elem_label = dmg_info
            if base_item_id == 1200 and staff_element_key:
                elem_names = (
                    {
                        "physical": "Physical",
                        "fire": "Fire",
                        "cold": "Cold",
                        "electricity": "Electricity",
                        "nature": "Nature",
                        "spirit": "Spirit",
                    }
                    if norm_lang == "en"
                    else {
                        "physical": "физический",
                        "fire": "огонь",
                        "cold": "холод",
                        "electricity": "электричество",
                        "nature": "силы природы",
                        "spirit": "дух",
                    }
                )
                elem_label = elem_names.get(staff_element_key, elem_label)
            display_lines.append(
                tr["gear_tt_dmg_fmt"].format(dmg=dmg_val, elem=elem_label, dps=dps_val)
            )

    armor_val = compute_armor_rating(slot, base_item_id, effective_level, powerscale, icon)
    if armor_val is not None:
        stat_bonuses["Armor_Scaled"] = round(stat_bonuses.get("Armor_Scaled", 0.0) + armor_val, 2)
        display_lines.append(tr["gear_tt_armor_fmt"].format(arm=armor_val))

    def _make_req_line(tpl: str, pwr: float) -> str:
        req_val = compute_requirement_value(
            slot, effective_level, tpl, is_unique, powerscale, material_id
        )
        return _format_property_line(float(req_val), tpl, power=pwr, lang=norm_lang)

    for prop in parsed.get("properties") or []:
        pid = int(prop.get("property_id") or 0)
        power = float(prop.get("power") or 1.0)
        if pid in damage_type_pids:
            continue

        pmeta = prop_map.get(pid)
        if not pmeta:
            display_lines.append(f"PropertyID: {pid} (×{power:g})")
            continue

        if "(damage type)" in str(pmeta["label"]).lower():
            if not staff_element_key:
                lbl_low = str(pmeta["label"]).lower()
                for e_code in ("physical", "fire", "cold", "electricity", "nature", "spirit"):
                    if e_code in lbl_low:
                        staff_element_key = e_code
                        break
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
        val = compute_property_magnitude(
            effective_level=effective_level,
            powerscale=powerscale,
            power=power,
            scaling_vec=scaling_vec,
            int0=int0,
            float0=float0,
            float1=float1,
            stat_key=skey_preview,
            tlk_template=tlk_template,
            base_item_id=base_item_id,
        )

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
                for attr in PRIMARY_ATTRIBUTES:
                    stat_bonuses[attr] = round(stat_bonuses.get(attr, 0.0) + val, 2)
                display_lines.append(
                    _format_property_line(
                        val,
                        tlk_template,
                        "ALL_ATTRIBUTES",
                        str(pmeta["label"]),
                        power=power,
                        lang=norm_lang,
                    )
                )
            elif int0 in DA2_SAVE_STAT_INDEX_MAP:
                skey = DA2_SAVE_STAT_INDEX_MAP[int0]
                stat_bonuses[skey] = round(stat_bonuses.get(skey, 0.0) + val, 2)
                display_lines.append(
                    _format_property_line(
                        val, tlk_template, skey, str(pmeta["label"]), power=power, lang=norm_lang
                    )
                )
            else:
                display_lines.append(
                    _format_property_line(val, tlk_template, power=power, lang=norm_lang)
                    if tlk_template
                    else str(pmeta["label"])
                )
        else:
            display_lines.append(
                _format_property_line(
                    val, tlk_template, "", str(pmeta["label"]), power=power, lang=norm_lang
                )
                if tlk_template
                else str(pmeta["label"])
            )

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


def _clean_uti_str(val: Any, max_len: int = 250) -> str:
    return str(val or "").replace("\x00", "").strip()[:max_len]


def build_item_payload_from_uti(raw_bytes: bytes, fallback_tag: str = "") -> dict[str, Any]:
    """Разбирает байты .uti/.xml и формирует единый словарь полей для сохранения в БД."""
    parsed = parse_uti_item(raw_bytes)
    tlk = load_tlk_strings()

    tag_val = _clean_uti_str(parsed.get("tag") or parsed.get("resref") or fallback_tag, 120)
    resolved = resolve_uti_presentation(parsed)

    parsed["tag"] = _clean_uti_str(parsed.get("tag"), 120)
    parsed["resref"] = _clean_uti_str(parsed.get("resref"), 120)
    parsed["base_type_name"] = _clean_uti_str(resolved["base_type_name"], 120)
    parsed["material_name"] = _clean_uti_str(resolved["material_name"], 120)
    parsed["material_color"] = _clean_uti_str(resolved["material_color"], 32)
    parsed["item_level"] = int(resolved["item_level"])
    parsed["level_req"] = int(resolved["level_req"])
    parsed["is_scalable"] = bool(resolved["is_scalable"])
    parsed["powerscale"] = float(resolved["powerscale"])
    parsed["base_speed"] = float(resolved["base_speed"])
    parsed["base_item_id"] = int(resolved["base_item_id"])
    parsed["is_unique"] = bool(resolved["is_unique"])
    parsed["scalable_props"] = resolved["scalable_props"]
    parsed["display_lines"] = [_clean_uti_str(x, 250) for x in resolved["display_lines"]]
    parsed["name"] = _clean_uti_str(parsed.get("name"), 250)
    parsed["description"] = str(parsed.get("description") or "").replace("\x00", "").strip()

    name_strref = int(parsed.get("name_strref") or 0)
    desc_strref = int(parsed.get("desc_strref") or 0)
    item_name = _clean_uti_str(
        parsed["name"] or tlk.get(name_strref, "") or tag_val or parsed["base_type_name"],
        250,
    )
    item_desc = (
        str(parsed["description"] or tlk.get(desc_strref, "") or "").replace("\x00", "").strip()
    )

    return {
        "item_tag": tag_val,
        "name": item_name,
        "slot": _clean_uti_str(resolved["slot"], 32),
        "item_type": _clean_uti_str(resolved["base_type_name"], 64),
        "level_req": int(resolved["level_req"]),
        "icon": _clean_uti_str(resolved["icon"], 120),
        "description": item_desc,
        "stats": resolved["stat_bonuses"],
        "raw_fields": parsed,
    }


@lru_cache(maxsize=1)
def _load_parsed_server_uti_catalog() -> list[dict[str, Any]]:
    """Один раз парсит и кэширует все эталонные .uti/.xml (включая вложенные в .erf) в памяти."""
    if not UTI_SERVER_DIR.exists():
        return []

    sources: list[tuple[str, bytes]] = []
    uti_only = sorted(UTI_SERVER_DIR.rglob("*.uti"))
    uti_stems = {p.stem.lower() for p in uti_only}
    xml_only = [p for p in sorted(UTI_SERVER_DIR.rglob("*.xml")) if p.stem.lower() not in uti_stems]

    for fpath in uti_only + xml_only:
        sources.append((fpath.name, fpath.read_bytes()))

    for erf_path in sorted(UTI_SERVER_DIR.rglob("*.erf")) + sorted(UTI_SERVER_DIR.rglob("*.rim")):
        try:
            arc = ErfArchive.from_file(erf_path)
            for entry_name in arc.list_files():
                if entry_name.lower().endswith(".uti"):
                    sources.append((Path(entry_name).name, arc.read_file(entry_name)))
        except Exception:
            continue

    catalog: list[dict[str, Any]] = []
    seen_tags: set[str] = set()
    for fname, raw_blob in sources:
        try:
            item_data = build_item_payload_from_uti(raw_blob, Path(fname).stem)
        except Exception:
            continue
        tag_val = str(item_data.get("item_tag") or "").strip()
        if not tag_val or tag_val in seen_tags:
            continue
        seen_tags.add(tag_val)
        if fname.lower().endswith(".uti"):
            item_data["_raw_uti_bytes"] = raw_blob
        catalog.append(item_data)
    return catalog


def pack_server_uti_to_resources_erf(output_path: Path | None = None) -> bytes:
    """Упаковывает все .uti из серверного каталога в бинарный контейнер resources.erf."""
    catalog = _load_parsed_server_uti_catalog()
    uti_entries: dict[str, bytes] = {}
    for item_data in catalog:
        raw_blob = item_data.get("_raw_uti_bytes")
        if isinstance(raw_blob, bytes) and raw_blob:
            tag_slug = str(item_data.get("item_tag") or "item").strip().lower()
            uti_entries[f"{tag_slug}.uti"] = raw_blob
    erf_bytes = build_erf(uti_entries)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(erf_bytes)
    return erf_bytes


@lru_cache(maxsize=1)
def get_virtual_base_items() -> list[dict[str, Any]]:
    """Возвращает общий каталог базовых предметов DA2 с
    виртуальными ID (-1, -2, ...) без записи в БД."""
    catalog = _load_parsed_server_uti_catalog()
    virtual_items: list[dict[str, Any]] = []
    for idx, item_data in enumerate(catalog, start=1):
        virtual_items.append(
            {
                "id": -idx,
                "user_id": 0,
                "item_tag": item_data["item_tag"],
                "name": item_data["name"],
                "slot": item_data["slot"],
                "item_type": item_data["item_type"],
                "class_restriction": "all",
                "level_req": item_data["level_req"],
                "icon": item_data["icon"],
                "description": item_data["description"],
                "stats": dict(item_data["stats"]),
                "raw_fields": dict(item_data["raw_fields"]),
                "is_base_catalog": True,
            }
        )
    return virtual_items


def _run_uti_sync_for_user(
    session: Any, user_id: int, uti_files: list[Path], sig: tuple[int, float]
) -> int:
    """Пакетно синхронизирует кэшированный каталог .uti в БД пользователя за доли секунды."""
    from sqlalchemy import select

    from infrastructure.models import EquipmentItemModel

    catalog = _load_parsed_server_uti_catalog()
    if not catalog:
        return 0

    all_rows = list(
        session.scalars(
            select(EquipmentItemModel)
            .where(EquipmentItemModel.user_id == user_id)
            .order_by(EquipmentItemModel.id.asc())
        ).all()
    )
    existing_by_tag: dict[str, EquipmentItemModel] = {}
    changed_count = 0
    for row in all_rows:
        if not row.item_tag:
            continue
        if row.item_tag in existing_by_tag:
            session.delete(row)
            changed_count += 1
        else:
            existing_by_tag[row.item_tag] = row

    new_models: list[EquipmentItemModel] = []
    for item_data in catalog:
        tag_val = item_data["item_tag"]
        parsed = item_data["raw_fields"]
        existing_row = existing_by_tag.get(tag_val)
        if existing_row is not None:
            old_raw = existing_row.raw_fields or {}
            if (
                existing_row.icon != item_data["icon"]
                or existing_row.name != item_data["name"]
                or existing_row.description != item_data["description"]
                or existing_row.level_req != item_data["level_req"]
                or existing_row.stats != item_data["stats"]
                or old_raw.get("item_level") != parsed["item_level"]
                or old_raw.get("display_lines") != parsed["display_lines"]
                or old_raw.get("scalable_props") != parsed["scalable_props"]
            ):
                existing_row.name = item_data["name"]
                existing_row.slot = item_data["slot"]
                existing_row.item_type = item_data["item_type"]
                existing_row.level_req = item_data["level_req"]
                existing_row.icon = item_data["icon"]
                existing_row.description = item_data["description"]
                existing_row.stats = item_data["stats"]
                existing_row.raw_fields = parsed
                changed_count += 1
            continue

        clean_item = {k: v for k, v in item_data.items() if not k.startswith("_")}
        new_item = EquipmentItemModel(
            user_id=user_id,
            class_restriction="all",
            **clean_item,
        )
        new_models.append(new_item)
        existing_by_tag[tag_val] = new_item
        changed_count += 1

    if new_models:
        session.add_all(new_models)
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
    """Синхронизирует предметы из кэшированного каталога data/uti/."""
    from infrastructure.models import EquipmentItemModel

    catalog = _load_parsed_server_uti_catalog()
    if not catalog:
        return 0

    existing_count = int(session.query(EquipmentItemModel).filter_by(user_id=user_id).count() or 0)
    sig = (len(catalog), float(len(catalog)))
    if _UTI_SYNC_STATE.get(user_id) == sig and existing_count >= len(catalog):
        return 0

    with _UTI_SYNC_LOCK:
        if _UTI_SYNC_STATE.get(user_id) == sig and existing_count >= len(catalog):
            return 0
        return _run_uti_sync_for_user(session, user_id, [], sig)


def schedule_user_items_sync(user_id: int) -> None:
    """Запускает фоновую синхронизацию каталога .uti в
    отдельной сессии БД без блокировки запроса."""
    from infrastructure.db import SessionLocal

    with _UTI_SYNC_LOCK:
        if user_id in _UTI_SYNC_IN_PROGRESS:
            return
        _UTI_SYNC_IN_PROGRESS.add(user_id)

    def _worker() -> None:
        try:
            with SessionLocal() as bg_session:
                sync_user_items_from_server(bg_session, user_id)
        finally:
            with _UTI_SYNC_LOCK:
                _UTI_SYNC_IN_PROGRESS.discard(user_id)

    threading.Thread(target=_worker, daemon=True).start()


def _format_property_line(
    val: float,
    tlk_template: str,
    stat_key: str = "",
    fallback_label: str = "",
    power: float = 1.0,
    lang: str = "ru",
) -> str:
    """Форматирует строку свойства предмета из TLK-шаблона (namestrref) или словаря статов."""
    norm_lang = "en" if str(lang).strip().lower() == "en" else "ru"
    val_str = f"{abs(val):g}"
    pow_str = f"{abs(power):g}"
    sign = "+" if val >= 0 else "-"

    if tlk_template:
        tpl = tlk_template.strip()
        if tpl.startswith("%"):
            tpl = f"{pow_str}{tpl}"
        if tpl.lower().startswith(("требование:", "ограничение:", "requires", "restriction")):
            for placeholder in (
                "<powervalue/>",
                "<PowerValue/>",
                "<Value>",
                "<value>",
                "#Value#",
                "%d",
                "%s",
            ):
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
        tr = get_translator(norm_lang)
        return f"{sign}{val_str} {tr['gear_tt_all_attrs']}"

    stat_map = get_stat_key_map(norm_lang)
    if stat_key in stat_map:
        label_name, is_pct = stat_map[stat_key]
        pct = "%" if is_pct else ""
        return f"{sign}{val_str}{pct} {label_name}"

    return f"{sign}{val_str} {fallback_label}" if fallback_label else f"{sign}{val_str}"
