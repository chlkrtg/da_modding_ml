"""Blueprint маршрутов аутентификации (/login, /register, /logout) и политики ПД (/privacy)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask import session as flask_session
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.wrappers import Response as WerkzeugResponse

from domain.i18n import get_translator
from services.app_service import AuthError
from web.deps import get_app_service
from web.forms import AuthForm, RegisterForm

auth_bp = Blueprint("auth_bp", __name__)


def _current_lang() -> str:
    lang = str(flask_session.get("lang") or request.cookies.get("da2_lang") or "ru").lower()
    return lang if lang in ("ru", "en") else "ru"


@auth_bp.route("/privacy", methods=["GET"], endpoint="privacy_page")
def privacy_page() -> str:
    """Страница Политики конфиденциальности и согласия на обработку персональных данных."""
    return render_template("privacy.html")


@auth_bp.route("/register", methods=["GET", "POST"], endpoint="register")
def register() -> str | WerkzeugResponse:
    """Регистрация нового пользователя с проверкой согласия на обработку ПД."""
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = RegisterForm()
    if form.validate_on_submit():
        try:
            with get_app_service() as service:
                user = service.register_user(
                    username=str(form.username.data or ""),
                    password=str(form.password.data or ""),
                    lang=_current_lang(),
                )
                login_user(user)
            return redirect(url_for("index"))
        except AuthError as exc:
            flash(str(exc), "danger")

    return render_template("auth.html", form=form, mode="register")


@auth_bp.route("/login", methods=["GET", "POST"], endpoint="login")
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
            return redirect(url_for("index"))
        except AuthError as exc:
            flash(str(exc), "danger")

    return render_template("auth.html", form=form, mode="login")


@auth_bp.route("/logout", endpoint="logout")
@login_required
def logout() -> WerkzeugResponse:
    """Выход из учётной записи."""
    logout_user()
    return redirect(url_for("index"))


@auth_bp.route("/about", methods=["GET"], endpoint="about_page")
def about_page() -> str:
    """Страница описания архитектуры и возможностей приложения."""
    return render_template("about.html")


@auth_bp.route("/privacy/revoke", methods=["POST"], endpoint="revoke_consent")
@login_required
def revoke_consent() -> WerkzeugResponse:
    """Отзыв согласия на обработку ПДн и полное удаление учётной записи пользователя."""
    lang = _current_lang()
    tr = get_translator(lang)
    uid = int(current_user.id)

    with get_app_service() as service:
        service.delete_user_account(uid)

    logout_user()
    flash(tr["priv_revoked_ok"], "info")
    return redirect(url_for("index"))
