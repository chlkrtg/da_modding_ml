"""WTForms с CSRF-защитой для веб-интерфейса Flask."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    FloatField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Regexp

from domain.validators import (
    PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN,
    PASSWORD_PATTERN,
    USERNAME_MAX_LEN,
    USERNAME_MIN_LEN,
    USERNAME_PATTERN,
)


class AuthForm(FlaskForm):
    """Форма входа и регистрации."""

    username = StringField(
        "Имя пользователя",
        validators=[
            DataRequired(),
            Length(min=USERNAME_MIN_LEN, max=USERNAME_MAX_LEN),
            Regexp(USERNAME_PATTERN),
        ],
    )
    password = PasswordField(
        "Пароль",
        validators=[
            DataRequired(),
            Length(min=PASSWORD_MIN_LEN, max=PASSWORD_MAX_LEN),
            Regexp(PASSWORD_PATTERN),
        ],
    )
    submit = SubmitField("Продолжить")


class RegisterForm(AuthForm):
    """Форма регистрации нового пользователя с раздельным принятием условий и согласия 152-ФЗ."""

    agree_terms = BooleanField(
        "Accept Terms of Use",
        default=False,
        validators=[DataRequired()],
    )
    agree_privacy = BooleanField(
        "Consent to Personal Data Processing",
        default=False,
        validators=[DataRequired()],
    )


class AbilityForm(FlaskForm):
    """Форма точного ввода параметров способности."""

    label = StringField(
        "Системное имя (Label)",
        default="FIRE_NOVA",
        validators=[DataRequired(), Length(min=2, max=64)],
    )
    description = TextAreaField(
        "Описание идеи (для поиска прототипов)",
        default="Огненный взрыв по площади вокруг мага",
    )
    type_category = SelectField(
        "Класс",
        coerce=int,
        choices=[(1, "Воин (Warrior)"), (2, "Маг (Mage)"), (3, "Разбойник (Rogue)")],
        default=2,
    )
    type_use = SelectField(
        "Тип активации",
        coerce=int,
        choices=[
            (1, "Активная (Active)"),
            (2, "Переключаемая (Sustained)"),
            (3, "Пассивная (Passive)"),
        ],
        default=1,
    )
    cost = FloatField(
        "Стоимость (Мана / Выносливость)",
        default=30.0,
        validators=[NumberRange(min=0.0, max=500.0)],
    )
    cooldown = FloatField(
        "Перезарядка (сек)",
        default=20.0,
        validators=[NumberRange(min=0.0, max=600.0)],
    )
    target_type = SelectField(
        "Тип цели",
        coerce=int,
        choices=[
            (1, "На себя (Self)"),
            (4, "Одиночная цель (Single Target)"),
            (12, "По площади (AoE)"),
        ],
        default=12,
    )
    target_range = IntegerField(
        "Дальность (м)",
        default=5,
        validators=[NumberRange(min=0, max=50)],
    )
    damage_mult = FloatField(
        "Множитель урона (float_1)",
        default=2.2,
        validators=[NumberRange(min=0.0, max=50.0)],
    )
    hit_count = FloatField(
        "Число ударов / тиков (float_2)",
        default=1.0,
        validators=[NumberRange(min=0.0, max=50.0)],
    )
    duration = FloatField(
        "Длительность (сек, float_3)",
        default=0.0,
        validators=[NumberRange(min=0.0, max=300.0)],
    )
    modifier_pct = FloatField(
        "Модификатор % (float_5)",
        default=0.0,
        validators=[NumberRange(min=-100.0, max=500.0)],
    )
    element_type = SelectField(
        "Стихия (int_1)",
        coerce=int,
        choices=[
            (0, "Физический (Physical)"),
            (2, "Огонь (Fire)"),
            (3, "Холод (Cold)"),
            (4, "Молния (Electricity)"),
            (5, "Природа (Nature)"),
            (8, "Дух (Spirit)"),
        ],
        default=2,
    )
    submit = SubmitField("Оценить способность через ML")
