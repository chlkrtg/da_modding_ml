"""Flask-приложение (точка входа и базовые маршруты) для Dragon Age Modding ML Suite."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for
from flask import session as flask_session
from flask_login import (
    LoginManager,
    current_user,
    login_required,
)
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import text as _sql_text

from domain.i18n import get_translator
from domain.user import User
from infrastructure import models  # noqa: F401
from infrastructure.bioware import (
    load_passive_abilities_map,
    load_properties_map,
    load_tlk_strings,
)
from infrastructure.db import Base, engine
from infrastructure.ml_client import HttpMLClient
from web.deps import ML_API_URL, get_app_service, logger
from web.forms import AbilityForm
from web.routes_auth import auth_bp
from web.routes_chat import chat_bp
from web.routes_gear import gear_bp
from web.routes_modules import modules_bp
from web.routes_profile import profile_bp
from web.routes_tree import tree_bp

Base.metadata.create_all(bind=engine)
# Прогрев кэшей при запуске приложения
load_tlk_strings()
load_passive_abilities_map()
load_properties_map()

if engine.dialect.name == "postgresql":
    with engine.begin() as _conn:
        _conn.execute(
            _sql_text(
                "ALTER TABLE mod_modules ADD COLUMN IF NOT EXISTS last_exported_at TIMESTAMPTZ"
            )
        )

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = Flask(__name__, template_folder="templates")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-dragon-age-secret-key-change-me")

_ROOT_ENV = Path(__file__).resolve().parent.parent / ".env"


@app.before_request
def check_maintenance_mode() -> Any:
    """Показывает экран технических работ со статусом 503 при MAINTENANCE_MODE=1."""
    env_cfg = dotenv_values(_ROOT_ENV) if _ROOT_ENV.exists() else {}
    raw_flag = env_cfg.get("MAINTENANCE_MODE")
    flag = (
        str(raw_flag if raw_flag is not None else os.getenv("MAINTENANCE_MODE", "")).strip().lower()
    )
    if flag not in ("1", "true", "yes", "on"):
        return None
    if request.path.startswith("/static/") or request.path.startswith("/lang/"):
        return None

    raw_token = env_cfg.get("MAINTENANCE_BYPASS_TOKEN")
    bypass_token = str(
        raw_token if raw_token is not None else os.getenv("MAINTENANCE_BYPASS_TOKEN", "")
    ).strip()

    if bypass_token:
        # 1. Если зашли по секретной ссылке ?bypass=... — ставим куку и пускаем на страницу
        if request.args.get("bypass") == bypass_token:
            clean_url = request.path
            resp = redirect(clean_url)
            resp.set_cookie(
                "da2_maint_bypass",
                bypass_token,
                max_age=60 * 60 * 24,
                httponly=True,
                samesite="Lax",
            )
            return resp
        # 2. Если секретная кука уже установлена — пускаем свободно
        if request.cookies.get("da2_maint_bypass") == bypass_token:
            return None

    resp = app.make_response((render_template("maintenance.html"), 503))
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


@app.context_processor
def inject_i18n() -> dict[str, Any]:
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    if lang not in ("ru", "en"):
        lang = "ru"
    tr = get_translator(lang)
    return {
        "current_lang": lang,
        "i18n": tr,
        "all_i18n": {"ru": get_translator("ru"), "en": get_translator("en")},
        "t": lambda key: tr.get(key, key),
    }


@app.route("/lang/<lang_code>", methods=["GET", "POST"], endpoint="set_language")
def set_language(lang_code: str) -> Any:
    norm_lang = lang_code.strip().lower()
    if norm_lang not in ("ru", "en"):
        norm_lang = "ru"
    flask_session["lang"] = norm_lang
    wants_json = (
        request.args.get("ajax") == "1"
        or request.is_json
        or "application/json" in request.headers.get("Accept", "")
    )
    if wants_json:
        resp: Any = jsonify({"lang": norm_lang, "i18n": get_translator(norm_lang)})
    else:
        resp = redirect(request.referrer or url_for("index"))
    resp.set_cookie("da2_lang", norm_lang, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Войдите в систему для доступа к этой странице."
login_manager.login_message_category = "warning"

app.register_blueprint(auth_bp)
app.register_blueprint(chat_bp)
app.register_blueprint(tree_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(gear_bp)
app.register_blueprint(modules_bp)

# Сохраняем короткие имена эндпоинтов для совместимости с url_for() во всех шаблонах
app.add_url_rule(
    "/privacy",
    endpoint="privacy_page",
    view_func=app.view_functions["auth_bp.privacy_page"],
)
app.add_url_rule(
    "/about",
    endpoint="about_page",
    view_func=app.view_functions["auth_bp.about_page"],
)
app.add_url_rule(
    "/register",
    endpoint="register",
    view_func=app.view_functions["auth_bp.register"],
    methods=["GET", "POST"],
)
app.add_url_rule(
    "/login",
    endpoint="login",
    view_func=app.view_functions["auth_bp.login"],
    methods=["GET", "POST"],
)
app.add_url_rule(
    "/logout",
    endpoint="logout",
    view_func=app.view_functions["auth_bp.logout"],
)

# Сохраняем короткие имена эндпоинтов для совместимости с url_for() во всех шаблонах
app.add_url_rule("/gear", endpoint="gear_page", view_func=app.view_functions["gear_bp.gear_page"])
app.add_url_rule(
    "/profile", endpoint="profile_page", view_func=app.view_functions["profile_bp.profile_page"]
)
app.add_url_rule(
    "/profile/password",
    endpoint="change_password",
    view_func=app.view_functions["profile_bp.change_password"],
    methods=["POST"],
)
app.add_url_rule(
    "/chat",
    endpoint="chat_page",
    view_func=app.view_functions["chat_bp.chat_page"],
    methods=["GET", "POST"],
)
app.add_url_rule(
    "/chat/status",
    endpoint="chat_status",
    view_func=app.view_functions["chat_bp.chat_status"],
    methods=["GET"],
)
app.add_url_rule(
    "/chat/clear",
    endpoint="chat_clear",
    view_func=app.view_functions["chat_bp.chat_clear"],
    methods=["POST"],
)
app.add_url_rule("/tree", endpoint="tree_page", view_func=app.view_functions["tree_bp.tree_page"])
app.add_url_rule(
    "/tree/<class_key>", endpoint="tree_page", view_func=app.view_functions["tree_bp.tree_page"]
)
app.add_url_rule(
    "/api/modules/<uid>/export",
    endpoint="api_export_module",
    view_func=app.view_functions["modules_bp.api_export_module"],
    methods=["POST"],
)


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    """Загружает пользователя для Flask-Login по строковому ID."""
    if not user_id.isdigit():
        return None
    with get_app_service() as service:
        return service.get_user_by_id(int(user_id))


@app.route("/")
def index() -> str:
    """Главная страница в стиле загрузочного экрана Dragon Age 2."""
    with get_app_service() as service:
        ml_online = HttpMLClient(base_url=ML_API_URL).health()
        history_count = (
            len(service.get_user_history(current_user.id)) if current_user.is_authenticated else 0
        )
    return render_template("index.html", ml_online=ml_online, history_count=history_count)


@app.route("/model", methods=["GET", "POST"])
@login_required
def model_page() -> str:
    """Форма точного ввода параметров способности и вызов ML API."""
    form = AbilityForm()
    prediction_result: dict[str, Any] | None = None

    if form.validate_on_submit():
        is_aoe = int(form.target_type.data or 4) == 12
        payload: dict[str, Any] = {
            "label": str(form.label.data or "CUSTOM_ABILITY"),
            "description": str(form.description.data or ""),
            "type_category": int(form.type_category.data or 2),
            "type_use": int(form.type_use.data or 1),
            "cost": float(form.cost.data or 0.0),
            "cooldown": float(form.cooldown.data or 0.0),
            "target_type": int(form.target_type.data or 4),
            "target_range": int(form.target_range.data or 5),
            "aoe_primary": 301030 if is_aoe else 0,
            "damage_mult": float(form.damage_mult.data or 0.0),
            "hit_count": float(form.hit_count.data or 1.0),
            "duration": float(form.duration.data or 0.0),
            "modifier_pct": float(form.modifier_pct.data or 0.0),
            "element_type": int(form.element_type.data or 0),
            "active_effects": 1,
            "active_passives": 1 if int(form.type_use.data or 1) == 3 else 0,
        }
        try:
            with get_app_service() as service:
                saved = service.evaluate_and_save(user_id=current_user.id, features=payload)
                prediction_result = saved.prediction
            flash("Способность проанализирована и сохранена в историю!", "success")
        except Exception as exc:
            logger.error("Ошибка при вызове ML API со страницы /model: %s", exc)
            flash(f"Не удалось получить ответ от ML API: {exc}", "danger")

    return render_template("model.html", form=form, result=prediction_result)


@app.route("/history")
@login_required
def history_page() -> str:
    """Страница истории запросов пользователя."""
    with get_app_service() as service:
        items = service.get_user_history(user_id=current_user.id)
    return render_template("history.html", items=items)


@app.errorhandler(404)
def page_not_found(err: Any) -> Any:
    """Атмосферный экран 404 с Гоблинами."""
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not Found"}), 404
    return (
        render_template(
            "error.html",
            page_title_key="err_404_page_title",
            badge_key="err_404_badge",
            heading_key="err_404_heading",
            desc_key="err_404_desc",
            video_file="error_404.mp4",
        ),
        404,
    )


@app.errorhandler(403)
def forbidden_page(err: Any) -> Any:
    """Атмосферный экран 403 с Флемет."""
    if request.path.startswith("/api/"):
        return jsonify({"error": "Forbidden"}), 403
    return (
        render_template(
            "error.html",
            page_title_key="err_403_page_title",
            badge_key="err_403_badge",
            heading_key="err_403_heading",
            desc_key="err_403_desc",
            video_file="error_403.mp4",
        ),
        403,
    )


@app.route("/fade-forbidden")
def trigger_403() -> Any:
    abort(403)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
