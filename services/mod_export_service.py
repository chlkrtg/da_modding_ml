"""Сервис пассивных эффектов и выборочного экспорта пользовательских модов DA2."""

from __future__ import annotations

import io
import zipfile
from typing import Any
from xml.sax.saxutils import escape

import pandas as pd
from sqlalchemy import select

from infrastructure.bioware import (
    ABI_BASE_GDA_COLUMNS,
    GUITYPES_GDA_COLUMNS,
    PASSIVE_ABILITIES_GDA_COLUMNS,
    PERSISTENT_GDA_COLUMNS,
    build_erf,
    build_g2da_bytes,
    build_tlk_bytes,
    load_passive_abilities_map,
    load_persistent_map,
    load_properties_map,
    load_tlk_strings,
)
from infrastructure.bioware.gda import _find_all_gda_tables
from infrastructure.db import SessionLocal
from infrastructure.models import (
    ModModuleModel,
    UserAbilityModel,
    UserPassiveModel,
    UserPersistentModel,
)


def get_properties_catalog() -> list[dict[str, Any]]:
    """Возвращает отсортированный список характеристик из properties.gda с именами из tlk."""
    props_map = load_properties_map()
    tlk = load_tlk_strings()
    catalog: list[dict[str, Any]] = []
    for pid, info in sorted(props_map.items()):
        stat_code = str(info.get("stat") or "").strip()
        strref = int(info.get("name_strref") or 0)
        loc_name = tlk.get(strref, "").strip()
        title = loc_name if loc_name else (stat_code or f"Property #{pid}")
        catalog.append(
            {
                "id": pid,
                "stat": stat_code,
                "name": title,
                "label": f"{title} ({stat_code}) [ID {pid}]"
                if stat_code
                else f"{title} [ID {pid}]",
            }
        )
    return catalog


def get_passives_dictionary(user_id: int, module_uid: str) -> dict[str, dict[str, Any]]:
    """Объединяет базовые пассивки passive_abilities.gda и пользовательские из user_passives."""
    base_passives = load_passive_abilities_map()
    props_map = load_properties_map()
    tlk = load_tlk_strings()

    def _describe(pid: int, prop_id: int, mod: float, is_custom: bool = False) -> dict[str, Any]:
        p_info = props_map.get(prop_id, {})
        strref = int(p_info.get("name_strref") or 0)
        prop_name = tlk.get(strref, "").strip() or str(p_info.get("stat") or f"Property #{prop_id}")
        sign = "+" if mod > 0 else ""
        val_txt = f"{sign}{mod * 100:.0f}%" if 0 < abs(mod) < 1.0 else f"{sign}{mod:g}"
        return {
            "id": pid,
            "property": prop_id,
            "modifier": mod,
            "prop_name": prop_name,
            "summary": f"{prop_name}: {val_txt}",
            "is_custom": is_custom,
        }

    result: dict[str, dict[str, Any]] = {}
    for pid, pdata in base_passives.items():
        result[str(pid)] = _describe(
            pid, int(pdata.get("property") or 0), float(pdata.get("modifier") or 0.0), False
        )

    with SessionLocal() as session:
        rows = list(
            session.scalars(
                select(UserPassiveModel).where(
                    UserPassiveModel.user_id == user_id,
                    UserPassiveModel.module_uid == module_uid,
                )
            ).all()
        )
        for r in rows:
            result[str(r.passive_id)] = _describe(
                int(r.passive_id), int(r.property_id), float(r.modifier), True
            )
    return result


_PERSISTENT_SHAPE_NAMES: dict[int, str] = {
    1: "Круг / Сфера",
    2: "Сектор / Конус",
    3: "Луч / Линия",
}


