from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from infrastructure.db import Base, SessionLocal, engine
from infrastructure.models import UserAbilityModel

CLASS_META: dict[str, dict[str, Any]] = {
    "mage": {"title": "Маг", "prefix": "MAGE_", "id_min": 300000, "id_max": 399999},
    "warrior": {"title": "Воин", "prefix": "WARRIOR_", "id_min": 100000, "id_max": 199999},
    "rogue": {"title": "Разбойник", "prefix": "ROGUE_", "id_min": 200000, "id_max": 299999},
}


@lru_cache(maxsize=1)
def _get_cached_base_templates() -> dict[str, list[dict[str, Any]]]:
    """Один раз парсит abi_base и держит готовые деревья всех 3 классов в оперативной памяти."""
    return {class_key: build_class_trees(class_key) for class_key in CLASS_META}


def _find_abi_table() -> Path | None:
    base_dir = Path(__file__).resolve().parent.parent
    candidates = [
        base_dir / "data" / "abi_base.csv",
        base_dir / "data" / "abi_base.xlsx",
        base_dir / "data" / "abi_base.xls",
        base_dir / "abi_base.csv",
        base_dir / "abi_base.xlsx",
        base_dir / "data" / "raw" / "abi_base.csv",
        base_dir / "data" / "raw" / "abi_base.xlsx",
    ]
    for p in candidates:
        if p.exists():
            return p
    for p in base_dir.rglob("abi_base.*"):
        if p.suffix.lower() in {".csv", ".xlsx", ".xls"}:
            return p
    return None


def _load_raw_df() -> pd.DataFrame:
    path = _find_abi_table()
    if path is None:
        return pd.DataFrame()
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, low_memory=False)
    else:
        df = pd.read_excel(path)
    if len(df) > 0 and str(df.iloc[0].get("ID", "")).strip().lower() == "int":
        df = df.iloc[1:].reset_index(drop=True)
    return df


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
    """Собирает все школы (деревья) для выбранного класса из abi_base + пользовательские умения."""
    meta = CLASS_META.get(class_key, CLASS_META["mage"])
    class_prefix = str(meta["prefix"])
    id_min = int(meta["id_min"])
    id_max = int(meta["id_max"])

    df = _load_raw_df()
    if df.empty:
        return []

    df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
    df["type_use"] = pd.to_numeric(df.get("type_use", 3), errors="coerce").fillna(3).astype(int)
    df["x"] = pd.to_numeric(df.get("$AFE104A2", 0), errors="coerce").fillna(0).astype(float)
    df["y"] = pd.to_numeric(df.get("$B6FA35E3", 0), errors="coerce").fillna(0).astype(float)
    df["req_1"] = pd.to_numeric(df.get("$B2DE6B6B", 0), errors="coerce").fillna(0).astype(int)
    df["req_2"] = pd.to_numeric(df.get("$99F338A8", 0), errors="coerce").fillna(0).astype(int)
    df["Cost"] = pd.to_numeric(df.get("Cost", 0), errors="coerce").fillna(0).astype(float)
    df["cooldown"] = pd.to_numeric(df.get("cooldown", 0), errors="coerce").fillna(0).astype(float)
    df["float_1"] = pd.to_numeric(df.get("float_1", 0), errors="coerce").fillna(0).astype(float)
    df["float_2"] = pd.to_numeric(df.get("float_2", 0), errors="coerce").fillna(0).astype(float)

    class_df = df[(df["ID"] >= id_min) & (df["ID"] <= id_max)].copy()
    class_df = class_df[~class_df["Label"].str.endswith("_PREREQ", na=False)]
    class_df = class_df[~class_df["Label"].str.contains("_ZONE_", na=False)]
    class_df = class_df[class_df["icon"].fillna("").astype(str).str.strip() != ""]

    roots = class_df[class_df["Label"].str.endswith("_ROOT", na=False)].sort_values("ID")
    trees: list[dict[str, Any]] = []

    for _, root_row in roots.iterrows():
        root_id = int(root_row["ID"])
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

            nodes.append(
                {
                    "id": nid,
                    "label": lbl,
                    "name": pretty_name,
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
                            "is_custom": True,
                        }
                    )

        id_to_node: dict[int, dict[str, Any]] = {int(n["id"]): n for n in nodes}

        # Ставим улучшения строго вдоль граней родителя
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

        school_title = (
            str(root_row["Label"]).replace(class_prefix, "").replace("_ROOT", "").replace("_", " ")
        )
        trees.append(
            {
                "root_id": root_id,
                "school_prefix": school_prefix,
                "title": school_title,
                "root_icon": str(root_row["icon"]).strip(),
                "nodes": nodes,
                "edges": edges,
            }
        )

    return trees


