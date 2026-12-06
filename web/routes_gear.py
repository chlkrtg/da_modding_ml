"""Blueprint маршрутов Снаряжения и Калькулятора характеристик (/gear)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import select

from domain.ability_tree import CLASS_META
from infrastructure.bioware import (
    load_passive_abilities_map,
    load_properties_map,
    load_tlk_strings,
    parse_uti_item,
)
from infrastructure.db import SessionLocal
from infrastructure.models import (
    CharacterModel,
    EquipmentItemModel,
    ModModuleModel,
    UserAbilityModel,
)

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

stat_labels = dict(GEAR_STAT_FIELDS)
stat_labels.update({
    "Primary_Attribute": "Основная характеристика",
    "Health_Regeneration": "Восстановление здоровья",
    "Mana_Regeneration": "Восстановление маны / выносливости",
    "Health_Regeneration_Combat": "Восстановление здоровья в бою",
    "Health_Regeneration_Out_Of_Combat": "Восстановление здоровья вне боя",
    "Mana_Regeneration_Combat": "Восстановление маны / выносливости в бою",
    "Mana_Regeneration_Out_Of_Combat": "Восстановление маны / выносливости вне боя",
    "Threat_Modifier": "Уровень угрозы (%)",
    "Money_Drop_Bonus": "Находимое золото (%)",
    "XP_Bonus": "Получаемый опыт (%)",
    "Defense_Scaled": "Защита",
    "Attack_Scaled": "Атака",
    "Armor": "Броня",
})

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
        stat_labels=stat_labels,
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
            parsed["item_level"] = int(resolved["item_level"])
            parsed["level_req"] = int(resolved["level_req"])
            parsed["is_scalable"] = bool(resolved["is_scalable"])
            parsed["powerscale"] = float(resolved["powerscale"])
            parsed["base_speed"] = float(resolved["base_speed"])
            parsed["base_item_id"] = int(resolved["base_item_id"])
            parsed["is_unique"] = bool(resolved["is_unique"])
            parsed["scalable_props"] = resolved["scalable_props"]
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
            item_level_req = int(resolved["level_req"])

            existing = existing_by_tag.get(tag_val)
            if existing is not None:
                existing.name = item_name
                existing.slot = resolved["slot"]
                existing.item_type = resolved["base_type_name"]
                existing.level_req = item_level_req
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
                    level_req=item_level_req,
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
