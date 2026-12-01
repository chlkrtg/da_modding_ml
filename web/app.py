"""Flask-приложение (пользовательский интерфейс) для Dragon Age Modding ML Suite."""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC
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
from sqlalchemy import text as _sql_text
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

with engine.begin() as _conn:
    _conn.execute(
        _sql_text("ALTER TABLE mod_modules ADD COLUMN IF NOT EXISTS last_exported_at TIMESTAMPTZ")
    )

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
    module_uid = str(request.args.get("module") or "campaign").strip() or "campaign"

    from sqlalchemy import select

    from infrastructure.models import ModModuleModel
    from services.mod_export_service import get_passives_dictionary, get_properties_catalog

    with SessionLocal() as session:
        user_mods = list(
            session.scalars(
                select(ModModuleModel)
                .where(ModModuleModel.user_id == current_user.id)
                .order_by(ModModuleModel.id.asc())
            ).all()
        )

    modules_list: list[dict[str, Any]] = [
        {
            "uid": "campaign",
            "title": "Основная кампания (campaign)",
            "description": "Стандартное древо способностей Dragon Age II"
            " (изменения сохраняются локально).",
            "version": "1.0",
            "image": "",
            "release_date": "",
            "is_builtin": True,
        },
        *[m.to_dict() for m in user_mods],
    ]
    active_module = next(
        (m for m in modules_list if m["uid"] == module_uid),
        next(iter(modules_list)),
    )
    module_uid = str(active_module["uid"])

    trees = build_user_class_trees(current_user.id, class_key, module_uid=module_uid)
    return render_template(
        "tree.html",
        class_key=class_key,
        class_meta=CLASS_META,
        trees=trees,
        nodes_map={str(n["id"]): n for s in trees for n in s["nodes"]},
        modules=modules_list,
        active_module=active_module,
        properties_catalog=get_properties_catalog(),
        passives_map=get_passives_dictionary(current_user.id, module_uid),
    )


@app.route("/api/modules", methods=["POST"])
@login_required
def api_save_module() -> Response | tuple[Response, int]:
    """Создаёт новый модуль или редактирует паспорт существующего модуля пользователя."""
    from sqlalchemy import select, update

    from domain.ability_tree import invalidate_user_trees_cache
    from infrastructure.models import ModModuleModel, UserAbilityModel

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


@app.route("/api/modules/campaign/reset", methods=["POST"])
@login_required
def api_reset_campaign() -> Response:
    """Сбрасывает все локальные правки модуля campaign до исходного состояния игры."""
    from sqlalchemy import delete

    from domain.ability_tree import _seed_user_abilities_worker, invalidate_user_trees_cache
    from infrastructure.models import UserAbilityModel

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


@app.route("/api/modules/<uid>/manifest.xml", methods=["GET"])
@login_required
def api_download_manifest(uid: str) -> Response | tuple[Response, int]:
    """Генерирует и отдаёт файл manifest.xml для выбранного модуля пользователя."""
    from xml.sax.saxutils import escape

    from sqlalchemy import select

    from infrastructure.models import ModModuleModel

    with SessionLocal() as session:
        mod = session.scalars(
            select(ModModuleModel).where(
                ModModuleModel.user_id == current_user.id,
                ModModuleModel.uid == uid,
            )
        ).first()

    if mod is None:
        return jsonify({"error": "Модуль не найден"}), 404

    xml_text = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<Manifest>\n"
        "\t<AddInsList>\n"
        f'\t\t<AddInItem UID="{escape(mod.uid)}" Name="{escape(mod.title)}" '
        'ExtendedModuleUID="dragonage_v1" Priority="100" Enabled="1" State="2" Format="1">\n'
        "\t\t\t<Title>\n"
        f"\t\t\t\t<en-us>{escape(mod.title)}</en-us>\n"
        "\t\t\t</Title>\n"
        "\t\t\t<Description>\n"
        f"\t\t\t\t<en-us>{escape(mod.description)}</en-us>\n"
        "\t\t\t</Description>\n"
        f"\t\t\t<Image>{escape(mod.image)}</Image>\n"
        f"\t\t\t<Version>{escape(mod.version)}</Version>\n"
        "\t\t\t<GameVersion>1.0</GameVersion>\n"
        "\t\t\t<Type>0</Type>\n"
        f"\t\t\t<ReleaseDate>{escape(mod.release_date)}</ReleaseDate>\n"
        "\t\t\t<URL></URL>\n"
        "\t\t\t<Publisher>\n"
        f"\t\t\t\t<en-us>{escape(current_user.username)}</en-us>\n"
        "\t\t\t</Publisher>\n"
        "\t\t\t<PrereqList>\n"
        '\t\t\t\t<PrereqItem Name="dragonage_v1" Type="1"/>\n'
        "\t\t\t</PrereqList>\n"
        "\t\t</AddInItem>\n"
        "\t</AddInsList>\n"
        "</Manifest>\n"
    )
    return Response(
        xml_text,
        mimetype="application/xml",
        headers={"Content-Disposition": 'attachment; filename="manifest.xml"'},
    )