def _seed_user_abilities_worker(user_id: int) -> None:
    """Фоновая задача: быстро записывает базовые способности пользователя пакетным INSERT."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        exists_stmt = (
            select(UserAbilityModel.id).where(UserAbilityModel.user_id == user_id).limit(1)
        )
        if session.execute(exists_stmt).first() is not None:
            return

        templates = _get_cached_base_templates()
        rows_to_insert: list[dict[str, Any]] = []
        for class_key, trees in templates.items():
            for school in trees:
                school_prefix = str(school["school_prefix"])
                for node in school["nodes"]:
                    rows_to_insert.append(
                        {
                            "user_id": user_id,
                            "ability_id": int(node["id"]),
                            "class_key": class_key,
                            "school_prefix": school_prefix,
                            "label": str(node["label"]),
                            "name": str(node["name"]),
                            "shape": str(node["shape"]),
                            "is_upgrade": bool(node.get("is_upgrade", False)),
                            "type_use": int(node["type_use"]),
                            "icon": str(node["icon"]),
                            "x": float(node["x"]),
                            "y": float(node["y"]),
                            "req_1": int(node["req_1"]),
                            "req_2": int(node["req_2"]),
                            "cost": float(node["cost"]),
                            "cooldown": float(node["cooldown"]),
                            "float_1": float(node["float_1"]),
                            "float_2": float(node["float_2"]),
                            "is_custom": bool(node.get("is_custom", False)),
                        }
                    )

        if rows_to_insert:
            session.execute(insert(UserAbilityModel), rows_to_insert)
            session.commit()


def schedule_user_abilities_seed(user_id: int) -> None:
    """Запускает наполнение БД пользователя
    в отдельном фоновом потоке без блокировки сайта."""
    thread = threading.Thread(
        target=_seed_user_abilities_worker,
        args=(user_id,),
        daemon=True,
    )
    thread.start()


def ensure_user_abilities_seeded(session: Session, user_id: int) -> None:
    """Если у пользователя ещё нет записей в user_abilities,
    один раз загружает все 3 класса из abi_base."""
    Base.metadata.create_all(bind=engine)
    exists_stmt = select(UserAbilityModel.id).where(UserAbilityModel.user_id == user_id).limit(1)
    if session.execute(exists_stmt).first() is not None:
        return

    records: list[UserAbilityModel] = []
    for class_key in CLASS_META:
        trees = build_class_trees(class_key)
        for school in trees:
            school_prefix = str(school["school_prefix"])
            for node in school["nodes"]:
                records.append(
                    UserAbilityModel(
                        user_id=user_id,
                        ability_id=int(node["id"]),
                        class_key=class_key,
                        school_prefix=school_prefix,
                        label=str(node["label"]),
                        name=str(node["name"]),
                        shape=str(node["shape"]),
                        is_upgrade=bool(node.get("is_upgrade", False)),
                        type_use=int(node["type_use"]),
                        icon=str(node["icon"]),
                        x=float(node["x"]),
                        y=float(node["y"]),
                        req_1=int(node["req_1"]),
                        req_2=int(node["req_2"]),
                        cost=float(node["cost"]),
                        cooldown=float(node["cooldown"]),
                        float_1=float(node["float_1"]),
                        float_2=float(node["float_2"]),
                        is_custom=bool(node.get("is_custom", False)),
                    )
                )

    if records:
        session.add_all(records)
        session.commit()


def build_user_class_trees(user_id: int, class_key: str) -> list[dict[str, Any]]:
    """Читает деревья из БД пользователя; если фоновая запись ещё идёт — отдаёт мгновенный кэш."""
    meta = CLASS_META.get(class_key, CLASS_META["mage"])
    class_prefix = str(meta["prefix"])

    with SessionLocal() as session:
        stmt = (
            select(UserAbilityModel)
            .where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.class_key == class_key,
            )
            .order_by(UserAbilityModel.ability_id.asc())
        )
        rows = list(session.scalars(stmt).all())

    if not rows:
        # Запускаем фоновый посев (если ещё не запущен) и сразу отдаём кэш из RAM без ожидания
        schedule_user_abilities_seed(user_id)
        return _get_cached_base_templates().get(class_key, [])

    by_school: dict[str, list[UserAbilityModel]] = {}
    for row in rows:
        by_school.setdefault(row.school_prefix, []).append(row)

    trees: list[dict[str, Any]] = []
    for school_prefix, school_rows in by_school.items():
        root_row = next((r for r in school_rows if r.shape == "root"), school_rows[0])
        nodes = [r.to_node_dict() for r in school_rows]
        id_to_coords = {int(n["id"]): (float(n["x"]), float(n["y"])) for n in nodes}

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

        school_title = (
            root_row.label.replace(class_prefix, "").replace("_ROOT", "").replace("_", " ")
        )
        trees.append(
            {
                "root_id": int(root_row.ability_id),
                "school_prefix": school_prefix,
                "title": school_title,
                "root_icon": root_row.icon,
                "nodes": nodes,
                "edges": edges,
            }
        )

    return trees