def get_persistent_dictionary(user_id: int, module_uid: str) -> dict[str, dict[str, Any]]:
    """Объединяет базовые области persistent.gda и пользовательские из user_persistent."""
    base_persistent = load_persistent_map()

    def _describe(
        aid: int, shape_type: int, radius: float, param_2: float = 0.0, is_custom: bool = False
    ) -> dict[str, Any]:
        shape_name = _PERSISTENT_SHAPE_NAMES.get(shape_type, f"Форма #{shape_type}")
        rad_str = f"{radius:g}"
        return {
            "id": aid,
            "shape_type": shape_type,
            "radius": radius,
            "param_2": param_2,
            "shape_name": shape_name,
            "summary": f"{shape_name} · {rad_str} м",
            "is_custom": is_custom,
        }

    result: dict[str, dict[str, Any]] = {}
    for aid, adata in base_persistent.items():
        result[str(aid)] = _describe(
            aid,
            int(adata.get("shape_type") or 1),
            float(adata.get("radius") or 0.0),
            float(adata.get("param_2") or 0.0),
            False,
        )

    with SessionLocal() as session:
        rows = list(
            session.scalars(
                select(UserPersistentModel).where(
                    UserPersistentModel.user_id == user_id,
                    UserPersistentModel.module_uid == module_uid,
                )
            ).all()
        )
        for r in rows:
            result[str(r.persistent_id)] = _describe(
                int(r.persistent_id),
                int(r.shape_type),
                float(r.radius),
                float(r.param_2),
                True,
            )
    return result


def build_manifest_xml(mod: ModModuleModel, publisher: str) -> str:
    """Формирует manifest.xml строго по рабочему образцу AddIn для Dragon Age II."""
    uid_upper = mod.uid.strip().upper()
    title_safe = mod.title.replace("]]>", "]]&gt;")
    desc_safe = (mod.description or "").replace("]]>", "]]&gt;")
    pub_safe = (publisher or "").replace("]]>", "]]&gt;")

    locales = (
        "en-us",
        "fr-fr",
        "it-it",
        "de-de",
        "es-es",
        "pl-pl",
        "ru-ru",
        "pseudo",
        "cs-cz",
        "hu-hu",
    )

    def _loc_block(tag: str, default_text: str, cdata_text: str) -> str:
        lines = [f'\t\t\t<{tag} DefaultText="{escape(default_text)}">']
        for loc in locales:
            lines.append(f"\t\t\t\t<{loc}>")
            lines.append(f"\t\t\t\t\t<![CDATA[{cdata_text}]]>")
            lines.append(f"\t\t\t\t</{loc}>")
        lines.append(f"\t\t\t</{tag}>")
        return "\n".join(lines)

    title_xml = _loc_block("Title", mod.title, title_safe)
    desc_xml = _loc_block("Description", mod.description or "", desc_safe)
    rating_xml = _loc_block("Rating", "", "")
    rating_desc_xml = _loc_block("RatingDescription", "", "")
    url_xml = _loc_block("URL", "", "")
    pub_xml = _loc_block("Publisher", publisher or "", pub_safe)

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Manifest Type="AddIn">\n'
        "\t<AddInsList>\n"
        f'\t\t<AddInItem UID="{escape(uid_upper)}" Name="{escape(uid_upper)}" '
        'ExtendedModuleUID="campaign_base" Priority="100" Enabled="1" State="2" Format="1">\n'
        f"{title_xml}\n"
        f"{desc_xml}\n"
        f"\t\t\t<Image>{escape(mod.image or mod.uid.lower())}</Image>\n"
        f"{rating_xml}\n"
        f"{rating_desc_xml}\n"
        f"{url_xml}\n"
        f"\t\t\t<ReleaseDate>{escape(mod.release_date)}</ReleaseDate>\n"
        f"\t\t\t<Version>{escape(mod.version or '1.0')}</Version>\n"
        "\t\t\t<GameVersion/>\n"
        "\t\t\t<Type>1</Type>\n"
        f"{pub_xml}\n"
        "\t\t\t<PrereqList/>\n"
        "\t\t\t<FileList>\n"
        '\t\t\t\t<Folder src="packages/" Type="package"/>\n'
        '\t\t\t\t<Folder src="addins/" Type="addin"/>\n'
        "\t\t\t</FileList>\n"
        "\t\t</AddInItem>\n"
        "\t</AddInsList>\n"
        "</Manifest>\n"
    )


