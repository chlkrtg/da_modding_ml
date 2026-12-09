"""Blueprint маршрутов дерева способностей (/tree) и управления модами (/api/tree)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request, send_file
from flask import session as flask_session
from flask_login import current_user, login_required

from infrastructure.xls_generator import generate_xls
from services.app_service import AppService
from web.deps import get_app_service, get_tree_service, logger

tree_bp = Blueprint("tree_bp", __name__)


@tree_bp.route("/tree", endpoint="tree_page")
@tree_bp.route("/tree/<class_key>", endpoint="tree_page")
@login_required
def tree_page(class_key: str = "mage") -> str:
    """Интерактивное древо способностей класса и конструктор модов."""
    module_uid = str(request.args.get("module") or "campaign").strip() or "campaign"
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    with get_tree_service() as tree_svc:
        ctx = tree_svc.get_tree_page_context(current_user.id, class_key, module_uid, lang=lang)
    return render_template("tree.html", **ctx)


@tree_bp.route("/api/tree/school", methods=["POST"], endpoint="api_add_tree_school")
@login_required
def api_add_tree_school() -> Response | tuple[Response, int]:
    """Добавляет новую ветку (древо специализации/школы) в выбранный модуль пользователя."""
    payload = request.get_json(silent=True) or {}
    try:
        with get_tree_service() as tree_svc:
            node_dict = tree_svc.add_school(current_user.id, payload)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"node": node_dict})


@tree_bp.route("/api/tree/school", methods=["DELETE"], endpoint="api_delete_tree_school")
@login_required
def api_delete_tree_school() -> Response | tuple[Response, int]:
    """Удаляет пользовательскую ветку (специализацию) и все её узлы из модуля."""
    payload = request.get_json(silent=True) or {}
    module_uid = str(payload.get("module_uid") or "").strip()
    school_prefix = str(payload.get("school_prefix") or "").strip()
    try:
        with get_tree_service() as tree_svc:
            tree_svc.delete_school(current_user.id, module_uid, school_prefix)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"deleted": True, "school_prefix": school_prefix})


@tree_bp.route("/api/tree/ability", methods=["POST"], endpoint="api_add_tree_ability")
@login_required
def api_add_tree_ability() -> Response | tuple[Response, int]:
    """Добавляет новую способность в выбранную школу и модуль пользователя."""
    payload = request.get_json(silent=True) or {}
    try:
        with get_tree_service() as tree_svc:
            node_dict = tree_svc.add_ability(current_user.id, payload)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"node": node_dict})


@tree_bp.route(
    "/api/tree/ability/<int:ability_id>",
    methods=["PUT", "DELETE"],
    endpoint="api_mutate_tree_ability",
)
@login_required
def api_mutate_tree_ability(ability_id: int) -> Response | tuple[Response, int]:
    """Редактирует или удаляет способность в выбранном модуле пользователя."""
    payload = request.get_json(silent=True) or {}
    module_uid = str(payload.get("module_uid") or request.args.get("module") or "campaign").strip()
    try:
        with get_tree_service() as tree_svc:
            if request.method == "DELETE":
                reset_override = str(request.args.get("reset") or "").strip() == "1"
                restored_node = tree_svc.delete_ability(
                    current_user.id, module_uid, ability_id, reset_override
                )
                return jsonify(
                    {
                        "deleted": True,
                        "ability_id": ability_id,
                        "reset": reset_override,
                        "node": restored_node,
                    }
                )
            node_dict = tree_svc.update_ability(current_user.id, module_uid, ability_id, payload)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"node": node_dict})


@tree_bp.route("/export/xls", methods=["POST"], endpoint="export_xls")
@login_required
def export_xls() -> Response | tuple[Response, int]:
    """Экспортирует выбранные узлы дерева в старый формат .xls для ExcelProcessor.exe."""
    data = request.get_json(silent=True) or {}
    nodes_payload: list[dict[str, Any]] = data.get("nodes", [])

    with get_app_service() as service:
        history = service.get_user_history(user_id=current_user.id, limit=100)
        history_map = {p.id: p for p in history}

    abilities = []
    for idx, node in enumerate(nodes_payload):
        pred_id = int(node.get("pred_id", 0))
        pred = history_map.get(pred_id)
        if pred is None:
            continue
        ability = AppService.build_ability_from_prediction(
            ability_id=900010 + idx * 10,
            input_data=pred.input_data,
            prediction=pred.prediction,
            tree_x=int(node.get("tree_x", 125)),
            tree_y=int(node.get("tree_y", 125)),
        )
        abilities.append(ability)

    if not abilities:
        return jsonify({"error": "Нет способностей для экспорта"}), 400

    with tempfile.NamedTemporaryFile(suffix=".xls", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    generate_xls(abilities, tmp_path)
    logger.info("Экспортирован мод (.xls) из %d способностей", len(abilities))
    return send_file(
        tmp_path,
        as_attachment=True,
        download_name="abi_custom_mod.xls",
        mimetype="application/vnd.ms-excel",
    )
