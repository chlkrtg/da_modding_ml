"""Сервис пассивных эффектов и выборочного экспорта пользовательских модов DA2."""

from __future__ import annotations

import io
import zipfile
from typing import Any
from xml.sax.saxutils import escape

from sqlalchemy import select

from infrastructure.db import SessionLocal
from infrastructure.gda_parser import (
    load_passive_abilities_map,
    load_properties_map,
)
from infrastructure.models import ModModuleModel, UserAbilityModel, UserPassiveModel
from infrastructure.tlk_parser import load_tlk_strings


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


def build_manifest_xml(mod: ModModuleModel, publisher: str) -> str:
    """Формирует содержимое manifest.xml для модуля DA2."""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<Manifest>\n"
        "\t<AddInsList>\n"
        f'\t\t<AddInItem UID="{escape(mod.uid)}" Name="{escape(mod.title)}" '
        'ExtendedModuleUID="dragonage_v1" Priority="100" Enabled="1" State="2" Format="1">\n'
        "\t\t\t<Title>\n"
        f"\t\t\t\t<en-us>{escape(mod.title)}</en-us>\n"
        "\t\t\t</Title>\n"
        "\t\t\t<Description>\n"
        f"\t\t\t\t<en-us>{escape(mod.description)}</en-us>\n"
        "\t\t\t</Description>\n"
        f"\t\t\t<Image>{escape(mod.image)}</Image>\n"
        f"\t\t\t<Version>{escape(mod.version)}</Version>\n"
        "\t\t\t<GameVersion>1.0</GameVersion>\n"
        "\t\t\t<Type>0</Type>\n"
        f"\t\t\t<ReleaseDate>{escape(mod.release_date)}</ReleaseDate>\n"
        "\t\t\t<URL></URL>\n"
        "\t\t\t<Publisher>\n"
        f"\t\t\t\t<en-us>{escape(publisher)}</en-us>\n"
        "\t\t\t</Publisher>\n"
        "\t\t\t<PrereqList>\n"
        '\t\t\t\t<PrereqItem Name="dragonage_v1" Type="1"/>\n'
        "\t\t\t</PrereqList>\n"
        "\t\t</AddInItem>\n"
        "\t</AddInsList>\n"
        "</Manifest>\n"
    )


def _read_gda_template_schema(
    prefix: str, sub_folder: str, fallback_cols: list[str], fallback_types: list[str]
) -> tuple[list[str], list[str]]:
    """Читает точные заголовки и 2-ю строку типов BioWare из эталонной .xlsx таблицы на сервере."""
    import pandas as pd

    from infrastructure.gda_parser import _find_all_gda_tables

    files = _find_all_gda_tables(prefix, sub_folder=sub_folder)
    if files:
        try:
            raw_df = pd.read_excel(files[0], engine="openpyxl")
            if not raw_df.empty and "ID" in raw_df.columns:
                cols = list(raw_df.columns)
                first_row = raw_df.iloc[0]
                if str(first_row.get("ID", "")).strip().lower() == "int":
                    types = [str(first_row.get(c, "int")).strip() for c in cols]
                    return cols, types
        except Exception:
            pass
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

        strref_by_ability[int(ab.ability_id)] = (name_id, desc_id)
        strings_entries.append((name_id, ab.name))
        strings_entries.append((desc_id, ab.description))

    if "strings" in selected_parts:
        lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<tlk>"]
        for sid, text_val in strings_entries:
            lines.append(f'\t<string id="{sid}">{escape(text_val or "")}</string>')
        lines.append("</tlk>\n")
        files[f"strings_{uid}.xml"] = "\n".join(lines).encode("utf-8")

    from infrastructure.gda_writer import (
        ABI_BASE_GDA_COLUMNS,
        GUITYPES_GDA_COLUMNS,
        PASSIVE_ABILITIES_GDA_COLUMNS,
        build_g2da_bytes,
    )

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
            raw.update(
                {
                    "ID": int(ab.ability_id),
                    "Label": ab.label,
                    "string_name": name_id,
                    "string_description": desc_id,
                    "icon": export_icon,
                    "$B2DE6B6B": int(ab.req_1),
                    "$99F338A8": int(ab.req_2),
                    "prereq_level": int(ab.prereq_level),
                    "prereq_investment": int(ab.prereq_investment),
                    "$AFE104A2": float(ab.x),
                    "$B6FA35E3": float(ab.y),
                    "type_use": int(ab.type_use),
                    "Cost": float(ab.cost),
                    "cooldown": float(ab.cooldown),
                    "float_1": float(ab.float_1),
                    "float_2": float(ab.float_2),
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


def pack_files_to_zip(files: dict[str, bytes]) -> bytes:
    """Упаковывает несколько сгенерированных файлов в один ZIP-архив в памяти."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, content in files.items():
            zf.writestr(fname, content)
    return buf.getvalue()
