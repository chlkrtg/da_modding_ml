"""Blueprint маршрутов Снаряжения и Калькулятора характеристик (/gear)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import select

from domain.ability_tree import CLASS_META
from infrastructure.db import SessionLocal
from infrastructure.gda_parser import load_passive_abilities_map, load_properties_map
from infrastructure.gff4_io import parse_uti_item
from infrastructure.models import (
    CharacterModel,
    EquipmentItemModel,
    ModModuleModel,
    UserAbilityModel,
)
from infrastructure.tlk_parser import load_tlk_strings

gear_bp = Blueprint("gear_bp", __name__)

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

# Характеристики, доступные в конструкторе и калькуляторе снаряжения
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


def _guess_slot_from_base_item(base_item_id: int) -> str:
    """Определяет слот куклы по BaseItem ID из DA2 .uti."""
    if 1500 <= base_item_id < 1600:
        return "off_hand"
    if 1000 <= base_item_id < 2000:
        return "main_hand"
    if 2100 <= base_item_id < 2200:
        return "helm"
    if 2200 <= base_item_id < 2300:
        return "gloves"
    if 2300 <= base_item_id < 2400:
        return "boots"
    if 2000 <= base_item_id < 3000:
        return "armor"
    if 3100 <= base_item_id < 3200:
        return "belt"
    if 3200 <= base_item_id < 3300:
        return "amulet"
    if 3000 <= base_item_id < 4000:
        return "ring_1"
    return "main_hand"


def _extract_stats_from_uti_properties(props: list[dict[str, Any]]) -> dict[str, float]:
    """Преобразует свойства PropertiesList из .uti в словарь бонусов характеристик."""
    props_dict = load_properties_map()
    bonuses: dict[str, float] = {}
    for prop in props:
        pid = int(prop.get("property_id") or 0)
        val = float(prop.get("cost_value") or prop.get("param1_value") or 0.0)
        pinfo = props_dict.get(pid)
        if pinfo and val != 0:
            stat_key = str(pinfo.get("stat") or "")
            if stat_key:
                bonuses[stat_key] = bonuses.get(stat_key, 0.0) + val
    return bonuses


def _build_passive_bonuses_for_user(
    session: Any, user_id: int, module_uid: str
) -> dict[int, dict[str, float]]:
    """Собирает карту {ability_id: {stat_key: bonus}} по пассивным способностям пользователя."""
    passives_map = load_passive_abilities_map()
    props_map = load_properties_map()

    rows = list(
        session.scalars(
            select(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid.in_(["campaign", module_uid]),
                UserAbilityModel.is_deleted.is_(False),
            )
        ).all()
    )
    by_id: dict[int, UserAbilityModel] = {}
    for r in rows:
        if r.ability_id not in by_id or r.module_uid == module_uid:
            by_id[r.ability_id] = r

    result: dict[int, dict[str, float]] = {}
    for ab_id, ab in by_id.items():
        if ab.shape not in ("passive", "modal"):
            continue
        rf = ab.raw_fields or {}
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
            result[ab_id] = ab_bonus
    return result


@gear_bp.route("/gear", methods=["GET"], endpoint="gear_page")
@login_required
def gear_page() -> str:
    """Страница Снаряжения и Калькулятора боевых характеристик персонажа."""
    selected_char_id = request.args.get("char", type=int)

    with SessionLocal() as session:
        mods = list(
            session.scalars(
                select(ModModuleModel)
                .where(ModModuleModel.user_id == current_user.id)
                .order_by(ModModuleModel.id.asc())
            ).all()
        )
        modules_list = [{"uid": "campaign", "title": "Основная кампания DA2"}] + [
            {"uid": m.uid, "title": f"{m.title} ({m.uid})"} for m in mods
        ]

        chars = list(
            session.scalars(
                select(CharacterModel)
                .where(CharacterModel.user_id == current_user.id)
                .order_by(CharacterModel.id.desc())
            ).all()
        )
        chars_data = [c.to_dict() for c in chars]

        from services.item_catalog_service import sync_user_items_from_server

        sync_user_items_from_server(session, current_user.id)

        items = list(
            session.scalars(
                select(EquipmentItemModel)
                .where(EquipmentItemModel.user_id == current_user.id)
                .order_by(EquipmentItemModel.id.desc())
            ).all()
        )
        items_data = [it.to_dict() for it in items]

        active_mod = modules_list[-1]["uid"] if len(modules_list) > 1 else "campaign"
        passive_bonuses = _build_passive_bonuses_for_user(session, current_user.id, active_mod)

    return render_template(
        "gear.html",
        class_meta=CLASS_META,
        gear_slots=GEAR_SLOTS,
        gear_stat_fields=GEAR_STAT_FIELDS,
        modules=modules_list,
        characters=chars_data,
        items=items_data,
        passive_bonuses=passive_bonuses,
        selected_char_id=selected_char_id,
    )


@gear_bp.route("/api/gear/items", methods=["POST"], endpoint="api_create_gear_item")
@login_required
def api_create_gear_item() -> Response | tuple[Response, int]:
    """Создаёт новый предмет снаряжения вручную."""
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name") or "Новый предмет").strip() or "Новый предмет"
    slot = str(payload.get("slot") or "main_hand").strip()
    valid_slots = {s[0] for s in GEAR_SLOTS}
    if slot not in valid_slots:
        slot = "main_hand"

    item_tag = str(payload.get("item_tag") or "").strip() or f"mod_item_{slot}"
    class_restriction = str(payload.get("class_restriction") or "all").strip() or "all"
    level_req = max(1, min(50, int(payload.get("level_req") or 1)))
    icon = str(payload.get("icon") or "ico_1h_sword_1").strip()
    description = str(payload.get("description") or "").strip()

    clean_stats: dict[str, float] = {}
    incoming_stats = payload.get("stats")
    if isinstance(incoming_stats, dict):
        for sk, sv in incoming_stats.items():
            num = float(sv or 0.0)
            if abs(num) > 1e-9:
                clean_stats[str(sk)] = num

    with SessionLocal() as session:
        item = EquipmentItemModel(
            user_id=current_user.id,
            item_tag=item_tag,
            name=name,
            slot=slot,
            item_type=str(payload.get("item_type") or "custom"),
            class_restriction=class_restriction,
            level_req=level_req,
            icon=icon,
            description=description,
            stats=clean_stats,
            raw_fields={},
        )
        session.add(item)
        session.commit()
        session.refresh(item)
        result = item.to_dict()

    return jsonify({"item": result})


@gear_bp.route(
    "/api/gear/items/<int:item_id>",
    methods=["PUT", "DELETE"],
    endpoint="api_mutate_gear_item",
)
@login_required
def api_mutate_gear_item(item_id: int) -> Response | tuple[Response, int]:
    """Редактирует или удаляет предмет снаряжения пользователя."""
    with SessionLocal() as session:
        item = session.scalars(
            select(EquipmentItemModel).where(
                EquipmentItemModel.id == item_id,
                EquipmentItemModel.user_id == current_user.id,
            )
        ).first()
        if item is None:
            return jsonify({"error": "Предмет не найден"}), 404

        if request.method == "DELETE":
            session.delete(item)
            session.commit()
            return jsonify({"deleted": True, "id": item_id})

        payload = request.get_json(silent=True) or {}
        if "name" in payload and str(payload["name"]).strip():
            item.name = str(payload["name"]).strip()
        if "item_tag" in payload and str(payload["item_tag"]).strip():
            item.item_tag = str(payload["item_tag"]).strip()
        if "slot" in payload and str(payload["slot"]) in {s[0] for s in GEAR_SLOTS}:
            item.slot = str(payload["slot"])
        if "class_restriction" in payload:
            item.class_restriction = str(payload["class_restriction"] or "all")
        if "level_req" in payload:
            item.level_req = max(1, min(50, int(payload["level_req"] or 1)))
        if "icon" in payload and str(payload["icon"]).strip():
            item.icon = str(payload["icon"]).strip()
        if "description" in payload:
            item.description = str(payload["description"] or "")

        if isinstance(payload.get("stats"), dict):
            clean_stats: dict[str, float] = {}
            for sk, sv in payload["stats"].items():
                num = float(sv or 0.0)
                if abs(num) > 1e-9:
                    clean_stats[str(sk)] = num
            item.stats = clean_stats

        session.commit()
        session.refresh(item)
        result = item.to_dict()

    return jsonify({"item": result})


@gear_bp.route("/api/gear/items/import-uti", methods=["POST"], endpoint="api_import_uti_item")
@login_required
def api_import_uti_item() -> Response | tuple[Response, int]:
    """Импортирует один или несколько предметов из файлов Dragon Age II (.uti / .xml) в БД."""
    uploaded_files = [f for f in request.files.getlist("uti_file") if f and f.filename]
    if not uploaded_files:
        return jsonify({"error": "Выберите хотя бы один файл предмета (.uti)"}), 400

    from services.item_catalog_service import resolve_uti_presentation

    tlk = load_tlk_strings()
    imported_items: list[dict[str, Any]] = []
    errors: list[str] = []

    with SessionLocal() as session:
        existing_by_tag = {
            row.item_tag: row
            for row in session.scalars(
                select(EquipmentItemModel).where(EquipmentItemModel.user_id == current_user.id)
            ).all()
            if row.item_tag
        }

        for uploaded in uploaded_files:
            raw_bytes = uploaded.read()
            try:
                parsed = parse_uti_item(raw_bytes)
            except Exception as exc:
                errors.append(f"{uploaded.filename}: {exc}")
                continue

            resolved = resolve_uti_presentation(parsed)
            parsed["base_type_name"] = resolved["base_type_name"]
            parsed["material_name"] = resolved["material_name"]
            parsed["material_color"] = resolved["material_color"]
            parsed["display_lines"] = resolved["display_lines"]

            name_strref = int(parsed.get("name_strref") or 0)
            desc_strref = int(parsed.get("desc_strref") or 0)
            tag_val = str(
                parsed.get("tag") or parsed.get("resref") or uploaded.filename or ""
            ).strip()

            item_name = (
                str(parsed.get("name") or "").strip()
                or tlk.get(name_strref, "")
                or tag_val
                or str(resolved["base_type_name"])
            )
            item_desc = str(parsed.get("description") or "").strip() or tlk.get(desc_strref, "")

            existing = existing_by_tag.get(tag_val)
            if existing is not None:
                existing.name = item_name
                existing.slot = resolved["slot"]
                existing.item_type = resolved["base_type_name"]
                existing.level_req = int(parsed.get("level") or 1)
                existing.icon = resolved["icon"]
                existing.description = item_desc
                existing.stats = resolved["stat_bonuses"]
                existing.raw_fields = parsed
                session.flush()
                imported_items.append(existing.to_dict())
            else:
                item = EquipmentItemModel(
                    user_id=current_user.id,
                    item_tag=tag_val or "imported_uti",
                    name=item_name,
                    slot=resolved["slot"],
                    item_type=resolved["base_type_name"],
                    class_restriction="all",
                    level_req=int(parsed.get("level") or 1),
                    icon=resolved["icon"],
                    description=item_desc,
                    stats=resolved["stat_bonuses"],
                    raw_fields=parsed,
                )
                session.add(item)
                session.flush()
                if tag_val:
                    existing_by_tag[tag_val] = item
                imported_items.append(item.to_dict())

        session.commit()

    if not imported_items and errors:
        return jsonify({"error": "; ".join(errors)}), 400

    return jsonify(
        {
            "items": imported_items,
            "item": imported_items[0] if imported_items else None,
            "errors": errors,
        }
    )
