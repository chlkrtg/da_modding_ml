"""Сервисный слой Профиля пользователя, персонажей и импорта сохранений .das."""

from __future__ import annotations

from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from domain.ability_tree import CLASS_META
from domain.i18n import get_translator
from domain.validators import validate_password
from infrastructure.bioware import DA2_STAT_NAMES, parse_das_save
from infrastructure.models import EquipmentItemModel
from infrastructure.repositories import SqlAlchemyProfileRepository
from services.item_catalog_service import resolve_uti_presentation

STAT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "prof_grp_primary",
        ("Strength", "Dexterity", "Magic", "Cunning", "Willpower", "Constitution"),
    ),
    (
        "prof_grp_combat",
        (
            "Health",
            "Mana",
            "Attack_Absolute",
            "Defense_Absolute",
            "Armor_Scaled",
            "Critical_Hit_Chance_Bonus",
            "Damage_Critical_Bonus_Factor",
            "Animation_Speed_Modifier",
            "Damage_Physical_Bonus_Factor",
            "Damage_Ability_Bonus_Factor",
            "Damage_Resistance",
            "Magic_Resistance",
            "Force_Resistance",
        ),
    ),
    (
        "prof_grp_resist",
        (
            "Fire_Resistance_Scaled",
            "Cold_Resistance_Scaled",
            "Electricity_Resistance_Scaled",
            "Nature_Resistance_Scaled",
            "Spirit_Resistance_Scaled",
        ),
    ),
    (
        "prof_grp_elem",
        (
            "Damage_Fire_Bonus_Factor",
            "Damage_Cold_Bonus_Factor",
            "Damage_Electricity_Bonus_Factor",
            "Damage_Nature_Bonus_Factor",
            "Damage_Spirit_Bonus_Factor",
        ),
    ),
)


def build_default_character_stats(class_key: str = "mage", level: int = 1) -> dict[str, Any]:
    """Формирует начальный набор всех 59 статов DA2 для нового героя."""
    stats: dict[str, Any] = {
        name: {"base": 0.0, "modifier": 0.0, "current": 0.0} for name in DA2_STAT_NAMES
    }
    presets = {
        "warrior": {
            "Strength": 16.0,
            "Constitution": 14.0,
            "Willpower": 12.0,
            "Health": 140.0,
            "Mana": 110.0,
            "Primary_Attribute": 1.0,
        },
        "mage": {
            "Magic": 16.0,
            "Willpower": 14.0,
            "Constitution": 11.0,
            "Health": 100.0,
            "Mana": 150.0,
            "Primary_Attribute": 2.0,
        },
        "rogue": {
            "Dexterity": 16.0,
            "Cunning": 14.0,
            "Constitution": 11.0,
            "Health": 110.0,
            "Mana": 120.0,
            "Primary_Attribute": 3.0,
        },
    }
    for k in ("Strength", "Dexterity", "Magic", "Cunning", "Willpower", "Constitution"):
        stats[k]["base"] = 10.0
        stats[k]["current"] = 10.0
    for k, val in presets.get(class_key, presets["mage"]).items():
        stats[k]["base"] = val
        stats[k]["current"] = val
    stats["Level"]["base"] = float(level)
    stats["Level"]["current"] = float(level)
    return stats


