"""Blueprint маршрутов управления модами (/api/modules) и справочниками (passives, persistent)."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import delete, func, select, update

from domain.ability_tree import (
    _seed_user_abilities_worker,
    invalidate_user_trees_cache,
)
from infrastructure.db import SessionLocal
from infrastructure.models import (
    ModModuleModel,
    UserAbilityModel,
    UserPassiveModel,
    UserPersistentModel,
)
from services.mod_export_service import (
    build_manifest_xml,
    build_module_export_files,
    get_passives_dictionary,
    get_persistent_dictionary,
    pack_files_to_zip,
)

modules_bp = Blueprint("modules_bp", __name__)


@modules_bp.route("/api/modules", methods=["POST"], endpoint="api_save_module")
@login_required
def api_save_module() -> Response | tuple[Response, int]:
    """Создаёт новый модуль или редактирует паспорт существующего модуля пользователя."""
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode") or "create").strip()
    original_uid = str(payload.get("original_uid") or "").strip()
    uid = str(payload.get("uid") or "").strip()
    title = str(payload.get("title") or "").strip()

    if not uid or uid.lower() == "campaign":
        return jsonify({"error": "Укажите уникальный UID модуля (не campaign)"}), 400
    if not title:
        return jsonify({"error": "Укажите название модуля"}), 400

    description = str(payload.get("description") or "").strip()
    version = str(payload.get("version") or "1.0").strip() or "1.0"
    image = str(payload.get("image") or "").strip()
    release_date = str(payload.get("release_date") or "").strip()

    with SessionLocal() as session:
        if mode == "edit" and original_uid and original_uid.lower() != "campaign":
            mod = session.scalars(
                select(ModModuleModel).where(
                    ModModuleModel.user_id == current_user.id,
                    ModModuleModel.uid == original_uid,
                )
            ).first()
            if mod is None:
                return jsonify({"error": "Редактируемый модуль не найден"}), 404

            if uid != original_uid:
                conflict = session.scalars(
                    select(ModModuleModel.id).where(
                        ModModuleModel.user_id == current_user.id,
                        ModModuleModel.uid == uid,
                    )
                ).first()
                if conflict is not None:
                    return jsonify({"error": f"Модуль с UID '{uid}' уже существует"}), 400

                session.execute(
                    update(UserAbilityModel)
                    .where(
                        UserAbilityModel.user_id == current_user.id,
                        UserAbilityModel.module_uid == original_uid,
                    )
                    .values(module_uid=uid)
                )
                mod.uid = uid

            mod.title = title
            mod.description = description
            mod.version = version
            mod.image = image
            mod.release_date = release_date
        else:
            existing = session.scalars(
                select(ModModuleModel.id).where(
                    ModModuleModel.user_id == current_user.id,
                    ModModuleModel.uid == uid,
                )
            ).first()
            if existing is not None:
                return jsonify({"error": f"Модуль с UID '{uid}' уже существует"}), 400

            mod = ModModuleModel(
                user_id=current_user.id,
                uid=uid,
                title=title,
                description=description,
                version=version,
                image=image,
                release_date=release_date,
            )
            session.add(mod)

        session.commit()
        session.refresh(mod)
        result = mod.to_dict()

    invalidate_user_trees_cache(current_user.id)
    return jsonify({"module": result})


@modules_bp.route("/api/modules/campaign/reset", methods=["POST"], endpoint="api_reset_campaign")
@login_required
def api_reset_campaign() -> Response:
    """Сбрасывает все локальные правки модуля campaign до исходного состояния игры."""
    with SessionLocal() as session:
        session.execute(
            delete(UserAbilityModel).where(
                UserAbilityModel.user_id == current_user.id,
                UserAbilityModel.module_uid == "campaign",
            )
        )
        session.commit()

    invalidate_user_trees_cache(current_user.id)
    _seed_user_abilities_worker(current_user.id)
    return jsonify({"reset": True})


@modules_bp.route(
    "/api/modules/<uid>/manifest.xml", methods=["GET"], endpoint="api_download_manifest"
)
@login_required
def api_download_manifest(uid: str) -> Response | tuple[Response, int]:
    """Генерирует и отдаёт файл manifest.xml для выбранного модуля пользователя."""
    with SessionLocal() as session:
        mod = session.scalars(
            select(ModModuleModel).where(
                ModModuleModel.user_id == current_user.id,
                ModModuleModel.uid == uid,
            )
        ).first()
        if mod is None:
            return jsonify({"error": "Модуль не найден"}), 404

        xml_content = build_manifest_xml(mod, current_user.username)
        return Response(
            xml_content.encode("utf-8"),
            mimetype="application/xml; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="manifest.xml"'},
        )


@modules_bp.route("/api/modules/<uid>", methods=["DELETE"], endpoint="api_delete_module")
@login_required
def api_delete_module(uid: str) -> Response | tuple[Response, int]:
    """Удаляет пользовательский модуль и все его способности из БД пользователя."""
    clean_uid = uid.strip()
    if not clean_uid or clean_uid.lower() == "campaign":
        return jsonify({"error": "Базовую кампанию удалить нельзя"}), 400

    with SessionLocal() as session:
        mod = session.scalars(
            select(ModModuleModel).where(
                ModModuleModel.user_id == current_user.id,
                ModModuleModel.uid == clean_uid,
            )
        ).first()
        if mod is None:
            return jsonify({"error": "Модуль не найден"}), 404

        session.execute(
            delete(UserAbilityModel).where(
                UserAbilityModel.user_id == current_user.id,
                UserAbilityModel.module_uid == clean_uid,
            )
        )
        session.delete(mod)
        session.commit()

    invalidate_user_trees_cache(current_user.id)
    return jsonify({"deleted": True, "uid": clean_uid})


@modules_bp.route(
    "/api/modules/<uid>/passives", methods=["POST"], endpoint="api_create_module_passive"
)
@login_required
def api_create_module_passive(uid: str) -> Response | tuple[Response, int]:
    """Создаёт пользовательскую пассивную способность в выбранном модуле."""
    clean_uid = uid.strip()
    if not clean_uid or clean_uid.lower() == "campaign":
        return jsonify({"error": "Создавать пассивки можно только в пользовательском модуле"}), 403

    payload = request.get_json(silent=True) or {}
    property_id = int(payload.get("property_id") or 0)
    modifier = float(payload.get("modifier") or 0.0)
    custom_label = str(payload.get("label") or "").strip().upper()

    if property_id <= 0:
        return jsonify({"error": "Выберите характеристику (property)"}), 400

    with SessionLocal() as session:
        max_pid = session.scalar(
            select(func.max(UserPassiveModel.passive_id)).where(
                UserPassiveModel.user_id == current_user.id
            )
        )
        new_pid = max(int(max_pid or 900000) + 1, 900001)
        label = custom_label or f"MOD_PASSIVE_{new_pid}"

        passive_row = UserPassiveModel(
            user_id=current_user.id,
            module_uid=clean_uid,
            passive_id=new_pid,
            label=label,
            property_id=property_id,
            modifier=modifier,
        )
        session.add(passive_row)
        session.commit()

    full_map = get_passives_dictionary(current_user.id, clean_uid)
    return jsonify({"passive": full_map.get(str(new_pid))})


@modules_bp.route(
    "/api/modules/<uid>/passives/<int:passive_id>",
    methods=["DELETE"],
    endpoint="api_delete_module_passive",
)
@login_required
def api_delete_module_passive(uid: str, passive_id: int) -> Response | tuple[Response, int]:
    """Удаляет пользовательскую пассивную способность из выбранного модуля."""
    clean_uid = uid.strip()
    if not clean_uid or clean_uid.lower() == "campaign":
        return jsonify({"error": "Базовые пассивки удалить нельзя"}), 403

    with SessionLocal() as session:
        row = session.scalars(
            select(UserPassiveModel).where(
                UserPassiveModel.user_id == current_user.id,
                UserPassiveModel.module_uid == clean_uid,
                UserPassiveModel.passive_id == passive_id,
            )
        ).first()
        if row is None:
            return jsonify({"error": "Пассивка не найдена"}), 404
        session.delete(row)
        session.commit()

    return jsonify({"deleted": True, "passive_id": passive_id})


@modules_bp.route(
    "/api/modules/<uid>/persistent", methods=["POST"], endpoint="api_create_module_persistent"
)
@login_required
def api_create_module_persistent(uid: str) -> Response | tuple[Response, int]:
    """Создаёт пользовательскую область действия (persistent.gda) в выбранном модуле."""
    clean_uid = uid.strip()
    if not clean_uid or clean_uid.lower() == "campaign":
        return jsonify({"error": "Создавать области можно только в пользовательском модуле"}), 403

    payload = request.get_json(silent=True) or {}
    shape_type = int(payload.get("shape_type") or 1)
    radius = float(payload.get("radius") or 0.0)
    param_2 = float(payload.get("param_2") or 0.0)
    custom_id = int(payload.get("persistent_id") or 0)

    if radius <= 0:
        return jsonify({"error": "Укажите положительный радиус области (в метрах)"}), 400

    with SessionLocal() as session:
        if custom_id > 0:
            exists = session.scalars(
                select(UserPersistentModel.id).where(
                    UserPersistentModel.user_id == current_user.id,
                    UserPersistentModel.module_uid == clean_uid,
                    UserPersistentModel.persistent_id == custom_id,
                )
            ).first()
            if exists is not None:
                return jsonify(
                    {"error": f"Область с ID {custom_id} уже существует в этом модуле"}
                ), 400
            new_aid = custom_id
        else:
            max_aid = session.scalar(
                select(func.max(UserPersistentModel.persistent_id)).where(
                    UserPersistentModel.user_id == current_user.id
                )
            )
            new_aid = max(int(max_aid or 900000) + 1, 900001)

        row = UserPersistentModel(
            user_id=current_user.id,
            module_uid=clean_uid,
            persistent_id=new_aid,
            shape_type=shape_type,
            radius=radius,
            param_2=param_2,
        )
        session.add(row)
        session.commit()

    full_map = get_persistent_dictionary(current_user.id, clean_uid)
    return jsonify({"persistent": full_map.get(str(new_aid))})


@modules_bp.route(
    "/api/modules/<uid>/persistent/<int:persistent_id>",
    methods=["DELETE"],
    endpoint="api_delete_module_persistent",
)
@login_required
def api_delete_module_persistent(uid: str, persistent_id: int) -> Response | tuple[Response, int]:
    """Удаляет пользовательскую область действия из выбранного модуля."""
    clean_uid = uid.strip()
    if not clean_uid or clean_uid.lower() == "campaign":
        return jsonify({"error": "Базовые области удалить нельзя"}), 403

    with SessionLocal() as session:
        row = session.scalars(
            select(UserPersistentModel).where(
                UserPersistentModel.user_id == current_user.id,
                UserPersistentModel.module_uid == clean_uid,
                UserPersistentModel.persistent_id == persistent_id,
            )
        ).first()
        if row is None:
            return jsonify({"error": "Область не найдена"}), 404
        session.delete(row)
        session.commit()

    return jsonify({"deleted": True, "persistent_id": persistent_id})


@modules_bp.route("/api/modules/<uid>/export", methods=["POST"], endpoint="api_export_module")
@login_required
def api_export_module(uid: str) -> Response | tuple[Response, int]:
    """Выборочно экспортирует файлы модуля и фиксирует дату последнего скачивания."""
    clean_uid = uid.strip()
    payload = request.get_json(silent=True) or {}
    parts = payload.get("parts") or []
    strref_mode = str(payload.get("strref_mode") or "addon").strip()
    if not isinstance(parts, list) or not parts:
        return jsonify({"error": "Выберите хотя бы один компонент для экспорта"}), 400

    with SessionLocal() as session:
        mod = session.scalars(
            select(ModModuleModel).where(
                ModModuleModel.user_id == current_user.id,
                ModModuleModel.uid == clean_uid,
            )
        ).first()
        if mod is None:
            return jsonify({"error": "Модуль не найден"}), 404

        files = build_module_export_files(
            user_id=current_user.id,
            mod=mod,
            publisher=current_user.username,
            selected_parts=[str(p) for p in parts],
            strref_mode=strref_mode,
        )
        now_dt = datetime.now(UTC)
        mod.last_exported_at = now_dt
        session.commit()
        exported_str = now_dt.astimezone().strftime("%d.%m.%Y %H:%M")

    if len(files) == 1:
        fname, content = next(iter(files.items()))
        if fname.endswith(".xml"):
            mime = "application/xml"
        elif fname.endswith(".gda"):
            mime = "application/octet-stream"
        else:
            mime = "application/vnd.ms-excel"

        ascii_fallback = "export" + (fname[fname.rfind(".") :] if "." in fname else ".bin")
        encoded_fname = quote(fname, safe="")
        return Response(
            content,
            mimetype=mime,
            headers={
                "Content-Disposition": (
                    f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded_fname}"
                ),
                "X-Export-Filename": encoded_fname,
                "X-Last-Exported-At": exported_str,
            },
        )

    zip_bytes = pack_files_to_zip(files, module_uid=clean_uid)
    zip_name = f"{clean_uid}_export.zip"
    encoded_zip = quote(zip_name)
    return Response(
        zip_bytes,
        mimetype="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_zip}",
            "X-Export-Filename": encoded_zip,
            "X-Last-Exported-At": exported_str,
        },
    )
