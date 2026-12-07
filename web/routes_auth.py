"""Blueprint маршрутов аутентификации (/login, /register, /logout) и политики ПД (/privacy)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.wrappers import Response as WerkzeugResponse

from services.app_service import AuthError
from web.deps import get_app_service
from web.forms import AuthForm, RegisterForm

auth_bp = Blueprint("auth_bp", __name__)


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
                )
                login_user(user)
            flash(f"Добро пожаловать в Киркволл, {user.username}!", "success")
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
            flash(f"С возвращением, {user.username}!", "success")
            return redirect(url_for("index"))
        except AuthError as exc:
            flash(str(exc), "danger")

    return render_template("auth.html", form=form, mode="login")


@auth_bp.route("/logout", endpoint="logout")
@login_required
def logout() -> WerkzeugResponse:
    """Выход из учётной записи."""
    logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("index"))


@auth_bp.route("/about", methods=["GET"], endpoint="about_page")
def about_page() -> str:
    """Страница описания архитектуры и возможностей приложения."""
    return render_template("about.html")
