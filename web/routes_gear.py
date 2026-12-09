"""Blueprint маршрутов Снаряжения и Калькулятора характеристик (/gear)."""

from __future__ import annotations

from flask import Blueprint, Response, jsonify, render_template, request
from flask import session as flask_session
from flask_login import current_user, login_required

from domain.i18n import get_translator
from web.deps import get_gear_service

gear_bp = Blueprint("gear_bp", __name__)


def _current_lang() -> str:
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    return lang if lang in ("ru", "en") else "ru"


@gear_bp.route("/gear", methods=["GET"], endpoint="gear_page")
@login_required
def gear_page() -> str:
    """Страница Снаряжения и Калькулятора боевых характеристик персонажа."""
    selected_char_id = request.args.get("char", type=int)
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    with get_gear_service() as gear_svc:
        ctx = gear_svc.get_page_context(current_user.id, selected_char_id, lang=lang)
    return render_template("gear.html", **ctx)


@gear_bp.route("/api/gear/items", methods=["POST"], endpoint="api_create_gear_item")
@login_required
def api_create_gear_item() -> Response | tuple[Response, int]:
    """Создаёт новый предмет снаряжения вручную."""
    payload = request.get_json(silent=True) or {}
    with get_gear_service() as gear_svc:
        result = gear_svc.create_item(current_user.id, payload)
    return jsonify({"item": result})


@gear_bp.route(
    "/api/gear/items/<int:item_id>",
    methods=["PUT", "DELETE"],
    endpoint="api_mutate_gear_item",
)
@login_required
def api_mutate_gear_item(item_id: int) -> Response | tuple[Response, int]:
    """Редактирует или удаляет предмет снаряжения пользователя."""
    with get_gear_service() as gear_svc:
        if request.method == "DELETE":
            deleted = gear_svc.delete_item(current_user.id, item_id)
            if not deleted:
                return jsonify(
                    {"error": get_translator(_current_lang())["gear_err_not_found"]}
                ), 404
            return jsonify({"deleted": True, "id": item_id})

        payload = request.get_json(silent=True) or {}
        result = gear_svc.update_item(current_user.id, item_id, payload)
        if result is None:
            return jsonify({"error": get_translator(_current_lang())["gear_err_not_found"]}), 404
    return jsonify({"item": result})


@gear_bp.route("/api/gear/items/import-uti", methods=["POST"], endpoint="api_import_uti_item")
@login_required
def api_import_uti_item() -> Response | tuple[Response, int]:
    """Импортирует один или несколько предметов из файлов Dragon Age II (.uti / .xml) в БД."""
    uploaded_files = [f for f in request.files.getlist("uti_file") if f and f.filename]
    if not uploaded_files:
        return jsonify({"error": get_translator(_current_lang())["gear_err_no_uti"]}), 400

    files_data = [(str(f.filename), f.read()) for f in uploaded_files]
    with get_gear_service() as gear_svc:
        imported_items, errors = gear_svc.import_uti_files(current_user.id, files_data)

    if not imported_items and errors:
        return jsonify({"error": "; ".join(errors)}), 400

    return jsonify(
        {
            "items": imported_items,
            "item": imported_items[0] if imported_items else None,
            "errors": errors,
        }
    )


@gear_bp.route("/api/gear/sync", methods=["POST"], endpoint="api_sync_gear_items")
@login_required
def api_sync_gear_items() -> Response:
    """Асинхронно синхронизирует базовые предметы .uti сервера для пользователя."""
    with get_gear_service() as gear_svc:
        synced_count = gear_svc._repo.sync_server_items(current_user.id)
    return jsonify({"ok": True, "synced": synced_count})