@app.route("/api/modules/<uid>", methods=["DELETE"])
@login_required
def api_delete_module(uid: str) -> Response | tuple[Response, int]:
    """Удаляет пользовательский модуль и все его способности из БД пользователя."""
    from sqlalchemy import delete, select

    from domain.ability_tree import invalidate_user_trees_cache
    from infrastructure.models import ModModuleModel, UserAbilityModel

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


@app.route("/api/modules/<uid>/passives", methods=["POST"])
@login_required
def api_create_module_passive(uid: str) -> Response | tuple[Response, int]:
    """Создаёт пользовательскую пассивную способность в выбранном модуле."""
    from sqlalchemy import func, select

    from infrastructure.models import UserPassiveModel
    from services.mod_export_service import get_passives_dictionary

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


@app.route("/api/modules/<uid>/export", methods=["POST"])
@login_required
def api_export_module(uid: str) -> Response | tuple[Response, int]:
    """Выборочно экспортирует файлы модуля и фиксирует дату последнего скачивания."""
    from datetime import datetime
    from urllib.parse import quote

    from sqlalchemy import select

    from infrastructure.models import ModModuleModel
    from services.mod_export_service import build_module_export_files, pack_files_to_zip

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

    zip_bytes = pack_files_to_zip(files)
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


@app.route("/api/tree/school", methods=["POST"])
@login_required
def api_add_tree_school() -> Response | tuple[Response, int]:
    """Добавляет новую ветку (древо специализации/школы) в выбранный модуль пользователя."""
    from sqlalchemy import func, select

    from domain.ability_tree import invalidate_user_trees_cache
    from infrastructure.models import UserAbilityModel

    payload = request.get_json(silent=True) or {}
    module_uid = str(payload.get("module_uid") or "campaign").strip() or "campaign"

    if module_uid.lower() == "campaign":
        return jsonify({"error": "Базовую кампанию изменять нельзя — создайте новый модуль"}), 403

    class_key = str(payload.get("class_key") or "mage").strip()
    if class_key not in CLASS_META:
        class_key = "mage"

    title = str(payload.get("title") or "").strip()
    raw_code = str(payload.get("code") or "").strip().upper()
    icon = str(payload.get("icon") or "ico_attack").strip() or "ico_attack"
    description = str(payload.get("description") or "").strip()
    is_spec_flag = (
        1 if str(payload.get("is_spec", "1")).strip().lower() in ("1", "true", "yes", "да") else 0
    )

    if not title:
        return jsonify({"error": "Укажите название ветки специализации"}), 400

    class_prefix = str(CLASS_META[class_key]["prefix"])
    clean_code = "".join(c if c.isalnum() or c == "_" else "_" for c in (raw_code or "CUSTOM_SPEC"))
    clean_code = clean_code.strip("_") or "CUSTOM_SPEC"
    if not clean_code.startswith(class_prefix):
        clean_code = f"{class_prefix}{clean_code}"
    if clean_code.endswith("_ROOT"):
        clean_code = clean_code[:-5]

    with SessionLocal() as session:
        existing_prefixes = set(
            session.scalars(
                select(UserAbilityModel.school_prefix).where(
                    UserAbilityModel.user_id == current_user.id,
                    UserAbilityModel.module_uid == module_uid,
                    UserAbilityModel.class_key == class_key,
                )
            ).all()
        )
        base_code = clean_code
        suffix_idx = 2
        while f"{clean_code}_" in existing_prefixes:
            clean_code = f"{base_code}_{suffix_idx}"
            suffix_idx += 1

        school_prefix = f"{clean_code}_"
        root_label = f"{clean_code}_ROOT"

    with SessionLocal() as session:
        max_id = session.scalar(
            select(func.max(UserAbilityModel.ability_id)).where(
                UserAbilityModel.user_id == current_user.id
            )
        )
        base_next = max(int(max_id or 900000), 900000)
        prereq_id = ((base_next // 10) + 1) * 10
        root_id = prereq_id + 1

        existing_custom_roots = list(
            session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == current_user.id,
                    UserAbilityModel.module_uid == module_uid,
                    UserAbilityModel.class_key == class_key,
                    UserAbilityModel.shape == "root",
                    UserAbilityModel.is_custom.is_(True),
                )
            ).all()
        )
        base_gui = {"warrior": 150, "rogue": 250, "mage": 350}.get(class_key, 350)
        used_gui_ids = {
            int((r.raw_fields or {}).get("gui_type_id") or 0) for r in existing_custom_roots
        }
        gui_type_id = base_gui
        while gui_type_id in used_gui_ids:
            gui_type_id += 1

        prereq_ability = UserAbilityModel(
            user_id=current_user.id,
            module_uid=module_uid,
            ability_id=prereq_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=clean_code,
            name=title,
            description="",
            prereq_level=0,
            prereq_investment=0,
            shape="passive",
            is_upgrade=False,
            type_use=3,
            icon="",
            x=0.0,
            y=0.0,
            req_1=0,
            req_2=0,
            cost=0.0,
            cooldown=0.0,
            float_1=0.0,
            float_2=0.0,
            is_custom=True,
            is_deleted=True,
            raw_fields={
                "ID": prereq_id,
                "Label": clean_code,
                "type_category": 6,
                "type_use": 3,
                "is_prereq_hidden": 1,
            },
        )
        root_ability = UserAbilityModel(
            user_id=current_user.id,
            module_uid=module_uid,
            ability_id=root_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=root_label,
            name=title,
            description=description,
            prereq_level=1,
            prereq_investment=0,
            shape="root",
            is_upgrade=False,
            type_use=3,
            icon=icon,
            x=200.0,
            y=65.0,
            req_1=0,
            req_2=0,
            cost=0.0,
            cooldown=0.0,
            float_1=0.0,
            float_2=0.0,
            is_custom=True,
            is_deleted=False,
            raw_fields={
                "ID": root_id,
                "Label": root_label,
                "icon": icon,
                "type_category": 3,
                "type_use": 3,
                "$0CA45F1D": prereq_id,
                "prereq_id": prereq_id,
                "gui_type_id": gui_type_id,
                "is_spec": is_spec_flag,
            },
        )
        session.add(prereq_ability)
        session.add(root_ability)
        session.commit()
        session.refresh(root_ability)
        node_dict = root_ability.to_node_dict()

    invalidate_user_trees_cache(current_user.id)
    return jsonify({"node": node_dict})


