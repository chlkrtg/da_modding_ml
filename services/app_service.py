"""Сервисный слой веб-приложения (аутентификация, ML-запросы, чат, экспорт)."""

from __future__ import annotations

import logging
import re
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from domain.ability import Ability
from domain.ports import (
    MLClientProtocol,
    PredictionRepositoryProtocol,
    UserRepositoryProtocol,
)
from domain.prediction import Prediction
from domain.user import User

logger = logging.getLogger(__name__)

_WARRIOR_KEYWORDS = ("воин", "меч", "щит", "удар", "берсерк", "храмовник", "warrior")
_ROGUE_KEYWORDS = ("разбойник", "кинжал", "лук", "тень", "скрыт", "убийц", "rogue")
_TRANSLIT_MAP: dict[str, str] = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "yo",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}


def _slugify_prompt(message: str) -> str:
    latin_words = re.findall(r"[a-zA-Z0-9]+", message)
    if latin_words:
        return "_".join(latin_words[:4]).upper()
    ru_words = re.findall(r"[а-яА-ЯёЁ]+", message.lower())[:3]
    if not ru_words:
        return "CHAT_GENERATED_SKILL"
    translit = ["".join(_TRANSLIT_MAP.get(ch, "") for ch in w) for w in ru_words]
    slug = "_".join(w.upper() for w in translit if w)
    return slug or "CHAT_GENERATED_SKILL"


class AuthError(Exception):
    """Ошибка регистрации или входа пользователя."""