class ProfileService:
    """Оркестратор профиля пользователя, героев и импорта сохранений DA2."""

    def __init__(self, repo: SqlAlchemyProfileRepository) -> None:
        self._repo = repo

    def get_page_context(self, user_id: int, lang: str = "ru") -> dict[str, Any]:
        """Собирает данные для страницы /profile."""
        tr = get_translator(lang)
        self._repo.schedule_items_sync(user_id)
        counts = self._repo.get_summary_counts(user_id)
        chars_data = self._repo.list_characters(user_id)

        mod_names = counts["mod_names"]
        ab_names = counts["ab_names"]
        items_count = counts["items_count"]
        lvl_lbl = tr["prof_lvl_short"]
        char_lines = [
            (
                f"{c['name']} · {tr.get('prof_class_' + c['class_key'], c['class_key'])}"
                f" ({lvl_lbl} {c['level']})"
            )
            for c in chars_data
        ]

        summary_data: dict[str, Any] = {
            "mods_count": counts["mods_count"],
            "custom_abilities_count": counts["custom_abilities_count"],
            "characters_count": len(chars_data),
            "items_count": items_count,
            "details": {
                "mods": mod_names if mod_names else [tr["prof_sum_no_mods"]],
                "abilities": ab_names if ab_names else [tr["prof_sum_no_abs"]],
                "characters": char_lines if char_lines else [tr["prof_sum_no_chars"]],
                "items": [
                    tr["prof_sum_items_cnt"].format(count=items_count),
                    tr["prof_sum_items_sync"],
                ],
            },
        }
        return {
            "class_meta": CLASS_META,
            "stat_groups": STAT_GROUPS,
            "characters": chars_data,
            "summary": summary_data,
        }

    def change_password(
        self,
        user_id: int,
        old_pass: str,
        new_pass: str,
        confirm_pass: str,
        lang: str = "ru",
    ) -> tuple[bool, str]:
        """Проверяет и обновляет пароль пользователя."""
        tr = get_translator(lang)
        ok_pass, _ = validate_password(new_pass)
        if not ok_pass:
            return False, tr["prof_pwd_short"]
        if new_pass != confirm_pass:
            return False, tr["prof_pwd_mismatch"]
        if old_pass == new_pass:
            return False, tr["prof_pwd_same"]

        current_hash = self._repo.get_user_password_hash(user_id)
        if current_hash is None or not check_password_hash(current_hash, old_pass):
            return False, tr["prof_pwd_wrong"]

        self._repo.update_user_password_hash(user_id, generate_password_hash(new_pass))
        return True, tr["prof_pwd_ok"]

    def create_character(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Создаёт нового героя вручную."""
        name = str(payload.get("name") or "Хоук").strip() or "Хоук"
        class_key = str(payload.get("class_key") or "mage").strip()
        if class_key not in CLASS_META:
            class_key = "mage"
        level = max(1, min(50, int(payload.get("level") or 1)))

        stats = build_default_character_stats(class_key=class_key, level=level)
        incoming_stats = payload.get("stats")
        if isinstance(incoming_stats, dict):
            for s_name, s_val in incoming_stats.items():
                if s_name in stats:
                    raw_num = s_val.get("base") if isinstance(s_val, dict) else s_val
                    num = max(-9999.0, min(9999.0, round(float(raw_num or 0.0), 2)))
                    stats[s_name] = {"base": num, "modifier": 0.0, "current": num}

        data = {
            "name": name,
            "class_key": class_key,
            "level": level,
            "attributes": stats,
            "learned_abilities": [],
            "equipped_items": {},
            "source_save": "manual",
        }

        self._repo.schedule_items_sync(user_id)
        return self._repo.create_character(user_id, data)

    def update_character(
        self, user_id: int, char_id: int, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Обновляет характеристики, способности или экипировку героя."""
        char = self._repo.get_character_model(user_id, char_id)
        if char is None:
            return None

        if "name" in payload and str(payload["name"]).strip():
            char.name = str(payload["name"]).strip()
        if "class_key" in payload and str(payload["class_key"]) in CLASS_META:
            char.class_key = str(payload["class_key"])
        if "level" in payload:
            char.level = max(1, min(50, int(payload["level"] or 1)))

        if isinstance(payload.get("stats"), dict):
            merged_stats = dict(char.attributes or {})
            for s_name, s_val in payload["stats"].items():
                if isinstance(s_val, dict):
                    merged_stats[s_name] = {
                        "base": float(s_val.get("base") or 0.0),
                        "modifier": float(s_val.get("modifier") or 0.0),
                        "current": float(s_val.get("current") or s_val.get("base") or 0.0),
                    }
                else:
                    num = max(-9999.0, min(9999.0, round(float(s_val or 0.0), 2)))
                    prev = merged_stats.get(s_name) or {}
                    mod_v = float(prev.get("modifier") or 0.0)
                    merged_stats[s_name] = {"base": num, "modifier": mod_v, "current": num + mod_v}
            char.attributes = merged_stats

        if isinstance(payload.get("equipped_items"), dict):
            char.equipped_items = dict(payload["equipped_items"])
        if isinstance(payload.get("learned_abilities"), list):
            char.learned_abilities = [int(x) for x in payload["learned_abilities"]]

        return self._repo.save_character_model(char)

    def delete_character(self, user_id: int, char_id: int) -> bool:
        """Удаляет героя пользователя."""
        return self._repo.delete_character(user_id, char_id)

    def import_das_save(
        self,
        user_id: int,
        filename: str,
        raw_bytes: bytes,
        include_companions: bool = False,
        lang: str = "ru",
    ) -> dict[str, Any]:
        """Импортирует главного героя, его экипировку (с рунами) и спутников из .das."""
        parsed = parse_das_save(raw_bytes)
        hero = parsed["hero"]
        created: list[dict[str, Any]] = []

        main_char = self._repo.add_character_and_flush(
            user_id,
            {
                "name": str(hero["name"]),
                "class_key": str(hero["class_key"]),
                "level": int(hero["level"]),
                "attributes": dict(hero["stats"]),
                "learned_abilities": list(hero["abilities"]),
                "equipped_items": {},
                "source_save": filename,
            },
        )

        from services.item_catalog_service import get_virtual_base_items

        all_user_items = self._repo.ensure_user_items_synced(user_id)
        db_items_by_key: dict[str, EquipmentItemModel] = {}
        for row in all_user_items:
            if row.item_tag:
                db_items_by_key[row.item_tag.lower()] = row
            raw_rf = row.raw_fields or {}
            resref_rf = str(raw_rf.get("resref") or "").strip().lower()
            if resref_rf:
                db_items_by_key[resref_rf] = row

        virtual_by_key: dict[str, dict[str, Any]] = {}
        for v_it in get_virtual_base_items():
            v_tag = str(v_it.get("item_tag") or "").strip().lower()
            if v_tag:
                virtual_by_key[v_tag] = v_it
            v_resref = str((v_it.get("raw_fields") or {}).get("resref") or "").strip().lower()
            if v_resref:
                virtual_by_key[v_resref] = v_it

        equipped_slots: dict[str, int] = {}
        equipped_raw_list = hero.get("equipped_raw") or ()
        for idx_eq, raw_eq in enumerate(equipped_raw_list):
            lookup_key = str(raw_eq.get("resref") or raw_eq.get("tag") or "").strip().lower()
            db_row = db_items_by_key.get(lookup_key) if lookup_key else None
            virt_item = virtual_by_key.get(lookup_key) if lookup_key else None

            base_raw = (
                dict(db_row.raw_fields or {})
                if db_row is not None
                else (dict(virt_item.get("raw_fields") or {}) if virt_item is not None else {})
            )
            base_slot = (
                db_row.slot
                if db_row is not None
                else (str(virt_item.get("slot") or "") if virt_item is not None else "")
            )
            base_name = (
                db_row.name
                if db_row is not None
                else (str(virt_item.get("name") or "") if virt_item is not None else "")
            )
            base_desc = (
                db_row.description
                if db_row is not None
                else (str(virt_item.get("description") or "") if virt_item is not None else "")
            )

            merged_raw: dict[str, Any] = dict(base_raw)
            if not base_raw:
                for k, v in raw_eq.items():
                    if v is not None and v != "" and v != 0 and v != {} and v != ():
                        merged_raw[k] = v
            elif int(raw_eq.get("material") or 0) > 0:
                merged_raw["material"] = int(raw_eq["material"])

            save_item_lvl = int(raw_eq.get("item_level") or 0)
            if save_item_lvl > 0:
                merged_raw["item_level"] = save_item_lvl
            effective_item_lvl = max(1, int(merged_raw.get("item_level") or hero["level"]))

            resolved = resolve_uti_presentation(merged_raw)
            slot_key = str(raw_eq.get("slot_hint") or base_slot or resolved["slot"] or "main_hand")

            socketed_runes: list[dict[str, Any]] = []
            rune_stat_bonuses: dict[str, float] = {}

            for sub_ref in raw_eq.get("subitems") or ():
                sub_key = str(sub_ref).strip().lower()
                r_db = db_items_by_key.get(sub_key)
                r_virt = virtual_by_key.get(sub_key)
                if r_db is None and r_virt is None:
                    continue
                if r_db is not None:
                    rune_name = r_db.name
                    rune_rf = dict(r_db.raw_fields or {})
                else:
                    assert r_virt is not None
                    rune_name = str(r_virt.get("name") or sub_ref)
                    rune_rf = dict(r_virt.get("raw_fields") or {})
                rune_rf["item_level"] = effective_item_lvl
                rune_rf["host_powerscale"] = float(resolved["powerscale"])
                rune_res = resolve_uti_presentation(rune_rf)
                raw_disp = rune_res.get("display_lines") or ()
                rune_lines = [
                    str(ln).strip()
                    for ln in raw_disp
                    if str(ln).strip()
                    and "(Base Item)" not in str(ln)
                    and "(Treasure)" not in str(ln)
                ]
                socketed_runes.append(
                    {
                        "tag": str(sub_ref),
                        "name": rune_name,
                        "lines": rune_lines,
                        "stats": dict(rune_res.get("stat_bonuses") or {}),
                    }
                )
                for r_sk, r_sv in (rune_res.get("stat_bonuses") or {}).items():
                    rune_stat_bonuses[r_sk] = round(
                        rune_stat_bonuses.get(r_sk, 0.0) + float(r_sv or 0.0), 2
                    )

            has_catalog_match = db_row is not None or virt_item is not None
            same_as_catalog = (
                has_catalog_match
                and not socketed_runes
                and int(base_raw.get("item_level") or 1) == effective_item_lvl
                and base_raw.get("properties") == merged_raw.get("properties")
                and int(base_raw.get("material") or 0) == int(merged_raw.get("material") or 0)
            )

            if same_as_catalog:
                if same_as_catalog:
                    if db_row is not None:
                        assigned_item_id = int(db_row.id)
                    else:
                        assert virt_item is not None
                        assigned_item_id = int(virt_item["id"])
            else:
                merged_raw["base_type_name"] = resolved["base_type_name"]
                merged_raw["material_name"] = resolved["material_name"]
                merged_raw["material_color"] = resolved["material_color"]
                merged_raw["item_level"] = int(resolved["item_level"])
                merged_raw["level_req"] = int(resolved["level_req"])
                merged_raw["is_scalable"] = bool(resolved["is_scalable"])
                merged_raw["powerscale"] = float(resolved["powerscale"])
                merged_raw["base_speed"] = float(resolved["base_speed"])
                merged_raw["base_item_id"] = int(resolved["base_item_id"])
                merged_raw["is_unique"] = bool(resolved["is_unique"])
                merged_raw["scalable_props"] = resolved["scalable_props"]
                merged_raw["display_lines"] = resolved["display_lines"]
                if socketed_runes:
                    merged_raw["socketed_runes"] = socketed_runes

                combined_stats = dict(resolved["stat_bonuses"])
                for r_sk, r_sv in rune_stat_bonuses.items():
                    combined_stats[r_sk] = round(combined_stats.get(r_sk, 0.0) + r_sv, 2)

                item_name = base_name or lookup_key or str(resolved["base_type_name"])
                save_tag = f"{lookup_key or 'save_item'}_save_{idx_eq}"
                existing_save = db_items_by_key.get(save_tag.lower())

                item_row = self._repo.upsert_save_equipment_item(
                    user_id,
                    existing_save,
                    {
                        "item_tag": save_tag,
                        "name": item_name,
                        "slot": slot_key,
                        "item_type": resolved["base_type_name"],
                        "level_req": int(resolved["level_req"]),
                        "icon": resolved["icon"],
                        "description": base_desc,
                        "stats": combined_stats,
                        "raw_fields": merged_raw,
                    },
                )
                db_items_by_key[save_tag.lower()] = item_row
                assigned_item_id = int(item_row.id)

            if slot_key == "ring_1" and "ring_1" in equipped_slots:
                slot_key = "ring_2"
            equipped_slots[slot_key] = assigned_item_id

        main_char.equipped_items = equipped_slots
        created.append(self._repo.save_character_model(main_char))

        tr = get_translator(lang)
        companions_list = parsed.get("companions") or ()
        if include_companions:
            for comp in companions_list:
                c_stats = dict(comp.get("stats") or {})
                c_cls_id = int((c_stats.get("CurrentClass") or {}).get("base") or 1)
                c_cls = {1: "warrior", 2: "rogue", 3: "mage"}.get(c_cls_id, "warrior")
                empty_abs: list[int] = []
                comp_char = self._repo.add_character_and_flush(
                    user_id,
                    {
                        "name": str(comp.get("name") or "Companion"),
                        "class_key": c_cls,
                        "level": int(comp.get("level") or hero["level"]),
                        "attributes": c_stats,
                        "learned_abilities": empty_abs,
                        "equipped_items": {},
                        "source_save": f"{filename} {tr['prof_companion_tag']}",
                    },
                )
                created.append(comp_char.to_dict())

        self._repo.commit()
        return {
            "characters": created,
            "money_copper": parsed.get("money_copper", 0),
            "companions_found": len(companions_list),
        }