def _read_gda_template_schema(
    prefix: str, sub_folder: str, fallback_cols: list[str], fallback_types: list[str]
) -> tuple[list[str], list[str]]:
    """Читает точные заголовки и типы BioWare из эталонной .gda или .xlsx таблицы на сервере."""
    from infrastructure.bioware.gda import _read_gda_table

    files = _find_all_gda_tables(prefix, sub_folder=sub_folder)
    for fpath in files:
        try:
            if fpath.suffix.lower() == ".gda":
                df = _read_gda_table(fpath)
                if not df.empty and "ID" in df.columns:
                    cols = list(df.columns)
                    spec_by_hash = dict(ABI_BASE_GDA_COLUMNS)
                    from infrastructure.bioware.gda import _da2_col_crc32

                    type_names = {0: "string", 1: "int", 2: "float", 3: "bool"}
                    types: list[str] = []
                    for c in cols:
                        h = (
                            int(c[1:], 16)
                            if c.startswith("$") and len(c) == 9
                            else _da2_col_crc32(c)
                        )
                        types.append(type_names.get(spec_by_hash.get(h, 1), "int"))
                    return cols, types
            else:
                raw_df = pd.read_excel(fpath, engine="openpyxl")
                if not raw_df.empty and "ID" in raw_df.columns:
                    cols = list(raw_df.columns)
                    first_row = raw_df.iloc[0]
                    if str(first_row.get("ID", "")).strip().lower() == "int":
                        types = [str(first_row.get(c, "int")).strip() for c in cols]
                        return cols, types
        except Exception:
            continue
    return fallback_cols, fallback_types


