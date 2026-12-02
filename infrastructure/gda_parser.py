"""Парсер abi_*.xls(x) (Excel Dragon Age, 115 столбцов) → список Ability."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

from domain.ability import Ability

_FIELD_MAP: dict[str, str] = {
    # Блок 1: Идентификация
    "ID": "id",
    "Label": "label",
    "string_name": "name_strref",
    "string_description": "desc_strref",
    "icon": "icon",
    # Блок 2: Дерево
    "$B2DE6B6B": "parent_1",
    "$99F338A8": "parent_2",
    "$80E809E9": "parent_3",
    "$0CA45F1D": "branch_prereq",
    "prereq_investment": "prereq_investment",
    "prereq_level": "prereq_level",
    "$AFE104A2": "tree_x",
    "$B6FA35E3": "tree_y",
    "upgrade_1": "upgrade_1",
    "upgrade_2": "upgrade_2",
    "upgrade_3": "upgrade_3",
    "upgrade_4": "upgrade_4",
    # Блок 3: Тип и стоимость
    "flags": "flags",
    "type_category": "type_category",
    "$C04C7DA3": "type_cost",
    "type_use": "type_use",
    "Cost": "cost",
    "cooldown": "cooldown",
    "cooldown_group": "cooldown_group",
    # Блок 3: Таргетинг
    "target_type": "target_type",
    "target_auto": "target_auto",
    "target_range": "target_range",
    "projectile": "projectile",
    "projectile_secondary": "projectile_secondary",
    "aoe_primary": "aoe_primary",
    "aoe_secondary": "aoe_secondary",
    # Блок 4: Анимация
    "Animation": "animation",
    "animation_base": "animation_base",
    "animation_override": "animation_override",
    "draw_weapon": "draw_weapon",
    "weapon_trail": "weapon_trail",
    "ai_threat": "ai_threat",
    # Блок 4: Скрипт
    "Script": "script",
    "$CAC62EDA": "script_flag_1",
    "$7F8EACFE": "script_flag_2",
    # Блок 5: Эффекты
    "effect_1": "effect_1",
    "effect_2": "effect_2",
    "effect_3": "effect_3",
    "effect_4": "effect_4",
    "effect_5": "effect_5",
    "effect_6": "effect_6",
    "effect_7": "effect_7",
    "effect_8": "effect_8",
    "effect_9": "effect_9",
    "effect_10": "effect_10",
    # Блок 5: Пассивки
    "passive_1": "passive_1",
    "passive_2": "passive_2",
    "passive_3": "passive_3",
    "passive_4": "passive_4",
    "passive_5": "passive_5",
    "passive_6": "passive_6",
    "passive_7": "passive_7",
    "passive_8": "passive_8",
    "passive_9": "passive_9",
    "passive_10": "passive_10",
    # Блок 5: Float-параметры
    "float_1": "damage_mult",
    "float_2": "hit_count",
    "float_3": "duration",
    "float_4": "float_4",
    "float_5": "modifier_pct",
    "float_6": "float_6",
    "float_7": "float_7",
    "float_8": "float_8",
    "float_9": "float_9",
    "float_10": "float_10",
    "float_11": "float_11",
    "float_12": "float_12",
    # Блок 5: Int-параметры
    "int_1": "element_type",
    "int_2": "combo_strike",
    "int_3": "max_targets",
    # Блок 6: Звук
    "$A3229E72": "sound_bank",
    "$47AEAB21": "sound_event",
}

_STRING_FIELDS = {
    "label",
    "icon",
    "animation_base",
    "animation_override",
    "script",
    "sound_bank",
    "sound_event",
}
_BOOL_FIELDS = {"target_auto", "script_flag_1", "script_flag_2"}
_FLOAT_FIELDS = {
    "damage_mult",
    "hit_count",
    "duration",
    "float_4",
    "modifier_pct",
    "float_6",
    "float_7",
    "float_8",
    "float_9",
    "float_10",
    "float_11",
    "float_12",
    "cost",
    "cooldown",
    "ai_threat",
}


def parse_xls(filepath: str | Path) -> list[Ability]:
    """Читает .xls или .xlsx (115 столбцов)."""
    path = Path(filepath)
    suffix = path.suffix.lower()
    if suffix == ".xls":
        return _parse_old_xls(path)
    return _parse_xlsx(path)


def _parse_xlsx(path: Path) -> list[Ability]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active

    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if header_row is None:
        wb.close()
        raise ValueError("Файл пустой")

    col_index: dict[str, int] = {}
    for idx, cell_val in enumerate(header_row):
        name = str(cell_val or "").strip()
        if name:
            col_index[name] = idx

    if "ID" not in col_index:
        wb.close()
        raise ValueError("Колонка 'ID' не найдена")

    # Пропускаем вторую строку (типы колонок)
    next(rows_iter, None)

    abilities: list[Ability] = []
    empty_streak = 0

    for row_vals in rows_iter:
        id_idx = col_index["ID"]
        raw_id = str(
            row_vals[id_idx] if id_idx < len(row_vals) and row_vals[id_idx] is not None else ""
        ).strip()
        if not raw_id:
            empty_streak += 1
            if empty_streak > 20:
                break
            continue

        empty_streak = 0
        values: dict[str, Any] = {}
        for excel_col, field in _FIELD_MAP.items():
            col = col_index.get(excel_col)
            if col is None or col >= len(row_vals):
                continue
            cell_val = row_vals[col]
            raw = str(cell_val if cell_val is not None else "").strip()

            if not raw:
                values[field] = _default_for(field)
            elif field in _STRING_FIELDS:
                values[field] = raw
            elif field in _BOOL_FIELDS:
                values[field] = raw == "1"
            elif field in _FLOAT_FIELDS:
                values[field] = float(raw.replace(",", "."))
            else:
                try:
                    values[field] = int(raw)
                except ValueError:
                    values[field] = int(float(raw.replace(",", ".")))

        try:
            abilities.append(Ability(**values))
        except TypeError as e:
            print(f"Warning: row ID={raw_id}: {e}")

    wb.close()
    return abilities


def _parse_old_xls(path: Path) -> list[Ability]:
    import xlrd

    wb = xlrd.open_workbook(str(path))
    sheet = wb.sheet_by_index(0)

    headers: dict[str, int] = {}
    for c in range(sheet.ncols):
        name = str(sheet.cell_value(0, c)).strip()
        if name:
            headers[name] = c

    if "ID" not in headers:
        raise ValueError("Колонка 'ID' не найдена")

    abilities: list[Ability] = []

    for row in range(2, sheet.nrows):
        raw_id = str(sheet.cell_value(row, headers["ID"])).strip()
        if not raw_id or raw_id in ("0.0", "0"):
            continue

        values: dict[str, Any] = {}
        for excel_col, field in _FIELD_MAP.items():
            col = headers.get(excel_col)
            if col is None:
                continue
            raw = str(sheet.cell_value(row, col)).strip()

            if not raw or raw in ("0.0", "0", ""):
                values[field] = _default_for(field)
            elif field in _STRING_FIELDS:
                values[field] = raw
            elif field in _BOOL_FIELDS:
                values[field] = raw in ("1", "1.0")
            elif field in _FLOAT_FIELDS:
                values[field] = float(raw.replace(",", "."))
            else:
                try:
                    values[field] = int(float(raw.replace(",", ".")))
                except ValueError:
                    values[field] = _default_for(field)

        try:
            abilities.append(Ability(**values))
        except TypeError as e:
            print(f"Warning: row ID={raw_id}: {e}")

    return abilities


def _default_for(field: str) -> Any:
    if field in _STRING_FIELDS:
        return ""
    if field in _BOOL_FIELDS:
        return False
    if field in _FLOAT_FIELDS:
        return 0.0
    return 0


def find_abi_table() -> Path | None:
    """Ищет таблицу abi_base в корне проекта и в папке data/."""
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


def _read_gda_table(path: Path) -> pd.DataFrame:
    """Читает бинарный .gda напрямую или таблицу .xlsx (убирая строку типов BioWare)."""
    if path.suffix.lower() == ".gda":
        from infrastructure.gda_reader import read_gda_to_dataframe

        return read_gda_to_dataframe(path)

    df = pd.read_excel(path, engine="openpyxl")
    if len(df) > 0 and str(df.iloc[0].get("ID", "")).strip().lower() == "int":
        df = df.iloc[1:].reset_index(drop=True)
    return df


def _find_all_gda_tables(prefix_or_keyword: str, sub_folder: str | None = None) -> list[Path]:
    """Ищет все .gda и .xlsx файлы по подпапке или ключевому слову в data/gda/."""
    base_dir = Path(__file__).resolve().parent.parent
    gda_dir = base_dir / "data" / "gda"
    if not gda_dir.exists():
        return []

    found: list[Path] = []
    exts = (".gda", ".xlsx")

    if sub_folder and (gda_dir / sub_folder).exists():
        for ext in exts:
            for p in sorted((gda_dir / sub_folder).rglob(f"*{ext}")):
                if p.is_file() and not p.name.startswith("~$") and p not in found:
                    found.append(p)

    for ext in exts:
        for p in sorted(gda_dir.rglob(f"*{prefix_or_keyword}*{ext}")):
            if p.is_file() and not p.name.startswith("~$") and p not in found:
                found.append(p)

    # Сначала базовые таблицы ('base'), затем DLC/дополнения;
    # при совпадении имени .gda приоритетнее .xlsx
    found.sort(
        key=lambda p: (
            0 if "base" in p.stem.lower() else 1,
            p.stem.lower(),
            0 if p.suffix.lower() == ".gda" else 1,
        )
    )
    return found


def load_abi_base_df() -> pd.DataFrame:
    """Загружает и объединяет все таблицы способностей (abi_base, abi_eye и т.д.) из data/gda/."""
    files = _find_all_gda_tables("abi_", sub_folder="abilities")
    if not files:
        return pd.DataFrame()

    frames: list[pd.DataFrame] = []
    for path in files:
        try:
            df = _read_gda_table(path)
            if not df.empty and "ID" in df.columns:
                frames.append(df)
        except Exception:
            continue

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    combined["_num_id"] = pd.to_numeric(combined["ID"], errors="coerce")
    combined = combined.dropna(subset=["_num_id"]).drop_duplicates(subset=["_num_id"], keep="last")
    return combined.drop(columns=["_num_id"]).reset_index(drop=True)


def _find_gda_by_keyword(keyword: str) -> Path | None:
    base_dir = Path(__file__).resolve().parent.parent
    gda_dir = base_dir / "data" / "gda"
    search_dirs = [gda_dir, base_dir / "data"]
    for d in search_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob(f"*{keyword}*")):
            if p.suffix.lower() in {".csv", ".xlsx", ".xls"}:
                return p
    return None


@lru_cache(maxsize=1)
def load_passive_abilities_map() -> dict[int, dict[str, Any]]:
    """Динамически объединяет {passive_id: {'property': int, 'modifier': float}}
    из всех passive_abilities.*."""
    files = _find_all_gda_tables("passive", sub_folder="passives")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns or "property" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        df["property"] = pd.to_numeric(df["property"], errors="coerce").fillna(0).astype(int)
        df["modifier"] = (
            pd.to_numeric(df["modifier"], errors="coerce").fillna(0.0).astype(float)
            if "modifier" in df.columns
            else 0.0
        )

        for _, r in df.iterrows():
            pid = int(r["ID"])
            if pid > 0:
                result[pid] = {
                    "property": int(r["property"]),
                    "modifier": float(r["modifier"]),
                }
    return result


@lru_cache(maxsize=1)
def load_effects_map() -> dict[int, dict[str, Any]]:
    """Динамически объединяет {effect_id: {'label': str, 'name_strref': int, 'desc_strref': int}}
    из всех effects_*."""
    files = _find_all_gda_tables("effect", sub_folder="effects")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        df["string_name"] = (
            pd.to_numeric(df["string_name"], errors="coerce").fillna(0).astype(int)
            if "string_name" in df.columns
            else 0
        )
        df["$1ABD6665"] = (
            pd.to_numeric(df["$1ABD6665"], errors="coerce").fillna(0).astype(int)
            if "$1ABD6665" in df.columns
            else 0
        )

        for _, r in df.iterrows():
            eid = int(r["ID"])
            if eid > 0:
                result[eid] = {
                    "label": str(r["Label"]).strip() if "Label" in df.columns else "",
                    "name_strref": int(r["string_name"]),
                    "desc_strref": int(r["$1ABD6665"]),
                }
    return result


@lru_cache(maxsize=1)
def load_properties_map() -> dict[int, dict[str, Any]]:
    """Динамически объединяет {property_id: {'stat': str, 'name_strref': int}}
    из всех properties.*."""
    files = _find_all_gda_tables("propert", sub_folder="properties")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or "ID" not in df.columns:
            continue

        df["ID"] = pd.to_numeric(df["ID"], errors="coerce").fillna(-1).astype(int)
        str_col = "string_name" if "string_name" in df.columns else "NameStrId"
        label_col = "Label" if "Label" in df.columns else "Stat"
        df[str_col] = (
            pd.to_numeric(df[str_col], errors="coerce").fillna(0).astype(int)
            if str_col in df.columns
            else 0
        )

        for _, r in df.iterrows():
            pid = int(r["ID"])
            if pid > 0:
                result[pid] = {
                    "stat": str(r.get(label_col, "")).strip(),
                    "name_strref": int(r[str_col]),
                }
    return result


@lru_cache(maxsize=1)
def load_guitypes_list() -> list[dict[str, int]]:
    """Загружает список веток и специализаций из data/gda/guitypes/guitypes*.xlsx."""
    files = _find_all_gda_tables("guitypes", sub_folder="guitypes")
    if not files:
        return []

    def _as_int(val: Any, default: int = 0) -> int:
        try:
            if val is None or (isinstance(val, float) and val != val):
                return default
            s = str(val).strip()
            return int(float(s)) if s else default
        except (TypeError, ValueError):
            return default

    rows_out: list[dict[str, int]] = []
    for fpath in files:
        df = _read_gda_table(fpath)
        if df.empty or "ID" not in df.columns:
            continue
        for _, r in df.iterrows():
            gid = _as_int(r.get("ID"), 0)
            if gid <= 0:
                continue
            rows_out.append(
                {
                    "id": gid,
                    "string_name": _as_int(r.get("string_name"), 0),
                    "prerequisite": _as_int(r.get("prerequisite"), 0),
                    "root": _as_int(r.get("root"), 0),
                    "visible": _as_int(r.get("$12333E6C"), 1),
                    "isspec": _as_int(r.get("isspec"), 0),
                }
            )
    rows_out.sort(key=lambda x: x["id"])
    return rows_out


@lru_cache(maxsize=1)
def load_persistent_map() -> dict[int, dict[str, Any]]:
    """Загружает справочник областей действия
    {id: {'shape_type', 'radius', 'param_2'}} из persistent.*."""
    files = _find_all_gda_tables("persistent", sub_folder="persistent")
    result: dict[int, dict[str, Any]] = {}

    for path in files:
        try:
            df = _read_gda_table(path)
        except Exception:
            continue
        if df.empty or len(df.columns) < 3:
            continue

        cols = list(df.columns)
        id_col = "ID" if "ID" in df.columns else cols[0]
        type_col = "SHAPE" if "SHAPE" in df.columns else cols[1]
        rad_col = "$AD5FB9F8" if "$AD5FB9F8" in df.columns else cols[2]
        p2_col = "$8672EA3B" if "$8672EA3B" in df.columns else (cols[3] if len(cols) > 3 else None)

        df[id_col] = pd.to_numeric(df[id_col], errors="coerce").fillna(-1).astype(int)
        df[type_col] = pd.to_numeric(df[type_col], errors="coerce").fillna(1).astype(int)
        df[rad_col] = pd.to_numeric(df[rad_col], errors="coerce").fillna(0.0).astype(float)
        if p2_col:
            df[p2_col] = pd.to_numeric(df[p2_col], errors="coerce").fillna(0.0).astype(float)

        for _, r in df.iterrows():
            aid = int(r[id_col])
            if aid > 0:
                result[aid] = {
                    "id": aid,
                    "shape_type": int(r[type_col]),
                    "radius": round(float(r[rad_col]), 2),
                    "param_2": round(float(r[p2_col]), 2) if p2_col else 0.0,
                }
    return result
