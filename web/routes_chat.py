"""Blueprint маршрутов диалога с локальной ML-моделью и LLM (/chat)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required

from infrastructure.ml_client import HttpMLClient
from web.deps import ML_API_URL, get_app_service, logger

chat_bp = Blueprint("chat_bp", __name__)


@chat_bp.route("/chat/status", methods=["GET"], endpoint="chat_status")
@login_required
def chat_status() -> Response:
    """Возвращает статус локального ML-сервиса и удалённой LLM-машины."""
    client = HttpMLClient(base_url=ML_API_URL)
    data = client.get_health_status()
    return jsonify(
        {
            "local_ml_online": bool(data.get("models_loaded")),
            "llm_online": bool(data.get("llm_online")),
            "llm_model": str(data.get("llm_model") or ""),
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

        lang = "en" if request.cookies.get("da2_lang") == "en" else "ru"
        try:
            with get_app_service() as service:
                features = service.parse_chat_prompt(message)
                features["mode"] = mode
                features["raw_message"] = message
                features["history"] = history
                features["lang"] = lang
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
                    lang=lang,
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
    lang = "en" if request.cookies.get("da2_lang") == "en" else "ru"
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
                lang=lang,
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

    with get_app_service() as service:
        service.clear_chat_history(user_id=current_user.id, mode=mode)

    return jsonify({"cleared": True, "mode": mode})
