"""Blueprint маршрутов Профиля пользователя (/profile) и управления героями (/api/profile)."""

from __future__ import annotations

from flask import (
    Blueprint,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask import (
    session as flask_session,
)
from flask_login import current_user, login_required
from werkzeug.wrappers import Response as WerkzeugResponse

from web.deps import get_profile_service

profile_bp = Blueprint("profile_bp", __name__)


def _current_lang() -> str:
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    return lang if lang in ("ru", "en") else "ru"


@profile_bp.route("/profile", methods=["GET"], endpoint="profile_page")
@login_required
def profile_page() -> str:
    """Страница профиля аккаунта, персонажей и импорта сохранений DA2."""
    with get_profile_service() as profile_svc:
        ctx = profile_svc.get_page_context(current_user.id, lang=_current_lang())
    return render_template("profile.html", **ctx)


@profile_bp.route("/profile/password", methods=["POST"], endpoint="change_password")
@login_required
def change_password() -> Response | WerkzeugResponse | tuple[Response, int]:
    """Смена пароля учётной записи пользователя."""
    wants_json = request.is_json or "application/json" in request.headers.get("Accept", "")
    data = (request.get_json(silent=True) if request.is_json else request.form) or {}

    old_pass = str(data.get("old_password") or "")
    new_pass = str(data.get("new_password") or "")
    confirm_pass = str(data.get("confirm_password") or "")

    with get_profile_service() as profile_svc:
        ok, msg = profile_svc.change_password(
            current_user.id, old_pass, new_pass, confirm_pass, lang=_current_lang()
        )

    if wants_json:
        return jsonify({"ok": ok, "message": msg}), (200 if ok else 400)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("profile_page"))


@profile_bp.route("/api/profile/characters", methods=["POST"], endpoint="api_create_character")
@login_required
def api_create_character() -> Response | tuple[Response, int]:
    """Создаёт нового персонажа вручную."""
    payload = request.get_json(silent=True) or {}
    with get_profile_service() as profile_svc:
        result = profile_svc.create_character(current_user.id, payload)
    return jsonify({"character": result})


@profile_bp.route(
    "/api/profile/characters/<int:char_id>",
    methods=["PUT", "DELETE"],
    endpoint="api_mutate_character",
)
@login_required
def api_mutate_character(char_id: int) -> Response | tuple[Response, int]:
    """Обновляет характеристики или удаляет персонажа пользователя."""
    with get_profile_service() as profile_svc:
        if request.method == "DELETE":
            deleted = profile_svc.delete_character(current_user.id, char_id)
            if not deleted:
                return jsonify({"error": "Персонаж не найден"}), 404
            return jsonify({"deleted": True, "id": char_id})

        payload = request.get_json(silent=True) or {}
        result = profile_svc.update_character(current_user.id, char_id, payload)
        if result is None:
            return jsonify({"error": "Персонаж не найден"}), 404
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
        with get_profile_service() as profile_svc:
            result = profile_svc.import_das_save(
                user_id=current_user.id,
                filename=str(uploaded.filename),
                raw_bytes=raw_bytes,
                include_companions=include_companions,
                lang=_current_lang(),
            )
    except Exception as exc:
        return jsonify({"error": f"Не удалось разобрать файл сохранения: {exc}"}), 400

    return jsonify(result)
