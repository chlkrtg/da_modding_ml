"""Blueprint маршрутов Профиля пользователя (/profile) и управления героями (/api/profile)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Response as WerkzeugResponse

from domain.ability_tree import CLASS_META
from infrastructure.db import SessionLocal
from infrastructure.gff4_io import DA2_STAT_NAMES, parse_das_save
from infrastructure.models import (
    CharacterModel,
    EquipmentItemModel,
    ModModuleModel,
    UserAbilityModel,
    UserModel,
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
            "Mana_Stamina": 110.0,
            "CurrentClass": 1.0,
        },
        "mage": {
            "Magic": 16.0,
            "Willpower": 14.0,
            "Constitution": 11.0,
            "Health": 100.0,
            "Mana_Stamina": 150.0,
            "CurrentClass": 2.0,
        },
        "rogue": {
            "Dexterity": 16.0,
            "Cunning": 14.0,
            "Constitution": 11.0,
            "Health": 110.0,
            "Mana_Stamina": 120.0,
            "CurrentClass": 3.0,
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

    return render_template(
        "profile.html",
        class_meta=CLASS_META,
        stat_groups=STAT_GROUPS,
        characters=chars_data,
        summary={
            "mods_count": mods_count,
            "custom_abilities_count": custom_abilities_count,
            "characters_count": len(chars_data),
            "items_count": items_count,
        },
    )


@profile_bp.route("/profile/password", methods=["POST"], endpoint="change_password")
@login_required
def change_password() -> WerkzeugResponse:
    """Смена пароля учётной записи пользователя."""
    old_pass = str(request.form.get("old_password") or "")
    new_pass = str(request.form.get("new_password") or "")
    confirm_pass = str(request.form.get("confirm_password") or "")

    if len(new_pass) < 6:
        flash("Новый пароль должен содержать не менее 6 символов.", "danger")
        return redirect(url_for("profile_page"))
    if new_pass != confirm_pass:
        flash("Новые пароли не совпадают.", "danger")
        return redirect(url_for("profile_page"))

    with SessionLocal() as session:
        user_row = session.get(UserModel, current_user.id)
        if user_row is None or not check_password_hash(user_row.hashed_password, old_pass):
            flash("Неверный текущий пароль.", "danger")
            return redirect(url_for("profile_page"))
        user_row.hashed_password = generate_password_hash(new_pass)
        session.commit()

    flash("Пароль успешно обновлён.", "success")
    return redirect(url_for("profile_page"))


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
