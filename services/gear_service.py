"""Сервисный слой страницы Снаряжения и Калькулятора характеристик."""

from __future__ import annotations

from typing import Any

from domain.ability_tree import CLASS_META
from domain.equipment import (
    PROPERTY_DATA_BY_LEVEL,
    STAT_KEY_TO_RU,
    STAT_SCALING_CURVES,
    WEAPON_SCALING_CURVES,
)
from infrastructure.bioware import load_passive_abilities_map, load_properties_map
from infrastructure.repositories import SqlAlchemyEquipmentRepository
from services.item_catalog_service import build_item_payload_from_uti

GEAR_SLOTS: tuple[tuple[str, str], ...] = (
    ("main_hand", "Правая рука"),
    ("off_hand", "Левая рука"),
    ("helm", "Шлем"),
    ("armor", "Доспех"),
    ("gloves", "Перчатки"),
    ("boots", "Сапоги"),
    ("belt", "Пояс"),
    ("amulet", "Амулет"),
    ("ring_1", "Кольцо 1"),
    ("ring_2", "Кольцо 2"),
)

GEAR_STAT_FIELDS: tuple[tuple[str, str], ...] = (
    ("Strength", "Сила"),
    ("Dexterity", "Ловкость"),
    ("Magic", "Магия"),
    ("Cunning", "Хитрость"),
    ("Willpower", "Сила воли"),
    ("Constitution", "Телосложение"),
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
    ("Fire_Resistance_Scaled", "Сопротивление огню"),
    ("Cold_Resistance_Scaled", "Сопротивление холоду"),
    ("Electricity_Resistance_Scaled", "Сопротивление электричеству"),
    ("Nature_Resistance_Scaled", "Сопротивление силам природы"),
    ("Spirit_Resistance_Scaled", "Сопротивление магии духа"),
    ("Damage_Fire_Bonus_Factor", "Урон от огня (%)"),
    ("Damage_Cold_Bonus_Factor", "Урон от холода (%)"),
    ("Damage_Electricity_Bonus_Factor", "Урон от электричества (%)"),
    ("Damage_Nature_Bonus_Factor", "Урон от сил природы (%)"),
    ("Damage_Spirit_Bonus_Factor", "Урон от магии духа (%)"),
)


def build_stat_labels() -> dict[str, str]:
    """Формирует полный словарь человеческих русских названий характеристик."""
    labels = {
        k: (
            f"{ru[2:].capitalize() if ru.startswith('к ') else ru.capitalize()}"
            f"{' (%)' if is_pct else ''}"
        )
        for k, (ru, is_pct) in STAT_KEY_TO_RU.items()
    }
    labels.update(dict(GEAR_STAT_FIELDS))
    labels.update({"Primary_Attribute": "Основная характеристика", "Armor": "Броня"})
    return labels


