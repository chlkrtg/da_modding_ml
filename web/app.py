"""Flask-приложение (пользовательский интерфейс) для Dragon Age Modding ML Suite."""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.wrappers import Response as WerkzeugResponse

from domain.ability_tree import CLASS_META, build_user_class_trees
from domain.user import User
from infrastructure import models  # noqa: F401
from infrastructure.db import Base, SessionLocal, engine
from infrastructure.ml_client import HttpMLClient
from infrastructure.repositories import (
    SqlAlchemyPredictionRepository,
    SqlAlchemyUserRepository,
)
from infrastructure.xls_generator import generate_xls
from services.app_service import AppService, AuthError
from web.forms import AbilityForm, AuthForm

Base.metadata.create_all(bind=engine)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

ML_API_URL = os.getenv("ML_API_URL", "http://127.0.0.1:8000")

app = Flask(__name__, template_folder="templates")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-dragon-age-secret-key-change-me")

csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Войдите в систему для доступа к этой странице."
login_manager.login_message_category = "warning"


@contextmanager
def get_app_service() -> Generator[AppService, None, None]:
    """Создаёт сессию БД и собирает AppService с внедрением зависимостей."""
    session = SessionLocal()
    try:
        user_repo = SqlAlchemyUserRepository(session)
        pred_repo = SqlAlchemyPredictionRepository(session)
        ml_client = HttpMLClient(base_url=ML_API_URL)
        yield AppService(user_repo=user_repo, prediction_repo=pred_repo, ml_client=ml_client)
    finally:
        session.close()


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


@app.route("/register", methods=["GET", "POST"])
def register() -> str | WerkzeugResponse:
    """Регистрация нового пользователя."""
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = AuthForm()
    if form.validate_on_submit():
        try:
            with get_app_service() as service:
                user = service.register_user(
                    username=str(form.username.data or ""),
                    password=str(form.password.data or ""),
                )
                login_user(user)
            flash(f"Добро пожаловать в Киркволл, {user.username}!", "success")
            return redirect(url_for("index"))
        except AuthError as exc:
            flash(str(exc), "danger")

    return render_template("auth.html", form=form, mode="register")


@app.route("/login", methods=["GET", "POST"])
def login() -> str | WerkzeugResponse:
    """Вход в систему."""
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = AuthForm()
    if form.validate_on_submit():
        try:
            with get_app_service() as service:
                user = service.authenticate_user(
                    username=str(form.username.data or ""),
                    password=str(form.password.data or ""),
                )
                login_user(user)
            flash(f"С возвращением, {user.username}!", "success")
            return redirect(url_for("index"))
        except AuthError as exc:
            flash(str(exc), "danger")

    return render_template("auth.html", form=form, mode="login")


@app.route("/logout")
@login_required
def logout() -> WerkzeugResponse:
    """Выход из учётной записи."""
    logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("index"))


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


@app.route("/chat/status", methods=["GET"])
@login_required
def chat_status() -> Response:
    """Возвращает статус локального ML-сервиса и удалённой LLM-машины."""
    import httpx

    local_ml_online = False
    llm_online = False
    llm_model = ""
    try:
        resp = httpx.get(f"{ML_API_URL.rstrip('/')}/health", timeout=2.0)
        if resp.status_code == 200:
            data = resp.json()
            local_ml_online = bool(data.get("models_loaded"))
            llm_online = bool(data.get("llm_online"))
            llm_model = str(data.get("llm_model") or "")
    except Exception:
        local_ml_online = False

    return jsonify(
        {
            "local_ml_online": local_ml_online,
            "llm_online": llm_online,
            "llm_model": llm_model,
        }
    )


