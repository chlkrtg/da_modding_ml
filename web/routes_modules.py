"""Blueprint маршрутов управления модами (/api/modules) и справочниками (passives, persistent)."""

from __future__ import annotations

from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required

from web.deps import get_tree_service

modules_bp = Blueprint("modules_bp", __name__)


@modules_bp.route("/api/modules", methods=["POST"], endpoint="api_save_module")
@login_required
def api_save_module() -> Response | tuple[Response, int]:
    """Создаёт новый модуль или редактирует паспорт существующего модуля пользователя."""
    payload = request.get_json(silent=True) or {}
    try:
        with get_tree_service() as tree_svc:
            result = tree_svc.save_module(current_user.id, payload)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"module": result})


@modules_bp.route("/api/modules/campaign/reset", methods=["POST"], endpoint="api_reset_campaign")
@login_required
def api_reset_campaign() -> Response:
    """Сбрасывает все локальные правки модуля campaign до исходного состояния игры."""
    with get_tree_service() as tree_svc:
        tree_svc.reset_campaign(current_user.id)
    return jsonify({"reset": True})


@modules_bp.route(
    "/api/modules/<uid>/manifest.xml", methods=["GET"], endpoint="api_download_manifest"
)
@login_required
def api_download_manifest(uid: str) -> Response | tuple[Response, int]:
    """Генерирует и отдаёт файл manifest.xml для выбранного модуля пользователя."""
    try:
        with get_tree_service() as tree_svc:
            xml_content = tree_svc.build_manifest(current_user.id, uid, current_user.username)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    return Response(
        xml_content.encode("utf-8"),
        mimetype="application/xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="manifest.xml"'},
    )


@modules_bp.route("/api/modules/<uid>", methods=["DELETE"], endpoint="api_delete_module")
@login_required
def api_delete_module(uid: str) -> Response | tuple[Response, int]:
    """Удаляет пользовательский модуль и все его способности из БД пользователя."""
    try:
        with get_tree_service() as tree_svc:
            tree_svc.delete_module(current_user.id, uid)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"deleted": True, "uid": uid.strip()})


@modules_bp.route(
    "/api/modules/<uid>/passives", methods=["POST"], endpoint="api_create_module_passive"
)
@login_required
def api_create_module_passive(uid: str) -> Response | tuple[Response, int]:
    """Создаёт пользовательскую пассивную способность в выбранном модуле."""
    payload = request.get_json(silent=True) or {}
    try:
        with get_tree_service() as tree_svc:
            passive = tree_svc.create_passive(current_user.id, uid, payload)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"passive": passive})


@modules_bp.route(
    "/api/modules/<uid>/passives/<int:passive_id>",
    methods=["DELETE"],
    endpoint="api_delete_module_passive",
)
@login_required
def api_delete_module_passive(uid: str, passive_id: int) -> Response | tuple[Response, int]:
    """Удаляет пользовательскую пассивную способность из выбранного модуля."""
    try:
        with get_tree_service() as tree_svc:
            tree_svc.delete_passive(current_user.id, uid, passive_id)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"deleted": True, "passive_id": passive_id})


@modules_bp.route(
    "/api/modules/<uid>/persistent", methods=["POST"], endpoint="api_create_module_persistent"
)
@login_required
def api_create_module_persistent(uid: str) -> Response | tuple[Response, int]:
    """Создаёт пользовательскую область действия (persistent.gda) в выбранном модуле."""
    payload = request.get_json(silent=True) or {}
    try:
        with get_tree_service() as tree_svc:
            persistent = tree_svc.create_persistent(current_user.id, uid, payload)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"persistent": persistent})


@modules_bp.route(
    "/api/modules/<uid>/persistent/<int:persistent_id>",
    methods=["DELETE"],
    endpoint="api_delete_module_persistent",
)
@login_required
def api_delete_module_persistent(uid: str, persistent_id: int) -> Response | tuple[Response, int]:
    """Удаляет пользовательскую область действия из выбранного модуля."""
    try:
        with get_tree_service() as tree_svc:
            tree_svc.delete_persistent(current_user.id, uid, persistent_id)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"deleted": True, "persistent_id": persistent_id})


@modules_bp.route("/api/modules/<uid>/export", methods=["POST"], endpoint="api_export_module")
@login_required
def api_export_module(uid: str) -> Response | tuple[Response, int]:
    """Выборочно экспортирует файлы модуля и фиксирует дату последнего скачивания."""
    payload = request.get_json(silent=True) or {}
    parts = payload.get("parts") or []
    strref_mode = str(payload.get("strref_mode") or "addon").strip()
    real_parts = [p for p in parts if str(p) != "pack_erf"]
    if not isinstance(parts, list) or not real_parts:
        return jsonify({"error": "Выберите хотя бы один компонент для экспорта"}), 400

    try:
        with get_tree_service() as tree_svc:
            files, exported_str, clean_uid = tree_svc.export_module(
                user_id=current_user.id,
                uid=uid,
                username=current_user.username,
                parts=[str(p) for p in parts],
                strref_mode=strref_mode,
            )
            zip_bytes = tree_svc.pack_zip(files, clean_uid) if len(files) > 1 else b""
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404

    if len(files) == 1:
        fname, content = next(iter(files.items()))
        if fname.endswith(".xml"):
            mime = "application/xml"
        elif fname.endswith((".gda", ".erf")):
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


@modules_bp.route(
    "/api/modules/resources.erf", methods=["GET", "POST"], endpoint="api_export_resources_erf"
)
@login_required
def api_export_resources_erf() -> Response:
    """Упаковывает серверные .uti-шаблоны в единый контейнер resources.erf и отдаёт клиенту."""
    from services.item_catalog_service import pack_server_uti_to_resources_erf

    erf_bytes = pack_server_uti_to_resources_erf()
    return Response(
        erf_bytes,
        mimetype="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="resources.erf"',
            "X-Export-Filename": "resources.erf",
        },
    )
