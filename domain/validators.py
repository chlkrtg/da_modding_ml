"""Чистые доменные правила валидации учётных данных и пользовательского ввода."""

from __future__ import annotations

import re

USERNAME_MIN_LEN = 3
USERNAME_MAX_LEN = 32
PASSWORD_MIN_LEN = 6
PASSWORD_MAX_LEN = 128

USERNAME_PATTERN = rf"^[a-zA-Z0-9_-]{{{USERNAME_MIN_LEN},{USERNAME_MAX_LEN}}}$"
USERNAME_RE = re.compile(USERNAME_PATTERN)


def validate_username(raw_username: str) -> tuple[bool, str]:
    """Проверяет логин: 3–32 символа, только латиница, цифры, '_' и '-', без пробелов."""
    clean = str(raw_username or "").strip()
    if not USERNAME_RE.match(clean):
        return False, "auth_err_user"
    return True, ""


PASSWORD_PATTERN = rf"^[\x21-\x7e]{{{PASSWORD_MIN_LEN},{PASSWORD_MAX_LEN}}}$"
PASSWORD_RE = re.compile(PASSWORD_PATTERN)


def validate_password(raw_password: str) -> tuple[bool, str]:
    """Проверяет пароль: от 6 до 128 символов, только латиница,
    цифры и спецсимволы ASCII без пробелов."""
    pwd = str(raw_password or "")
    if not PASSWORD_RE.match(pwd):
        return False, "auth_err_pass"
    return True, ""