def build_module_export_files(
    user_id: int,
    mod: ModModuleModel,
    publisher: str,
    selected_parts: list[str],
    strref_mode: str = "addon",
) -> dict[str, bytes]:
    """Собирает выбранные пользователем файлы экспорта (manifest, abi, passives, strings)."""
    files: dict[str, bytes] = {}
    uid = mod.uid

    with SessionLocal() as session:
        all_mod_rows = list(
            session.scalars(
                select(UserAbilityModel)
                .where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.module_uid == uid,
                )
                .order_by(UserAbilityModel.ability_id.asc())
            ).all()
        )
        mod_abilities = [
            r
            for r in all_mod_rows
            if not r.is_deleted or int((r.raw_fields or {}).get("is_prereq_hidden") or 0) == 1
        ]
        mod_passives = list(
            session.scalars(
                select(UserPassiveModel)
                .where(
                    UserPassiveModel.user_id == user_id,
                    UserPassiveModel.module_uid == uid,
                )
                .order_by(UserPassiveModel.passive_id.asc())
            ).all()
        )
        mod_persistent = list(
            session.scalars(
                select(UserPersistentModel)
                .where(
                    UserPersistentModel.user_id == user_id,
                    UserPersistentModel.module_uid == uid,
                )
                .order_by(UserPersistentModel.persistent_id.asc())
            ).all()
        )

    if "manifest" in selected_parts:
        files["manifest.xml"] = build_manifest_xml(mod, publisher).encode("utf-8")

    next_strref = 9500000
    strref_by_ability: dict[int, tuple[int, int]] = {}
    strings_entries: list[tuple[int, str]] = []

    for ab in mod_abilities:
        raw = ab.raw_fields or {}
        orig_name_id = int(raw.get("string_name") or 0)
        orig_desc_id = int(raw.get("string_description") or 0)

        if strref_mode == "patch" and orig_name_id > 0:
            name_id = orig_name_id
        else:
            name_id = next_strref
            next_strref += 1

        if strref_mode == "patch" and orig_desc_id > 0:
            desc_id = orig_desc_id
        else:
            desc_id = next_strref
            next_strref += 1

        if ab.shape == "root" or ab.label.endswith("_ROOT"):
            def_cost_type, def_cat = 0, 3
        elif ab.is_upgrade or ab.shape == "upgrade" or int(ab.type_use) == 4:
            def_cost_type, def_cat = 0, 5
        elif ab.shape == "active" or int(ab.type_use) == 1:
            def_cost_type, def_cat = 1, 2
        else:
            def_cost_type, def_cat = 0, 1

        strref_by_ability[int(ab.ability_id)] = (name_id, desc_id)
        strings_entries.append((name_id, ab.name))
        strings_entries.append((desc_id, ab.description))

    if "strings" in selected_parts:
        tlk_bytes = build_tlk_bytes(strings_entries)
        uid_lower = uid.lower()
        files[f"{uid_lower}_c_ru-ru.tlk"] = tlk_bytes
        files[f"{uid_lower}_c_en-us.tlk"] = tlk_bytes

    if "abi" in selected_parts:
        columns, type_row = _read_gda_template_schema(
            prefix="abi_",
            sub_folder="abilities",
            fallback_cols=[
                "ID",
                "Label",
                "string_name",
                "string_description",
                "icon",
                "$B2DE6B6B",
                "$99F338A8",
                "prereq_investment",
                "prereq_level",
                "$AFE104A2",
                "$B6FA35E3",
                "type_use",
                "Cost",
                "cooldown",
            ],
            fallback_types=[
                "int",
                "string",
                "int",
                "int",
                "string",
                "int",
                "int",
                "int",
                "int",
                "float",
                "float",
                "int",
                "float",
                "float",
            ],
        )

        gda_rows: list[list[Any]] = []
        custom_roots: list[UserAbilityModel] = []

        for ab in mod_abilities:
            if ab.is_custom and ab.shape == "root":
                custom_roots.append(ab)

            export_icon = str(ab.icon or "").strip()
            if not export_icon or export_icon.startswith("ico_"):
                export_icon = {
                    "mage": "mage_fireball",
                    "warrior": "war_cleave",
                    "rogue": "rog_backstab",
                }.get(ab.class_key, "war_cleave")

            raw = dict(ab.raw_fields or {})
            name_id, desc_id = strref_by_ability.get(int(ab.ability_id), (0, 0))

            existing_tpl = int(raw.get("$1ABD6665") or 0)
            if existing_tpl <= 0:
                if ab.is_upgrade or ab.shape == "upgrade" or int(ab.type_use) == 4:
                    existing_tpl = 6204881
                elif ab.shape == "passive" and int(ab.type_use) == 3:
                    existing_tpl = 6201461
                else:
                    existing_tpl = 6201951

            raw.update(
                {
                    "ID": int(ab.ability_id),
                    "Label": ab.label,
                    "string_name": name_id,
                    "string_description": desc_id,
                    "$1ABD6665": existing_tpl,
                    "icon": export_icon,
                    "$B2DE6B6B": int(ab.req_1),
                    "$99F338A8": int(ab.req_2),
                    "prereq_level": int(ab.prereq_level),
                    "prereq_investment": int(ab.prereq_investment),
                    "$AFE104A2": float(ab.x),
                    "$B6FA35E3": float(ab.y),
                    "type_use": int(ab.type_use),
                    "$C04C7DA3": int(
                        val if (val := raw.get("$C04C7DA3")) is not None else def_cost_type
                    ),
                    "type_category": 3
                    if (ab.shape == "root" or ab.label.endswith("_ROOT"))
                    else int(raw.get("type_category") or def_cat),
                    "Cost": float(ab.cost),
                    "cooldown": float(ab.cooldown),
                    "float_1": float(ab.float_1),
                    "float_2": float(ab.float_2),
                    "aoe_primary": int(raw.get("aoe_primary") or 0),
                    "aoe_secondary": int(raw.get("aoe_secondary") or 0),
                }
            )
            row_vals: list[Any] = []
            for c_idx, col_name in enumerate(columns):
                c_type = type_row[c_idx] if c_idx < len(type_row) else "int"
                row_vals.append(_coerce_xls_cell(raw.get(col_name, 0), c_type))
            gda_rows.append(row_vals)

        abi_filename = "abi_base.gda" if uid == "base" else f"abi_{uid}.gda"
        files[abi_filename] = build_g2da_bytes(ABI_BASE_GDA_COLUMNS, gda_rows)

    if "guitypes" in selected_parts:
        custom_roots = [ab for ab in mod_abilities if ab.is_custom and ab.shape == "root"]
        class_base_gui = {"warrior": 150, "rogue": 250, "mage": 350}
        gui_rows: list[list[Any]] = []
        for idx, root_ab in enumerate(custom_roots):
            r_raw = root_ab.raw_fields or {}
            gui_id = int(
                r_raw.get("gui_type_id") or (class_base_gui.get(root_ab.class_key, 350) + idx)
            )
            is_spec_val = 1 if int(r_raw.get("is_spec", 1)) != 0 else 0
            name_strref, _ = strref_by_ability.get(int(root_ab.ability_id), (0, 0))
            root_id = int(root_ab.ability_id)
            prereq_id = int(r_raw.get("prereq_id") or r_raw.get("$0CA45F1D") or root_id)
            gui_rows.append([gui_id, name_strref, prereq_id, root_id, 1, is_spec_val])
        files[f"guitypes_{uid}.gda"] = build_g2da_bytes(GUITYPES_GDA_COLUMNS, gui_rows)

    if "passives" in selected_parts:
        passive_rows: list[list[Any]] = [
            [
                int(p.passive_id),
                int(p.property_id),
                float(p.modifier),
                0,
            ]
            for p in mod_passives
        ]

        files[f"passive_abilities_{uid}.gda"] = build_g2da_bytes(
            PASSIVE_ABILITIES_GDA_COLUMNS, passive_rows
        )

    if "persistent" in selected_parts:
        merged_persistent: dict[int, tuple[int, float, float]] = {}
        for aid, adata in load_persistent_map().items():
            merged_persistent[int(aid)] = (
                int(adata.get("shape_type") or 1),
                float(adata.get("radius") or 0.0),
                float(adata.get("param_2") or 0.0),
            )
        for up in mod_persistent:
            merged_persistent[int(up.persistent_id)] = (
                int(up.shape_type),
                float(up.radius),
                float(up.param_2),
            )
        persistent_rows: list[list[Any]] = [
            [aid, vals[0], vals[1], vals[2]] for aid, vals in sorted(merged_persistent.items())
        ]
        files["persistent.gda"] = build_g2da_bytes(PERSISTENT_GDA_COLUMNS, persistent_rows)

    packable_exts = (".gda", ".tlk", ".dds", ".uti", ".anb", ".mmh", ".mao", ".ncs")
    erf_payload = {k: v for k, v in files.items() if k.lower().endswith(packable_exts)}
    if erf_payload and "pack_erf" in selected_parts:
        mod_slug = uid.strip().lower()
        files[f"{mod_slug}.erf"] = build_erf(erf_payload)
        for packed_name in erf_payload:
            files.pop(packed_name, None)

    return files


