"""Blueprint маршрутов Профиля пользователя (/profile) и управления героями (/api/profile)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Response as WerkzeugResponse

from domain.ability_tree import CLASS_META
from infrastructure.bioware import DA2_STAT_NAMES, parse_das_save
from infrastructure.db import SessionLocal
from infrastructure.models import (
    CharacterModel,
    EquipmentItemModel,
    ModModuleModel,
    UserAbilityModel,
    UserModel,
)
from services.item_catalog_service import (
    UTI_SERVER_DIR,
    _run_uti_sync_for_user,
    resolve_uti_presentation,
)

profile_bp = Blueprint("profile_bp", __name__)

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


def _default_character_stats(class_key: str = "mage", level: int = 1) -> dict[str, Any]:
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


@profile_bp.route("/profile", methods=["GET"], endpoint="profile_page")
@login_required
def profile_page() -> str:
    """Страница профиля аккаунта, персонажей и импорта сохранений DA2."""
    with SessionLocal() as session:
        mods_count = int(
            session.scalar(
                select(func.count(ModModuleModel.id)).where(
                    ModModuleModel.user_id == current_user.id
                )
            )
            or 0
        )
        custom_abilities_count = int(
            session.scalar(
                select(func.count(UserAbilityModel.id)).where(
                    UserAbilityModel.user_id == current_user.id,
                    UserAbilityModel.is_custom.is_(True),
                )
            )
            or 0
        )
        items_count = int(
            session.scalar(
                select(func.count(EquipmentItemModel.id)).where(
                    EquipmentItemModel.user_id == current_user.id
                )
            )
            or 0
        )
        chars = list(
            session.scalars(
                select(CharacterModel)
                .where(CharacterModel.user_id == current_user.id)
                .order_by(CharacterModel.id.desc())
            ).all()
        )
        chars_data = [c.to_dict() for c in chars]

        mod_names = [
            f"{m.title} ({m.uid})"
            for m in session.scalars(
                select(ModModuleModel).where(ModModuleModel.user_id == current_user.id)
            ).all()
        ]
        custom_abs = session.scalars(
            select(UserAbilityModel).where(
                UserAbilityModel.user_id == current_user.id,
                UserAbilityModel.is_custom.is_(True),
            )
        ).all()
        ab_names = [f"{a.name or a.label} (ID {a.ability_id})" for a in custom_abs[:12]]
        char_lines = [f"{c['name']} · {c['class_key']} (Ур. {c['level']})" for c in chars_data]

        summary_data: dict[str, Any] = {
            "mods_count": mods_count,
            "custom_abilities_count": custom_abilities_count,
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

    return render_template(
        "profile.html",
        class_meta=CLASS_META,
        stat_groups=STAT_GROUPS,
        characters=chars_data,
        summary=summary_data,
    )


@profile_bp.route("/profile/password", methods=["POST"], endpoint="change_password")
@login_required
def change_password() -> Response | WerkzeugResponse | tuple[Response, int]:
    """Смена пароля учётной записи пользователя."""
    wants_json = request.is_json or "application/json" in request.headers.get("Accept", "")
    data = (request.get_json(silent=True) if request.is_json else request.form) or {}

    old_pass = str(data.get("old_password") or "")
    new_pass = str(data.get("new_password") or "")
    confirm_pass = str(data.get("confirm_password") or "")

    def _reply(
            msg: str, ok: bool, status: int = 200
    ) -> Response | WerkzeugResponse | tuple[Response, int]:
        if wants_json:
            return jsonify({"ok": ok, "message": msg}), status
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("profile_page"))

    if len(new_pass) < 6:
        return _reply("Новый пароль должен содержать не менее 6 символов.", False, 400)
    if new_pass != confirm_pass:
        return _reply("Новые пароли не совпадают.", False, 400)

    with SessionLocal() as session:
        user_row = session.get(UserModel, current_user.id)
        if user_row is None or not check_password_hash(user_row.hashed_password, old_pass):
            return _reply("Неверный текущий пароль.", False, 400)
        user_row.hashed_password = generate_password_hash(new_pass)
        session.commit()

    return _reply("Пароль успешно обновлён.", True, 200)


@profile_bp.route("/api/profile/characters", methods=["POST"], endpoint="api_create_character")
@login_required
def api_create_character() -> Response | tuple[Response, int]:
    """Создаёт нового персонажа вручную."""
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name") or "Хоук").strip() or "Хоук"
    class_key = str(payload.get("class_key") or "mage").strip()
    if class_key not in CLASS_META:
        class_key = "mage"
    level = max(1, min(50, int(payload.get("level") or 1)))

    stats = _default_character_stats(class_key=class_key, level=level)
    incoming_stats = payload.get("stats")
    if isinstance(incoming_stats, dict):
        for s_name, s_val in incoming_stats.items():
            if s_name in stats:
                raw_num = s_val.get("base") if isinstance(s_val, dict) else s_val
                num = float(raw_num or 0.0)
                stats[s_name] = {"base": num, "modifier": 0.0, "current": num}

    with SessionLocal() as session:
        char = CharacterModel(
            user_id=current_user.id,
            name=name,
            class_key=class_key,
            level=level,
            attributes=stats,
            learned_abilities=[],
            equipped_items={},
            source_save="manual",
        )
        session.add(char)
        session.commit()
        session.refresh(char)
        result = char.to_dict()

    return jsonify({"character": result})


@profile_bp.route(
    "/api/profile/characters/<int:char_id>",
    methods=["PUT", "DELETE"],
    endpoint="api_mutate_character",
)
@login_required
def api_mutate_character(char_id: int) -> Response | tuple[Response, int]:
    """Обновляет характеристики или удаляет персонажа пользователя."""
    with SessionLocal() as session:
        char = session.scalars(
            select(CharacterModel).where(
                CharacterModel.id == char_id,
                CharacterModel.user_id == current_user.id,
            )
        ).first()
        if char is None:
            return jsonify({"error": "Персонаж не найден"}), 404

        if request.method == "DELETE":
            session.delete(char)
            session.commit()
            return jsonify({"deleted": True, "id": char_id})

        payload = request.get_json(silent=True) or {}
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

        session.commit()
        session.refresh(char)
        result = char.to_dict()

    return jsonify({"character": result})


@profile_bp.route(
    "/api/profile/characters/import-das",
    methods=["POST"],
    endpoint="api_import_das_character",
)
@login_required
def api_import_das_character() -> Response | tuple[Response, int]:
    """Импортирует главного героя (и при желании спутников) из сохранения .das."""
    uploaded = request.files.get("save_file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Выберите файл сохранения (.das)"}), 400

    include_companions = str(request.form.get("include_companions") or "0") == "1"
    raw_bytes = uploaded.read()
    try:
        parsed = parse_das_save(raw_bytes)
    except Exception as exc:
        return jsonify({"error": f"Не удалось разобрать файл сохранения: {exc}"}), 400

    hero = parsed["hero"]
    created: list[dict[str, Any]] = []

    with SessionLocal() as session:
        main_char = CharacterModel(
            user_id=current_user.id,
            name=str(hero["name"]),
            class_key=str(hero["class_key"]),
            level=int(hero["level"]),
            attributes=dict(hero["stats"]),
            learned_abilities=list(hero["abilities"]),
            equipped_items={},
            source_save=uploaded.filename,
        )
        session.add(main_char)

        existing_count = (
            session.query(EquipmentItemModel).filter_by(user_id=current_user.id).count()
        )
        if existing_count == 0 and UTI_SERVER_DIR.exists():
            uti_files = sorted(
                list(UTI_SERVER_DIR.rglob("*.uti")) + list(UTI_SERVER_DIR.rglob("*.xml"))
            )
            if uti_files:
                max_mtime = max(p.stat().st_mtime for p in uti_files)
                _run_uti_sync_for_user(
                    session, current_user.id, uti_files, (len(uti_files), max_mtime)
                )

        all_user_items = list(
            session.scalars(
                select(EquipmentItemModel).where(EquipmentItemModel.user_id == current_user.id)
            ).all()
        )
        items_by_key: dict[str, EquipmentItemModel] = {}
        for row in all_user_items:
            if row.item_tag:
                items_by_key[row.item_tag.lower()] = row
            raw_rf = row.raw_fields or {}
            resref_rf = str(raw_rf.get("resref") or "").strip().lower()
            if resref_rf:
                items_by_key[resref_rf] = row

        equipped_slots: dict[str, int] = {}
        for idx_eq, raw_eq in enumerate(hero.get("equipped_raw") or []):
            lookup_key = str(raw_eq.get("resref") or raw_eq.get("tag") or "").strip().lower()
            base_item_row = items_by_key.get(lookup_key) if lookup_key else None

            merged_raw: dict[str, Any] = (
                dict(base_item_row.raw_fields or {}) if base_item_row else {}
            )
            if base_item_row is None:
                for k, v in raw_eq.items():
                    if v not in (None, "", 0, [], {}):
                        merged_raw[k] = v
            else:
                if int(raw_eq.get("material") or 0) > 0:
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

            for sub_ref in raw_eq.get("subitems") or []:
                rune_row = items_by_key.get(str(sub_ref).strip().lower())
                if rune_row is None:
                    continue
                rune_rf = dict(rune_row.raw_fields or {})
                rune_lvl = int(rune_rf.get("item_level") or 0)
                rune_rf["item_level"] = effective_item_lvl
                rune_rf["host_powerscale"] = float(resolved["powerscale"])
                rune_res = resolve_uti_presentation(rune_rf)
                rune_lines = [
                    str(ln).strip()
                    for ln in (rune_res.get("display_lines") or [])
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

                if existing_save is not None:
                    existing_save.name = item_name
                    existing_save.slot = slot_key
                    existing_save.item_type = resolved["base_type_name"]
                    existing_save.level_req = int(resolved["level_req"])
                    existing_save.icon = resolved["icon"]
                    existing_save.description = item_desc
                    existing_save.stats = combined_stats
                    existing_save.raw_fields = merged_raw
                    item_row = existing_save
                else:
                    item_row = EquipmentItemModel(
                        user_id=current_user.id,
                        item_tag=save_tag,
                        name=item_name,
                        slot=slot_key,
                        item_type=resolved["base_type_name"],
                        class_restriction="all",
                        level_req=int(resolved["level_req"]),
                        icon=resolved["icon"],
                        description=item_desc,
                        stats=combined_stats,
                        raw_fields=merged_raw,
                    )
                    session.add(item_row)
                    items_by_key[save_tag.lower()] = item_row
                session.flush()

            if slot_key == "ring_1" and "ring_1" in equipped_slots:
                slot_key = "ring_2"
            equipped_slots[slot_key] = item_row.id

        main_char.equipped_items = equipped_slots
        session.flush()

        created.append(main_char.to_dict())

        if include_companions:
            for comp in parsed.get("companions") or []:
                c_stats = dict(comp.get("stats") or {})
                c_cls_id = int((c_stats.get("CurrentClass") or {}).get("base") or 1)
                c_cls = {1: "warrior", 2: "rogue", 3: "mage"}.get(c_cls_id, "warrior")
                comp_char = CharacterModel(
                    user_id=current_user.id,
                    name=str(comp.get("name") or "Спутник"),
                    class_key=c_cls,
                    level=int(comp.get("level") or hero["level"]),
                    attributes=c_stats,
                    learned_abilities=[],
                    equipped_items={},
                    source_save=f"{uploaded.filename} (спутник)",
                )
                session.add(comp_char)
                session.flush()
                created.append(comp_char.to_dict())

        session.commit()

    return jsonify(
        {
            "characters": created,
            "money_copper": parsed.get("money_copper", 0),
            "companions_found": len(parsed.get("companions") or []),
        }
    )
