"""Сервисный слой Профиля пользователя, персонажей и импорта сохранений .das."""

from __future__ import annotations

from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from domain.ability_tree import CLASS_META
from infrastructure.bioware import DA2_STAT_NAMES, parse_das_save
from infrastructure.models import EquipmentItemModel
from infrastructure.repositories import SqlAlchemyProfileRepository
from services.item_catalog_service import resolve_uti_presentation

STAT_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "Основные характеристики",
        (
            ("Strength", "Сила"),
            ("Dexterity", "Ловкость"),
            ("Magic", "Магия"),
            ("Cunning", "Хитрость"),
            ("Willpower", "Сила воли"),
            ("Constitution", "Телосложение"),
        ),
    ),
    (
        "Ресурсы и боевые показатели",
        (
            ("Health", "Здоровье"),
            ("Mana", "Мана / Выносливость"),
            ("Attack_Absolute", "Атака"),
            ("Defense_Absolute", "Защита"),
            ("Armor_Scaled", "Броня"),
            ("Critical_Hit_Chance_Bonus", "Шанс крит. удара (%)"),
            ("Damage_Critical_Bonus_Factor", "Крит. урон (%)"),
            ("Animation_Speed_Modifier", "Скорость атаки (%)"),
            ("Damage_Physical_Bonus_Factor", "Физический урон (%)"),
            ("Damage_Ability_Bonus_Factor", "Урон от способностей (%)"),
            ("Damage_Resistance", "Сопротивление урону (%)"),
            ("Magic_Resistance", "Сопротивление магии (%)"),
            ("Force_Resistance", "Устойчивость к отбрасыванию"),
        ),
    ),
    (
        "Сопротивления стихиям (Резисты)",
        (
            ("Fire_Resistance_Scaled", "Сопротивление огню"),
            ("Cold_Resistance_Scaled", "Сопротивление холоду"),
            ("Electricity_Resistance_Scaled", "Сопротивление электричеству"),
            ("Nature_Resistance_Scaled", "Сопротивление силам природы"),
            ("Spirit_Resistance_Scaled", "Сопротивление магии духа"),
        ),
    ),
    (
        "Стихийный урон",
        (
            ("Damage_Fire_Bonus_Factor", "Урон от огня (%)"),
            ("Damage_Cold_Bonus_Factor", "Урон от холода (%)"),
            ("Damage_Electricity_Bonus_Factor", "Урон от электричества (%)"),
            ("Damage_Nature_Bonus_Factor", "Урон от сил природы (%)"),
            ("Damage_Spirit_Bonus_Factor", "Урон от магии духа (%)"),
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

    def get_page_context(self, user_id: int) -> dict[str, Any]:
        """Собирает данные для страницы /profile."""
        self._repo.ensure_user_items_synced(user_id)
        counts = self._repo.get_summary_counts(user_id)
        chars_data = self._repo.list_characters(user_id)

        mod_names = counts["mod_names"]
        ab_names = counts["ab_names"]
        items_count = counts["items_count"]
        char_lines = [f"{c['name']} · {c['class_key']} (Ур. {c['level']})" for c in chars_data]

        summary_data: dict[str, Any] = {
            "mods_count": counts["mods_count"],
            "custom_abilities_count": counts["custom_abilities_count"],
            "characters_count": len(chars_data),
            "items_count": items_count,
            "details": {
                "mods": mod_names if mod_names else ["Созданных модулей пока нет"],
                "abilities": ab_names if ab_names else ["Пользовательских способностей пока нет"],
                "characters": char_lines if char_lines else ["Персонажи ещё не созданы"],
                "items": [
                    f"Всего в каталоге: {items_count} шт.",
                    "Синхронизировано из data/uti/ и .das",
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
        self, user_id: int, old_pass: str, new_pass: str, confirm_pass: str
    ) -> tuple[bool, str]:
        """Проверяет и обновляет пароль пользователя."""
        if len(new_pass) < 6:
            return False, "Новый пароль должен содержать не менее 6 символов."
        if new_pass != confirm_pass:
            return False, "Новые пароли не совпадают."

        current_hash = self._repo.get_user_password_hash(user_id)
        if current_hash is None or not check_password_hash(current_hash, old_pass):
            return False, "Неверный текущий пароль."

        self._repo.update_user_password_hash(user_id, generate_password_hash(new_pass))
        return True, "Пароль успешно обновлён."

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
                    num = float(raw_num or 0.0)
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
        self._repo.ensure_user_items_synced(user_id)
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
                    num = float(s_val or 0.0)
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

        all_user_items = self._repo.ensure_user_items_synced(user_id)
        items_by_key: dict[str, EquipmentItemModel] = {}
        for row in all_user_items:
            if row.item_tag:
                items_by_key[row.item_tag.lower()] = row
            raw_rf = row.raw_fields or {}
            resref_rf = str(raw_rf.get("resref") or "").strip().lower()
            if resref_rf:
                items_by_key[resref_rf] = row

        equipped_slots: dict[str, int] = {}
        equipped_raw_list = hero.get("equipped_raw") or ()
        for idx_eq, raw_eq in enumerate(equipped_raw_list):
            lookup_key = str(raw_eq.get("resref") or raw_eq.get("tag") or "").strip().lower()
            base_item_row = items_by_key.get(lookup_key) if lookup_key else None

            merged_raw: dict[str, Any] = (
                dict(base_item_row.raw_fields or {}) if base_item_row else {}
            )
            if base_item_row is None:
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
            slot_key = str(
                raw_eq.get("slot_hint")
                or (base_item_row.slot if base_item_row else None)
                or resolved["slot"]
                or "main_hand"
            )

            socketed_runes: list[dict[str, Any]] = []
            rune_stat_bonuses: dict[str, float] = {}

            for sub_ref in raw_eq.get("subitems") or ():
                rune_row = items_by_key.get(str(sub_ref).strip().lower())
                if rune_row is None:
                    continue
                rune_rf = dict(rune_row.raw_fields or {})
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
                        "name": rune_row.name,
                        "lines": rune_lines,
                        "stats": dict(rune_res.get("stat_bonuses") or {}),
                    }
                )
                for r_sk, r_sv in (rune_res.get("stat_bonuses") or {}).items():
                    rune_stat_bonuses[r_sk] = round(
                        rune_stat_bonuses.get(r_sk, 0.0) + float(r_sv or 0.0), 2
                    )

            same_as_db = (
                base_item_row is not None
                and not socketed_runes
                and int((base_item_row.raw_fields or {}).get("item_level") or 1)
                == effective_item_lvl
                and (base_item_row.raw_fields or {}).get("properties")
                == merged_raw.get("properties")
                and int((base_item_row.raw_fields or {}).get("material") or 0)
                == int(merged_raw.get("material") or 0)
            )

            if base_item_row is not None and same_as_db:
                item_row = base_item_row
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

                item_name = (
                    (base_item_row.name if base_item_row else "")
                    or lookup_key
                    or str(resolved["base_type_name"])
                )
                item_desc = base_item_row.description if base_item_row else ""
                save_tag = f"{lookup_key or 'save_item'}_save_{idx_eq}"
                existing_save = items_by_key.get(save_tag.lower())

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
                        "description": item_desc,
                        "stats": combined_stats,
                        "raw_fields": merged_raw,
                    },
                )
                items_by_key[save_tag.lower()] = item_row

            if slot_key == "ring_1" and "ring_1" in equipped_slots:
                slot_key = "ring_2"
            equipped_slots[slot_key] = item_row.id

        main_char.equipped_items = equipped_slots
        created.append(self._repo.save_character_model(main_char))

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
                        "name": str(comp.get("name") or "Спутник"),
                        "class_key": c_cls,
                        "level": int(comp.get("level") or hero["level"]),
                        "attributes": c_stats,
                        "learned_abilities": empty_abs,
                        "equipped_items": {},
                        "source_save": f"{filename} (спутник)",
                    },
                )
                created.append(comp_char.to_dict())

        self._repo.commit()
        return {
            "characters": created,
            "money_copper": parsed.get("money_copper", 0),
            "companions_found": len(companions_list),
        }