def _coerce_xls_cell(val: Any, col_type: str) -> Any:
    """Приводит значение ячейки строго к типу BioWare без NaN и Excel-экранирования."""
    import math
    import re

    if val is None:
        clean_val: Any = ""
    elif (
        isinstance(val, float)
        and math.isnan(val)
        or str(val).strip().lower() in ("nan", "none", "null")
    ):
        clean_val = ""
    else:
        clean_val = val

    t = col_type.strip().lower()
    if t == "string":
        if clean_val == "":
            return ""
        return re.sub(r"_x[0-9A-Fa-f]{4}_", "", str(clean_val))
    if t == "bool":
        if isinstance(clean_val, bool):
            return 1 if clean_val else 0
        try:
            return 1 if float(str(clean_val).replace(",", ".")) != 0 else 0
        except (TypeError, ValueError):
            return 0
    if t == "float":
        try:
            return float(str(clean_val).replace(",", ".")) if clean_val != "" else 0.0
        except (TypeError, ValueError):
            return 0.0
    try:
        return int(float(str(clean_val).replace(",", "."))) if clean_val != "" else 0
    except (TypeError, ValueError):
        return 0


def pack_files_to_zip(files: dict[str, bytes], module_uid: str) -> bytes:
    """Упаковывает файлы мода в структуру папок BioWare Addins/<uid>/."""
    buf = io.BytesIO()
    root = module_uid.strip()
    is_packed_erf = any(k.lower().endswith(".erf") for k in files)

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if not is_packed_erf:
            for empty_dir in (
                f"{root}/core/data/gda/",
                f"{root}/core/data/icons/",
                f"{root}/core/data/ncs and nss/",
                f"{root}/core/data/uti/",
                f"{root}/module/",
            ):
                zf.writestr(empty_dir, b"")

        for fname, content in files.items():
            if fname == "manifest.xml":
                arc_path = f"{root}/manifest.xml"
            elif fname.endswith(".gda"):
                arc_path = f"{root}/core/data/gda/{fname}"
            else:
                arc_path = f"{root}/core/data/{fname}"
            zf.writestr(arc_path, content)
    return buf.getvalue()