@app.route("/chat", methods=["GET", "POST"])
@login_required
def chat_page() -> str | tuple[Response, int] | Response:
    """Страница диалога с ML-моделью с сохранением истории по 3 режимам в БД."""
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        message = str(payload.get("message", "")).strip()
        mode = str(payload.get("mode", "refactor")).strip()
        if mode not in ("refactor", "lore", "balance"):
            mode = "refactor"
        history = payload.get("history") if isinstance(payload.get("history"), list) else []

        if not message:
            return jsonify({"error": "Введите описание способности"}), 400

        try:
            with get_app_service() as service:
                features = service.parse_chat_prompt(message)
                features["mode"] = mode
                features["raw_message"] = message
                features["history"] = history
                prediction_record = service.evaluate_and_save(
                    user_id=current_user.id,
                    features=features,
                )
                pred = prediction_record.prediction
                clean_features = {
                    k: v for k, v in features.items() if k not in ("history", "raw_message")
                }
                merged_features = {**clean_features, **(pred.get("llm_fields") or {})}
                reply_text = str(pred.get("llm_reply") or "").strip() or service.format_chat_reply(
                    mode=mode,
                    features=merged_features,
                    prediction=pred,
                )
            return jsonify(
                {
                    "mode": mode,
                    "reply": reply_text,
                    "features": merged_features,
                    "prediction": pred,
                }
            )
        except Exception as exc:
            logger.error("Ошибка в чате /chat: %s", exc)
            return jsonify({"error": str(exc)}), 502

    # Восстанавливаем историю диалогов пользователя из БД по 3 режимам
    initial_sessions: dict[str, list[dict[str, Any]]] = {
        "refactor": [],
        "lore": [],
        "balance": [],
    }
    with get_app_service() as service:
        records = service.get_user_history(user_id=current_user.id, limit=60)
        for rec in reversed(records):
            inp = rec.input_data or {}
            rec_mode = str(inp.get("mode") or "")
            if rec_mode not in initial_sessions:
                continue
            user_text = str(inp.get("raw_message") or inp.get("description") or "").strip()
            if not user_text:
                continue
            pred = rec.prediction or {}
            clean_feat = {k: v for k, v in inp.items() if k not in ("history", "raw_message")}
            merged_feat = {**clean_feat, **(pred.get("llm_fields") or {})}
            reply_text = str(pred.get("llm_reply") or "").strip() or service.format_chat_reply(
                mode=rec_mode,
                features=merged_feat,
                prediction=pred,
            )
            initial_sessions[rec_mode].append(
                {
                    "user_text": user_text,
                    "reply": reply_text,
                    "features": merged_feat,
                    "prediction": pred,
                }
            )

    return render_template("chat.html", initial_sessions=initial_sessions)


@app.route("/chat/clear", methods=["POST"])
@login_required
def chat_clear() -> Response | tuple[Response, int]:
    """Удаляет историю диалога пользователя для выбранного режима."""
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode", "")).strip()
    if mode not in ("refactor", "lore", "balance"):
        return jsonify({"error": "Некорректный режим чата"}), 400

    from sqlalchemy import delete

    from infrastructure.db import SessionLocal
    from infrastructure.models import PredictionModel

    session = SessionLocal()
    try:
        rows = (
            session.query(PredictionModel).filter(PredictionModel.user_id == current_user.id).all()
        )
        ids_to_delete = [
            row.id
            for row in rows
            if isinstance(row.input_data, dict) and row.input_data.get("mode") == mode
        ]
        if ids_to_delete:
            session.execute(delete(PredictionModel).where(PredictionModel.id.in_(ids_to_delete)))
            session.commit()
    finally:
        session.close()

    return jsonify({"cleared": True, "mode": mode})


@app.route("/tree")
@app.route("/tree/<class_key>")
@login_required
def tree_page(class_key: str = "mage") -> str:
    if class_key not in CLASS_META:
        class_key = "mage"
    trees = build_user_class_trees(current_user.id, class_key)
    return render_template(
        "tree.html",
        class_key=class_key,
        class_meta=CLASS_META,
        trees=trees,
        nodes_map={str(n["id"]): n for s in trees for n in s["nodes"]},
    )


@app.route("/export/xls", methods=["POST"])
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

    logger.info(
        "Экспортирован мод (.xls) из %d способностей для user_id=%d",
        len(abilities),
        current_user.id,
    )
    return send_file(
        tmp_path,
        as_attachment=True,
        download_name="abi_custom_mod.xls",
        mimetype="application/vnd.ms-excel",
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
