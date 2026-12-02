"""Blueprint маршрутов диалога с локальной ML-моделью и LLM (/chat)."""

from __future__ import annotations

from typing import Any

import httpx
from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import delete

from infrastructure.db import SessionLocal
from infrastructure.models import PredictionModel
from web.deps import ML_API_URL, get_app_service, logger

chat_bp = Blueprint("chat_bp", __name__)


@chat_bp.route("/chat/status", methods=["GET"], endpoint="chat_status")
@login_required
def chat_status() -> Response:
    """Возвращает статус локального ML-сервиса и удалённой LLM-машины."""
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


@chat_bp.route("/chat", methods=["GET", "POST"], endpoint="chat_page")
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


@chat_bp.route("/chat/clear", methods=["POST"], endpoint="chat_clear")
@login_required
def chat_clear() -> Response | tuple[Response, int]:
    """Удаляет историю диалога пользователя для выбранного режима."""
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode", "")).strip()
    if mode not in ("refactor", "lore", "balance"):
        return jsonify({"error": "Некорректный режим чата"}), 400

    with SessionLocal() as session:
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

    return jsonify({"cleared": True, "mode": mode})