class AppService:
    """Оркестратор бизнес-сценариев пользовательского интерфейса."""

    def __init__(
        self,
        user_repo: UserRepositoryProtocol,
        prediction_repo: PredictionRepositoryProtocol,
        ml_client: MLClientProtocol,
    ) -> None:
        self._users = user_repo
        self._predictions = prediction_repo
        self._ml = ml_client

    def register_user(self, username: str, password: str) -> User:
        """Регистрирует нового пользователя с хэшированием пароля."""
        clean_name = username.strip()
        if len(clean_name) < 3:
            raise AuthError("Логин должен содержать минимум 3 символа")
        if len(password) < 4:
            raise AuthError("Пароль должен содержать минимум 4 символа")
        if self._users.get_by_username(clean_name) is not None:
            raise AuthError("Пользователь с таким именем уже существует")

        hashed = generate_password_hash(password)
        user = self._users.create(username=clean_name, hashed_password=hashed)
        logger.info("Зарегистрирован новый пользователь: %s (id=%d)", user.username, user.id)
        return user

    def authenticate_user(self, username: str, password: str) -> User:
        """Проверяет логин и пароль пользователя."""
        user = self._users.get_by_username(username.strip())
        if user is None or not check_password_hash(user.hashed_password, password):
            logger.warning("Неудачная попытка входа для логина: %s", username)
            raise AuthError("Неверный логин или пароль")
        logger.info("Пользователь вошёл в систему: %s (id=%d)", user.username, user.id)
        return user

    def get_user_by_id(self, user_id: int) -> User | None:
        """Возвращает пользователя по ID (для Flask-Login)."""
        return self._users.get_by_id(user_id)

    def evaluate_and_save(self, user_id: int, features: dict[str, Any]) -> Prediction:
        """Отправляет признаки в ML API и сохраняет результат в историю."""
        result = self._ml.predict(features)
        saved = self._predictions.create(
            user_id=user_id,
            input_data=features,
            prediction=result,
        )
        logger.info("Сохранено предсказание id=%d для user_id=%d", saved.id, user_id)
        return saved

    def get_user_history(self, user_id: int, limit: int = 50) -> list[Prediction]:
        """Возвращает историю предсказаний пользователя."""
        return self._predictions.list_by_user(user_id=user_id, limit=limit)

    def parse_chat_prompt(self, message: str) -> dict[str, Any]:
        """Преобразует описание способности на естественном языке в признаки для ML API."""
        text = message.lower()

        # Определение класса (1=Воин, 2=Маг, 3=Разбойник)
        type_category = 2
        if any(w in text for w in _WARRIOR_KEYWORDS):
            type_category = 1
        elif any(w in text for w in _ROGUE_KEYWORDS):
            type_category = 3

        # Определение стихии (0=физ, 2=огонь, 3=холод, 4=молния, 5=природа, 8=дух)
        element_type = 0 if type_category in (1, 3) else 8
        if any(w in text for w in ("огон", "огнен", "плам", "метеор", "взрыв", "fire")):
            element_type = 2
        elif any(w in text for w in ("лёд", "лед", "мороз", "холод", "замороз", "cold", "frost")):
            element_type = 3
        elif any(w in text for w in ("молн", "гроз", "электр", "шок", "lightning")):
            element_type = 4
        elif any(w in text for w in ("яд", "природ", "кислот", "nature", "poison")):
            element_type = 5

        # Определение типа активации (1=актив, 2=переключаемая, 3=пассивка)
        type_use = 1
        if any(w in text for w in ("аура", "стойк", "режим", "переключаем", "modal")):
            type_use = 2
        elif any(w in text for w in ("пассив", "постоян", "passive")):
            type_use = 3

        # Таргетинг (1=себя, 4=враг, 12=AoE)
        is_aoe = any(w in text for w in ("площад", "вокруг", "массов", "всех", "aoe", "област"))
        target_type = 12 if is_aoe else 4

        # Извлечение чисел (урон, мана/выносливость, перезарядка)
        cost = 25.0 if type_use in (1, 2) else 0.0
        cost_match = re.search(r"(\d+)\s*(?:ман|вынослив|стоимост|cost)", text)
        if cost_match:
            cost = float(cost_match.group(1))

        cooldown = 20.0 if type_use == 1 else (5.0 if type_use == 2 else 0.0)
        cd_match = re.search(r"(\d+)\s*(?:сек|откат|перезаряд|cd)", text)
        if cd_match:
            cooldown = float(cd_match.group(1))

        damage_mult = 2.0 if type_use == 1 else 0.0
        dmg_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:x|х|урон|множител)", text)
        if dmg_match:
            damage_mult = float(dmg_match.group(1).replace(",", "."))

        label = _slugify_prompt(message)

        return {
            "label": label,
            "description": message.strip(),
            "type_category": type_category,
            "type_use": type_use,
            "cost": cost,
            "cooldown": cooldown,
            "target_type": target_type,
            "target_range": 5 if type_category in (2, 3) else 1,
            "aoe_primary": 301030 if is_aoe else 0,
            "damage_mult": damage_mult,
            "hit_count": 1.0 if damage_mult > 0 else 0.0,
            "duration": 10.0 if type_use == 2 else 0.0,
            "modifier_pct": 0.0,
            "element_type": element_type,
            "active_effects": 1,
            "active_passives": 1 if type_use == 3 else 0,
        }

    @staticmethod
    def build_ability_from_prediction(
        ability_id: int,
        input_data: dict[str, Any],
        prediction: dict[str, Any],
        tree_x: int = 125,
        tree_y: int = 125,
    ) -> Ability:
        """Собирает полноценную сущность Ability (115 полей) на базе прототипа и предсказания."""
        raw_prototypes = prediction.get("prototypes")
        top_proto: dict[str, Any] = (
            raw_prototypes[0]
            if isinstance(raw_prototypes, list) and len(raw_prototypes) > 0
            else {}
        )

        return Ability(
            id=ability_id,
            label=str(prediction.get("suggested_label", input_data.get("label", "CUSTOM_SKILL"))),
            name_strref=0,
            desc_strref=0,
            icon=str(top_proto.get("icon", "ico_attack")),
            tree_x=tree_x,
            tree_y=tree_y,
            type_category=int(input_data.get("type_category", 2)),
            type_cost=1,
            type_use=int(input_data.get("type_use", 1)),
            cost=float(input_data.get("cost", 20.0)),
            cooldown=float(input_data.get("cooldown", 15.0)),
            target_type=int(input_data.get("target_type", 4)),
            target_auto=True,
            target_range=int(input_data.get("target_range", 5)),
            aoe_primary=int(input_data.get("aoe_primary", 0)),
            script=str(top_proto.get("script", "dae_mage_singletarget.ncs")),
            damage_mult=float(input_data.get("damage_mult", 1.5)),
            hit_count=float(input_data.get("hit_count", 1.0)),
            duration=float(input_data.get("duration", 0.0)),
            modifier_pct=float(input_data.get("modifier_pct", 0.0)),
            element_type=int(input_data.get("element_type", 0)),
            lore_score=float(prediction.get("lore_score", 0.0)),
            balance_verdict=str(prediction.get("balance_verdict", "unknown")),
        )