@app.route("/api/tree/ability", methods=["POST"])
@login_required
def api_add_tree_ability() -> Response | tuple[Response, int]:
    """Добавляет новую способность в выбранную школу и модуль пользователя."""
    from sqlalchemy import func, select

    from domain.ability_tree import invalidate_user_trees_cache
    from infrastructure.models import UserAbilityModel

    payload = request.get_json(silent=True) or {}
    module_uid = str(payload.get("module_uid") or "campaign").strip() or "campaign"

    if module_uid.lower() == "campaign":
        return jsonify({"error": "Базовую кампанию изменять нельзя — создайте новый модуль"}), 403

    class_key = str(payload.get("class_key") or "mage").strip()
    if class_key not in CLASS_META:
        class_key = "mage"
    school_prefix = str(payload.get("school_prefix") or "").strip()
    if not school_prefix:
        return jsonify({"error": "Не указана ветка (school_prefix)"}), 400

    name = str(payload.get("name") or "Новая способность").strip()
    label = str(payload.get("label") or f"{school_prefix}NEW_ABILITY").strip().upper()
    description = str(payload.get("description") or "").strip()
    shape = str(payload.get("shape") or "active").strip()
    if shape not in ("active", "passive", "modal", "upgrade", "root"):
        shape = "active"
    type_use_map = {"active": 1, "modal": 2, "passive": 3, "upgrade": 4, "root": 3}
    type_use = type_use_map.get(shape, 1)

    icon = str(payload.get("icon") or "ico_attack").strip() or "ico_attack"
    x = float(payload.get("x", 200.0))
    y = float(payload.get("y", 200.0))
    req_1 = int(payload.get("req_1", 0))
    req_2 = int(payload.get("req_2", 0))
    cost = float(payload.get("cost", 20.0))
    cooldown = float(payload.get("cooldown", 15.0))
    float_1 = float(payload.get("float_1", 1.5))
    float_2 = float(payload.get("float_2", 1.0))

    raw_fields: dict[str, Any] = dict(payload.get("raw_fields") or {})
    raw_fields.update(
        {
            "Label": label,
            "icon": icon,
            "type_use": type_use,
            "Cost": cost,
            "cooldown": cooldown,
            "float_1": float_1,
            "float_2": float_2,
            "$AFE104A2": x,
            "$B6FA35E3": y,
            "$B2DE6B6B": req_1,
            "$99F338A8": req_2,
        }
    )

    with SessionLocal() as session:
        if shape == "upgrade" and req_1 > 0:
            existing_sub_ids = set(
                session.scalars(
                    select(UserAbilityModel.ability_id).where(
                        UserAbilityModel.user_id == current_user.id,
                        UserAbilityModel.ability_id >= req_1 + 1,
                        UserAbilityModel.ability_id <= req_1 + 9,
                    )
                ).all()
            )
            new_id = req_1 + 1
            while new_id in existing_sub_ids:
                new_id += 1
        else:
            max_id = session.scalar(
                select(func.max(UserAbilityModel.ability_id)).where(
                    UserAbilityModel.user_id == current_user.id
                )
            )
            base_next = max(int(max_id or 900000), 900000)
            new_id = ((base_next // 10) + 1) * 10
        raw_fields["ID"] = new_id

        ability = UserAbilityModel(
            user_id=current_user.id,
            module_uid=module_uid,
            ability_id=new_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=label,
            name=name,
            description=description,
            prereq_level=int(payload.get("prereq_level", 1)),
            prereq_investment=int(payload.get("prereq_investment", 0)),
            shape=shape,
            is_upgrade=(shape == "upgrade"),
            type_use=type_use,
            icon=icon,
            x=x,
            y=y,
            req_1=req_1,
            req_2=req_2,
            cost=cost,
            cooldown=cooldown,
            float_1=float_1,
            float_2=float_2,
            is_custom=True,
            is_deleted=False,
            raw_fields=raw_fields,
        )
        session.add(ability)
        session.commit()
        session.refresh(ability)
        node_dict = ability.to_node_dict()

    invalidate_user_trees_cache(current_user.id)
    return jsonify({"node": node_dict})


@app.route("/api/tree/ability/<int:ability_id>", methods=["PUT", "DELETE"])
@login_required
def api_mutate_tree_ability(ability_id: int) -> Response | tuple[Response, int]:
    """Редактирует (в т.ч. x/y и поля abi_base) или
    удаляет способность локально для пользователя."""
    from sqlalchemy import select

    from domain.ability_tree import invalidate_user_trees_cache
    from infrastructure.models import UserAbilityModel

    payload = request.get_json(silent=True) or {}
    module_uid = str(payload.get("module_uid") or request.args.get("module") or "campaign").strip()
    if module_uid.lower() == "campaign":
        return jsonify({"error": "Базовую кампанию изменять нельзя — создайте новый модуль"}), 403

    with SessionLocal() as session:
        target = session.scalars(
            select(UserAbilityModel).where(
                UserAbilityModel.user_id == current_user.id,
                UserAbilityModel.module_uid == module_uid,
                UserAbilityModel.ability_id == ability_id,
            )
        ).first()

        if target is None and module_uid != "campaign":
            base_row = session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == current_user.id,
                    UserAbilityModel.module_uid == "campaign",
                    UserAbilityModel.ability_id == ability_id,
                )
            ).first()
            if base_row is not None:
                target = UserAbilityModel(
                    user_id=current_user.id,
                    module_uid=module_uid,
                    ability_id=base_row.ability_id,
                    class_key=base_row.class_key,
                    school_prefix=base_row.school_prefix,
                    label=base_row.label,
                    name=base_row.name,
                    description=base_row.description,
                    prereq_level=base_row.prereq_level,
                    prereq_investment=base_row.prereq_investment,
                    shape=base_row.shape,
                    is_upgrade=base_row.is_upgrade,
                    type_use=base_row.type_use,
                    icon=base_row.icon,
                    x=base_row.x,
                    y=base_row.y,
                    req_1=base_row.req_1,
                    req_2=base_row.req_2,
                    cost=base_row.cost,
                    cooldown=base_row.cooldown,
                    float_1=base_row.float_1,
                    float_2=base_row.float_2,
                    is_custom=base_row.is_custom,
                    is_deleted=False,
                    upgraded_description=base_row.upgraded_description,
                    upgraded_stats=dict(base_row.upgraded_stats or {}),
                    base_stats=dict(base_row.base_stats or {}),
                    raw_fields=dict(base_row.raw_fields or {}),
                )
                session.add(target)

        if target is None:
            return jsonify({"error": "Способность не найдена"}), 404

        if request.method == "DELETE":
            if target.is_custom and target.module_uid == module_uid:
                session.delete(target)
            else:
                target.is_deleted = True
            session.commit()
            invalidate_user_trees_cache(current_user.id)
            return jsonify({"deleted": True, "ability_id": ability_id})

        for text_field in ("name", "label", "description", "icon", "shape"):
            if text_field in payload and payload[text_field] is not None:
                setattr(target, text_field, str(payload[text_field]).strip())

        for int_field in ("prereq_level", "prereq_investment", "req_1", "req_2", "type_use"):
            if int_field in payload and payload[int_field] is not None:
                setattr(target, int_field, int(payload[int_field]))

        for float_field in ("x", "y", "cost", "cooldown", "float_1", "float_2"):
            if float_field in payload and payload[float_field] is not None:
                setattr(target, float_field, float(payload[float_field]))

        merged_raw = dict(target.raw_fields or {})
        incoming_raw = payload.get("raw_fields")
        if isinstance(incoming_raw, dict):
            for rk, rv in incoming_raw.items():
                merged_raw[str(rk)] = rv

        merged_raw.update(
            {
                "Label": target.label,
                "icon": target.icon,
                "Cost": target.cost,
                "cooldown": target.cooldown,
                "float_1": target.float_1,
                "float_2": target.float_2,
                "$AFE104A2": target.x,
                "$B6FA35E3": target.y,
                "$B2DE6B6B": target.req_1,
                "$99F338A8": target.req_2,
            }
        )
        target.raw_fields = merged_raw

        new_base_stats = dict(target.base_stats or {})
        for k in ("cost", "cooldown", "float_1", "float_2"):
            v = float(getattr(target, k))
            if abs(v) > 1e-9:
                new_base_stats[k] = round(v, 2)
            else:
                new_base_stats.pop(k, None)
        for rk, rv in merged_raw.items():
            if rk.startswith(("float_", "int_", "passive_")) and rv not in (None, ""):
                try:
                    num = float(rv)
                    if abs(num) > 1e-9:
                        new_base_stats[rk] = (
                            int(num) if rk.startswith(("int_", "passive_")) else round(num, 2)
                        )
                    else:
                        new_base_stats.pop(rk, None)
                except (TypeError, ValueError):
                    pass
        target.base_stats = new_base_stats
        target.is_deleted = False

        session.commit()
        session.refresh(target)
        node_dict = target.to_node_dict()

    invalidate_user_trees_cache(current_user.id)
    return jsonify({"node": node_dict})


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