class GearService:
    """Оркестратор операций со снаряжением и калькулятором характеристик."""

    def __init__(self, repo: SqlAlchemyEquipmentRepository) -> None:
        self._repo = repo

    def _compute_passive_bonuses(
        self, user_id: int, module_uid: str
    ) -> dict[int, dict[str, float]]:
        passives_map = load_passive_abilities_map()
        props_map = load_properties_map()
        abilities = self._repo.list_passive_abilities(user_id, module_uid)

        result: dict[int, dict[str, float]] = {}
        for ab in abilities:
            if ab.get("shape") not in ("passive", "modal"):
                continue
            rf = ab.get("raw_fields") or {}
            ab_bonus: dict[str, float] = {}
            for i in range(1, 11):
                pid = int(rf.get(f"passive_{i}") or 0)
                p_info = passives_map.get(pid)
                if not p_info:
                    continue
                prop_info = props_map.get(int(p_info["property"]))
                if not prop_info:
                    continue
                stat_key = str(prop_info.get("stat") or "")
                if stat_key:
                    ab_bonus[stat_key] = ab_bonus.get(stat_key, 0.0) + float(p_info["modifier"])
            if ab_bonus:
                result[int(ab["ability_id"])] = ab_bonus
        return result

    def get_page_context(self, user_id: int, selected_char_id: int | None) -> dict[str, Any]:
        """Собирает контекст для рендера страницы /gear."""
        modules_list = self._repo.list_modules(user_id)
        chars_data = self._repo.list_characters(user_id)

        self._repo.sync_server_items(user_id)
        items_data = self._repo.list_items(user_id)

        active_mod = modules_list[-1]["uid"] if len(modules_list) > 1 else "campaign"
        passive_bonuses = self._compute_passive_bonuses(user_id, active_mod)

        scaling_tables = {
            "property_data": {str(k): list(v) for k, v in PROPERTY_DATA_BY_LEVEL.items()},
            "weapon_curves": {str(k): list(v) for k, v in WEAPON_SCALING_CURVES.items()},
            "stat_curves": {k: list(v) for k, v in STAT_SCALING_CURVES.items()},
        }

        return {
            "class_meta": CLASS_META,
            "gear_slots": GEAR_SLOTS,
            "gear_stat_fields": GEAR_STAT_FIELDS,
            "modules": modules_list,
            "characters": chars_data,
            "items": items_data,
            "passive_bonuses": passive_bonuses,
            "selected_char_id": selected_char_id,
            "stat_labels": build_stat_labels(),
            "scaling_tables": scaling_tables,
        }

    def create_item(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Создаёт предмет снаряжения вручную."""
        name = str(payload.get("name") or "Новый предмет").strip() or "Новый предмет"
        slot = str(payload.get("slot") or "main_hand").strip()
        if slot not in {s[0] for s in GEAR_SLOTS}:
            slot = "main_hand"

        clean_stats: dict[str, float] = {}
        if isinstance(payload.get("stats"), dict):
            for sk, sv in payload["stats"].items():
                num = float(sv or 0.0)
                if abs(num) > 1e-9:
                    clean_stats[str(sk)] = num

        data = {
            "item_tag": str(payload.get("item_tag") or "").strip() or f"mod_item_{slot}",
            "name": name,
            "slot": slot,
            "item_type": str(payload.get("item_type") or "custom"),
            "class_restriction": str(payload.get("class_restriction") or "all").strip() or "all",
            "level_req": max(1, min(50, int(payload.get("level_req") or 1))),
            "icon": str(payload.get("icon") or "ico_1h_sword_1").strip(),
            "description": str(payload.get("description") or "").strip(),
            "stats": clean_stats,
            "raw_fields": {},
        }
        return self._repo.create_item(user_id, data)

    def update_item(
        self, user_id: int, item_id: int, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Обновляет поля предмета пользователя."""
        updates: dict[str, Any] = {}
        if "name" in payload and str(payload["name"]).strip():
            updates["name"] = str(payload["name"]).strip()
        if "item_tag" in payload and str(payload["item_tag"]).strip():
            updates["item_tag"] = str(payload["item_tag"]).strip()
        if "slot" in payload and str(payload["slot"]) in {s[0] for s in GEAR_SLOTS}:
            updates["slot"] = str(payload["slot"])
        if "class_restriction" in payload:
            updates["class_restriction"] = str(payload["class_restriction"] or "all")
        if "level_req" in payload:
            updates["level_req"] = max(1, min(50, int(payload["level_req"] or 1)))
        if "icon" in payload and str(payload["icon"]).strip():
            updates["icon"] = str(payload["icon"]).strip()
        if "description" in payload:
            updates["description"] = str(payload["description"] or "")
        if isinstance(payload.get("stats"), dict):
            clean_stats: dict[str, float] = {}
            for sk, sv in payload["stats"].items():
                num = float(sv or 0.0)
                if abs(num) > 1e-9:
                    clean_stats[str(sk)] = num
            updates["stats"] = clean_stats

        return self._repo.update_item(user_id, item_id, updates)

    def delete_item(self, user_id: int, item_id: int) -> bool:
        """Удаляет предмет пользователя."""
        return bool(self._repo.delete_item(user_id, item_id))

    def import_uti_files(
        self, user_id: int, files_data: list[tuple[str, bytes]]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Разбирает загруженные файлы .uti/.xml и сохраняет предметы в БД."""
        payloads: list[dict[str, Any]] = []
        errors: list[str] = []
        for filename, raw_bytes in files_data:
            try:
                payloads.append(build_item_payload_from_uti(raw_bytes, filename))
            except Exception as exc:
                errors.append(f"{filename}: {exc}")

        imported = self._repo.upsert_items_batch(user_id, payloads) if payloads else []
        return imported, errors
