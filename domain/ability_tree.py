from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select

from infrastructure.bioware import (
    format_da2_description,
    load_abi_base_df,
    load_guitypes_list,
    load_tlk_strings,
)
from infrastructure.db import SessionLocal
from infrastructure.models import UserAbilityModel

CLASS_META: dict[str, dict[str, Any]] = {
    "mage": {"title": "Маг", "prefix": "MAGE_", "id_min": 300000, "id_max": 399999},
    "warrior": {"title": "Воин", "prefix": "WARRIOR_", "id_min": 100000, "id_max": 199999},
    "rogue": {"title": "Разбойник", "prefix": "ROGUE_", "id_min": 200000, "id_max": 299999},
}


def _node_shape(label: str, type_use: int) -> str:
    if label.endswith("_ROOT"):
        return "root"  # 80x80 квадрат
    if type_use == 1:
        return "active"  # 64x64 ромб
    if type_use == 4:
        return "upgrade"  # 64x64 меньший ромб
    if type_use == 2:
        return "modal"  # 64x64 многоугольник
    return "passive"  # 64x64 круг


def build_class_trees(
    class_key: str,
    custom_abilities: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Собирает все школы (деревья) для выбранного класса из abi_base
    + .tlk / .xml локализации."""
    meta = CLASS_META.get(class_key, CLASS_META["mage"])
    class_prefix = str(meta["prefix"])
    id_min = int(meta["id_min"])
    id_max = int(meta["id_max"])

    df = load_abi_base_df()
    if df.empty:
        return []

    tlk_strings = load_tlk_strings()

    df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
    df["type_use"] = pd.to_numeric(df.get("type_use", 3), errors="coerce").fillna(3).astype(int)
    df["x"] = pd.to_numeric(df.get("$AFE104A2", 0), errors="coerce").fillna(0).astype(float)
    df["y"] = pd.to_numeric(df.get("$B6FA35E3", 0), errors="coerce").fillna(0).astype(float)
    df["req_1"] = pd.to_numeric(df.get("$B2DE6B6B", 0), errors="coerce").fillna(0).astype(int)
    df["req_2"] = pd.to_numeric(df.get("$99F338A8", 0), errors="coerce").fillna(0).astype(int)
    df["Cost"] = pd.to_numeric(df.get("Cost", 0), errors="coerce").fillna(0).astype(float)
    df["cooldown"] = pd.to_numeric(df.get("cooldown", 0), errors="coerce").fillna(0).astype(float)
    df["string_name"] = (
        pd.to_numeric(df.get("string_name", 0), errors="coerce").fillna(0).astype(int)
    )
    df["string_description"] = (
        pd.to_numeric(df.get("string_description", 0), errors="coerce").fillna(0).astype(int)
    )
    df["prereq_level"] = (
        pd.to_numeric(df.get("prereq_level", 0), errors="coerce").fillna(0).astype(int)
    )
    df["prereq_investment"] = (
        pd.to_numeric(df.get("prereq_investment", 0), errors="coerce").fillna(0).astype(int)
    )

    for fi in range(1, 13):
        col = f"float_{fi}"
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0).astype(float)
    for ii in range(1, 4):
        col = f"int_{ii}"
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0).astype(int)
    for pi in range(1, 11):
        df[f"passive_{pi}"] = (
            pd.to_numeric(df.get(f"passive_{pi}", 0), errors="coerce").fillna(0).astype(int)
        )

    class_df = df[(df["ID"] >= id_min) & (df["ID"] <= id_max)].copy()
    class_df = class_df[~class_df["Label"].str.endswith("_PREREQ", na=False)]
    class_df = class_df[~class_df["Label"].str.contains("_ZONE_", na=False)]
    class_df = class_df[class_df["icon"].fillna("").astype(str).str.strip() != ""]

    gui_range = {"warrior": (100, 199), "rogue": (200, 299), "mage": (300, 399)}.get(
        class_key, (300, 399)
    )
    guitypes_entries = [
        g for g in load_guitypes_list() if gui_range[0] <= int(g["id"]) <= gui_range[1]
    ]
    gui_by_root: dict[int, dict[str, int]] = {}
    for g in guitypes_entries:
        if int(g["root"]) > 0:
            gui_by_root[int(g["root"])] = g
        if int(g["prerequisite"]) > 0:
            gui_by_root[int(g["prerequisite"])] = g

    roots = class_df[class_df["Label"].str.endswith("_ROOT", na=False)].sort_values("ID")
    trees: list[dict[str, Any]] = []

    for _, root_row in roots.iterrows():
        root_id = int(root_row["ID"])
        gui_info = gui_by_root.get(root_id) or gui_by_root.get(root_id - 1) or {}
        gui_type_id = int(gui_info.get("id", 0))
        is_spec = bool(int(gui_info.get("isspec", 0)))

        school_prefix = str(root_row["Label"]).replace("_ROOT", "_")
        school_rows = class_df[
            (class_df["ID"] == root_id)
            | (class_df["Label"].str.startswith(school_prefix, na=False))
        ].copy()

        nodes: list[dict[str, Any]] = []
        id_to_coords: dict[int, tuple[float, float]] = {}

        for _, r in school_rows.iterrows():
            nid = int(r["ID"])
            lbl = str(r["Label"])
            t_use = int(r["type_use"])
            nx = float(r["x"])
            ny = float(r["y"])
            id_to_coords[nid] = (nx, ny)

            pretty_name = (
                lbl.replace(school_prefix, "").replace("_ROOT", "").replace("_", " ").title()
            )
            if lbl.endswith("_ROOT"):
                pretty_name = (
                    lbl.replace(class_prefix, "").replace("_ROOT", "").replace("_", " ").title()
                )

            str_name_id = int(r["string_name"])
            str_desc_id = int(r["string_description"])
            localized_name = tlk_strings.get(str_name_id, "").strip()
            raw_desc = tlk_strings.get(str_desc_id, "").strip()
            formatted_desc = raw_desc

            base_non_zero: dict[str, Any] = {}
            if abs(float(r["Cost"])) > 1e-9:
                base_non_zero["cost"] = round(float(r["Cost"]), 1)
            if abs(float(r["cooldown"])) > 1e-9:
                base_non_zero["cooldown"] = round(float(r["cooldown"]), 1)
            for fi in range(1, 13):
                val = float(r[f"float_{fi}"])
                if abs(val) > 1e-9:
                    base_non_zero[f"float_{fi}"] = round(val, 2)
            for ii in range(1, 4):
                ival = int(r[f"int_{ii}"])
                if ival != 0:
                    base_non_zero[f"int_{ii}"] = ival
            for pi in range(1, 11):
                pval = int(r[f"passive_{pi}"])
                if pval != 0:
                    base_non_zero[f"passive_{pi}"] = pval

            raw_abi_row: dict[str, Any] = {}
            for col_name in r.index:
                val_raw = r[col_name]
                if pd.notna(val_raw) and str(val_raw).strip() != "":
                    if isinstance(val_raw, int | float):
                        if abs(float(val_raw)) > 1e-9:
                            raw_abi_row[str(col_name)] = (
                                int(val_raw)
                                if float(val_raw).is_integer()
                                else round(float(val_raw), 4)
                            )
                    else:
                        raw_abi_row[str(col_name)] = str(val_raw)

            if nid == root_id:
                raw_abi_row["gui_type_id"] = gui_type_id
                raw_abi_row["is_spec"] = 1 if is_spec else 0

            nodes.append(
                {
                    "id": nid,
                    "label": lbl,
                    "name": localized_name if localized_name else pretty_name,
                    "description": formatted_desc,
                    "prereq_level": int(r["prereq_level"]),
                    "prereq_investment": int(r["prereq_investment"]),
                    "shape": _node_shape(lbl, t_use),
                    "type_use": t_use,
                    "icon": str(r["icon"]).strip(),
                    "x": nx,
                    "y": ny,
                    "req_1": int(r["req_1"]),
                    "req_2": int(r["req_2"]),
                    "cost": round(float(r["Cost"]), 1),
                    "cooldown": round(float(r["cooldown"]), 1),
                    "float_1": round(float(r["float_1"]), 2),
                    "float_2": round(float(r["float_2"]), 2),
                    "base_stats": base_non_zero,
                    "raw_fields": raw_abi_row,
                    "is_custom": False,
                }
            )

        if custom_abilities:
            for idx, ca in enumerate(custom_abilities):
                if ca.get("school_prefix") == school_prefix:
                    cx = float(ca.get("x", 430))
                    cy = float(ca.get("y", 125 + idx * 110))
                    cid = int(ca.get("id", 900000 + idx))
                    id_to_coords[cid] = (cx, cy)
                    nodes.append(
                        {
                            "id": cid,
                            "label": str(ca.get("label", "CUSTOM_ABILITY")),
                            "name": str(ca.get("name", "Новая способность")),
                            "description": str(ca.get("description", "")),
                            "prereq_level": int(ca.get("prereq_level", 1)),
                            "prereq_investment": int(ca.get("prereq_investment", 0)),
                            "shape": str(ca.get("shape", "active")),
                            "type_use": 1,
                            "icon": str(ca.get("icon", "mage_Fireball")),
                            "x": cx,
                            "y": cy,
                            "req_1": root_id,
                            "req_2": 0,
                            "cost": float(ca.get("cost", 25)),
                            "cooldown": float(ca.get("cooldown", 15)),
                            "float_1": float(ca.get("damage_mult", 2.0)),
                            "float_2": float(ca.get("hit_count", 2.0)),
                            "base_stats": base_non_zero,
                            "is_custom": True,
                        }
                    )

        id_to_node: dict[int, dict[str, Any]] = {int(n["id"]): n for n in nodes}

        # Собираем raw_desc и все числовые статы (включая Cost и cooldown)
        raw_desc_by_id: dict[int, str] = {}
        full_stats_by_id: dict[int, dict[str, Any]] = {}
        for _, r in school_rows.iterrows():
            nid = int(r["ID"])
            raw_desc_by_id[nid] = tlk_strings.get(int(r["string_description"]), "").strip()
            full_stats_by_id[nid] = {
                "cost": float(r["Cost"]),
                "cooldown": float(r["cooldown"]),
                **{f"float_{fi}": float(r[f"float_{fi}"]) for fi in range(1, 13)},
                **{f"int_{ii}": int(r[f"int_{ii}"]) for ii in range(1, 4)},
                **{f"passive_{pi}": int(r[f"passive_{pi}"]) for pi in range(1, 11)},
            }

        upgrades_by_parent: dict[int, list[int]] = {}
        for n in nodes:
            if int(n["type_use"]) == 4 and int(n["req_1"]) > 0:
                upgrades_by_parent.setdefault(int(n["req_1"]), []).append(int(n["id"]))

        for n in nodes:
            nid = int(n["id"])
            child_ids = upgrades_by_parent.get(nid, [])
            if child_ids and nid in full_stats_by_id:
                merged_stats = dict(full_stats_by_id[nid])
                for cid in child_ids:
                    c_stats = full_stats_by_id.get(cid, {})
                    merged_stats["cost"] = max(
                        0.0, float(merged_stats["cost"]) + float(c_stats.get("cost", 0))
                    )
                    merged_stats["cooldown"] = max(
                        0.0, float(merged_stats["cooldown"]) + float(c_stats.get("cooldown", 0))
                    )
                    for fi in range(1, 13):
                        merged_stats[f"float_{fi}"] = float(
                            merged_stats.get(f"float_{fi}", 0)
                        ) + float(c_stats.get(f"float_{fi}", 0))
                    for ii in range(1, 4):
                        merged_stats[f"int_{ii}"] = int(merged_stats.get(f"int_{ii}", 0)) + int(
                            c_stats.get(f"int_{ii}", 0)
                        )

                up_desc = format_da2_description(raw_desc_by_id.get(nid, ""), merged_stats)
                non_zero_extras = {
                    k: round(float(v), 2) if isinstance(v, float) else int(v)
                    for k, v in merged_stats.items()
                    if (k.startswith("float_") or k.startswith("int_")) and abs(float(v)) > 1e-9
                }
                n["has_upgrades"] = True
                n["upgraded_description"] = up_desc
                n["upgraded_stats"] = {
                    "cost": round(float(merged_stats["cost"]), 1),
                    "cooldown": round(float(merged_stats["cooldown"]), 1),
                    **non_zero_extras,
                }
            else:
                n["has_upgrades"] = False
                n["upgraded_description"] = str(n.get("description", ""))
                n["upgraded_stats"] = {}

        # Ставим улучшения СТРОГО вдоль граней родителя
        for n in nodes:
            req_1 = int(n["req_1"])
            if str(n["shape"]) == "upgrade" and req_1 in id_to_node:
                parent = id_to_node[req_1]
                parent_shape = str(parent["shape"])
                n["is_upgrade"] = True
                n["shape"] = parent_shape
                px = float(parent["x"])
                py = float(parent["y"])
                dx = float(n["x"]) - px
                dy = float(n["y"]) - py
                sx = 1.0 if dx >= 0 else -1.0
                sy = 1.0 if dy >= 0 else -1.0

                if parent_shape == "modal":
                    offset_x = 26.5
                    offset_y = 52
                else:
                    offset_x = 38.0
                    offset_y = 52

                new_x = round(px + sx * offset_x, 1)
                new_y = round(py + sy * offset_y, 1)
                n["x"] = new_x
                n["y"] = new_y
                id_to_coords[int(n["id"])] = (new_x, new_y)
            else:
                n["is_upgrade"] = False

        edges: list[dict[str, float]] = []
        for n in nodes:
            if bool(n.get("is_upgrade")):
                continue
            for req_id in (int(n["req_1"]), int(n["req_2"])):
                if req_id and req_id in id_to_coords:
                    x1, y1 = id_to_coords[req_id]
                    edges.append(
                        {
                            "x1": x1,
                            "y1": y1,
                            "x2": float(n["x"]),
                            "y2": float(n["y"]),
                        }
                    )

        root_str_id = int(root_row["string_name"]) or int(gui_info.get("string_name", 0))
        root_loc_name = tlk_strings.get(root_str_id, "").strip()
        fallback_title = (
            str(root_row["Label"]).replace(class_prefix, "").replace("_ROOT", "").replace("_", " ")
        )

        trees.append(
            {
                "root_id": root_id,
                "gui_type_id": gui_type_id,
                "is_spec": is_spec,
                "school_prefix": school_prefix,
                "title": root_loc_name if root_loc_name else fallback_title,
                "root_icon": str(root_row["icon"]).strip(),
                "nodes": nodes,
                "edges": edges,
            }
        )

    return trees


_CACHE_LOCK = threading.Lock()
_CACHED_TEMPLATES: dict[str, list[dict[str, Any]]] | None = None
_USER_TREES_CACHE: dict[tuple[int, str], list[dict[str, Any]]] = {}
_CACHE_FILE = Path(__file__).resolve().parent.parent / "data" / "cache" / "cache_trees.json"


def _is_disk_cache_fresh() -> bool:
    if not _CACHE_FILE.exists():
        return False
    cache_mtime = _CACHE_FILE.stat().st_mtime
    data_dir = _CACHE_FILE.parent
    for sub in ("gda", "tlk"):
        sub_dir = data_dir / sub
        if sub_dir.exists():
            for f in sub_dir.rglob("*"):
                if f.is_file() and f.stat().st_mtime > cache_mtime:
                    return False
    return True


def _get_cached_base_templates() -> dict[str, list[dict[str, Any]]]:
    """Читает готовый JSON-кэш или один раз парсит Excel/XML и сохраняет на диск."""
    global _CACHED_TEMPLATES
    if _CACHED_TEMPLATES is not None:
        return _CACHED_TEMPLATES
    with _CACHE_LOCK:
        if _CACHED_TEMPLATES is not None:
            return _CACHED_TEMPLATES
        if _is_disk_cache_fresh():
            try:
                _CACHED_TEMPLATES = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
                return _CACHED_TEMPLATES
            except Exception:
                pass

        _CACHED_TEMPLATES = {class_key: build_class_trees(class_key) for class_key in CLASS_META}
        try:
            _CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            _CACHE_FILE.write_text(
                json.dumps(_CACHED_TEMPLATES, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
    return _CACHED_TEMPLATES


def invalidate_user_trees_cache(user_id: int) -> None:
    """Сбрасывает RAM-кэш деревьев пользователя при добавлении/изменении его способностей."""
    for key in list(_USER_TREES_CACHE.keys()):
        if key[0] == user_id:
            _USER_TREES_CACHE.pop(key, None)


def _seed_user_abilities_worker(user_id: int) -> None:
    """Базовые способности кампании отдаются из общего кэша без дублирования в БД."""
    invalidate_user_trees_cache(user_id)


def schedule_user_abilities_seed(user_id: int) -> None:
    """Базовые способности кампании не требуют записи в БД при регистрации."""
    return None


def build_user_class_trees(
    user_id: int,
    class_key: str,
    module_uid: str = "campaign",
    lang: str = "ru",
) -> list[dict[str, Any]]:
    """Возвращает деревья класса для выбранного модуля (общий кэш + дельта пользователя из БД)."""
    import copy

    norm_lang = "en" if str(lang).strip().lower() == "en" else "ru"
    safe_module = (module_uid or "campaign").strip() or "campaign"
    cache_key = (user_id, f"{class_key}:{safe_module}:{norm_lang}")
    if cache_key in _USER_TREES_CACHE:
        return _USER_TREES_CACHE[cache_key]

    meta = CLASS_META.get(class_key, CLASS_META["mage"])
    class_prefix = str(meta["prefix"])

    base_tpls = copy.deepcopy(_get_cached_base_templates().get(class_key, []))

    with SessionLocal() as session:
        stmt = (
            select(UserAbilityModel)
            .where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.class_key == class_key,
                UserAbilityModel.module_uid.in_(["campaign", safe_module]),
            )
            .order_by(UserAbilityModel.ability_id.asc())
        )
        db_rows = list(session.scalars(stmt).all())

    overrides_by_id: dict[int, UserAbilityModel] = {}
    for r in db_rows:
        if r.ability_id not in overrides_by_id or r.module_uid == safe_module:
            overrides_by_id[int(r.ability_id)] = r

    tlk_target = load_tlk_strings(norm_lang) if norm_lang == "en" else {}

    def _localize_base_node(nd: dict[str, Any]) -> None:
        if norm_lang != "en":
            return
        rf = nd.get("raw_fields") or {}
        s_name = int(rf.get("string_name") or 0)
        s_desc = int(rf.get("string_description") or 0)
        if s_name and tlk_target.get(s_name):
            nd["name"] = tlk_target[s_name].strip()
        if s_desc and tlk_target.get(s_desc):
            raw_en_desc = tlk_target[s_desc].strip()
            nd["description"] = raw_en_desc
            if nd.get("has_upgrades") and nd.get("upgraded_stats"):
                nd["upgraded_description"] = format_da2_description(
                    raw_en_desc, nd["upgraded_stats"], lang="en"
                )
            else:
                nd["upgraded_description"] = raw_en_desc

    trees: list[dict[str, Any]] = []
    seen_school_prefixes: set[str] = set()

    for school in base_tpls:
        spref = str(school["school_prefix"])
        seen_school_prefixes.add(spref)
        merged_nodes: list[dict[str, Any]] = []

        for base_nd in school.get("nodes") or []:
            nid = int(base_nd["id"])
            ov = overrides_by_id.pop(nid, None)
            if ov is not None:
                if ov.is_deleted:
                    continue
                nd = ov.to_node_dict()
                if not ov.is_custom and ov.module_uid == "campaign":
                    _localize_base_node(nd)
                merged_nodes.append(nd)
            else:
                _localize_base_node(base_nd)
                merged_nodes.append(base_nd)

        # Добавляем кастомные способности, добавленные пользователем в эту базовую школу
        extra_in_school = [ov for ov in list(overrides_by_id.values()) if ov.school_prefix == spref]
        for ov in extra_in_school:
            overrides_by_id.pop(int(ov.ability_id), None)
            if not ov.is_deleted:
                merged_nodes.append(ov.to_node_dict())

        if not merged_nodes:
            continue

        id_to_coords = {int(n["id"]): (float(n["x"]), float(n["y"])) for n in merged_nodes}
        edges: list[dict[str, float]] = []
        for n in merged_nodes:
            if bool(n.get("is_upgrade")):
                continue
            for req_id in (int(n["req_1"]), int(n["req_2"])):
                if req_id and req_id in id_to_coords:
                    x1, y1 = id_to_coords[req_id]
                    edges.append({"x1": x1, "y1": y1, "x2": float(n["x"]), "y2": float(n["y"])})

        root_nd = next((n for n in merged_nodes if n.get("shape") == "root"), merged_nodes[0])
        if root_nd.get("name"):
            school["title"] = str(root_nd["name"])
        school["nodes"] = merged_nodes
        school["edges"] = edges
        trees.append(school)

    # Добавляем полностью пользовательские ветки / специализации, созданные в модуле
    custom_by_school: dict[str, list[UserAbilityModel]] = {}
    for ov in overrides_by_id.values():
        if not ov.is_deleted and ov.school_prefix not in seen_school_prefixes:
            custom_by_school.setdefault(ov.school_prefix, []).append(ov)

    for spref, s_rows in custom_by_school.items():
        s_rows.sort(key=lambda r: int(r.ability_id))
        root_row = next((r for r in s_rows if r.shape == "root"), s_rows[0])
        c_nodes = [r.to_node_dict() for r in s_rows]
        id_to_coords = {int(n["id"]): (float(n["x"]), float(n["y"])) for n in c_nodes}
        c_edges: list[dict[str, float]] = []
        for n in c_nodes:
            if bool(n.get("is_upgrade")):
                continue
            for req_id in (int(n["req_1"]), int(n["req_2"])):
                if req_id and req_id in id_to_coords:
                    x1, y1 = id_to_coords[req_id]
                    c_edges.append({"x1": x1, "y1": y1, "x2": float(n["x"]), "y2": float(n["y"])})
        root_raw = root_row.raw_fields or {}
        fallback_title = (
            root_row.label.replace(class_prefix, "").replace("_ROOT", "").replace("_", " ")
        )
        trees.append(
            {
                "root_id": int(root_row.ability_id),
                "gui_type_id": int(root_raw.get("gui_type_id") or 0),
                "is_spec": bool(int(root_raw.get("is_spec") or 0)),
                "school_prefix": spref,
                "title": root_row.name if root_row.name else fallback_title,
                "root_icon": root_row.icon,
                "nodes": c_nodes,
                "edges": c_edges,
            }
        )

    _USER_TREES_CACHE[cache_key] = trees
    return trees
