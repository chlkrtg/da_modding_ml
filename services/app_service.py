"""Сервисный слой веб-приложения (аутентификация, ML-запросы, чат, экспорт)."""

from __future__ import annotations

import logging
import re
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from domain.ability import Ability
from domain.i18n import get_translator
from domain.ports import (
    MLClientProtocol,
    PredictionRepositoryProtocol,
    UserRepositoryProtocol,
)
from domain.prediction import Prediction
from domain.user import User
from domain.validators import validate_password, validate_username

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

_DA2_STEM_TRANSLATIONS: list[tuple[str, str]] = [
    ("ал", "CRIMSON"),
    ("багров", "CRIMSON"),
    ("кровав", "BLOOD"),
    ("кров", "BLOOD"),
    ("пульс", "PULSE"),
    ("взрыв", "BLAST"),
    ("вспышк", "FLASH"),
    ("волн", "WAVE"),
    ("огн", "FIRE"),
    ("плам", "FLAME"),
    ("пыла", "BLAZING"),
    ("метеор", "METEOR"),
    ("лед", "ICE"),
    ("лёд", "ICE"),
    ("мороз", "FROST"),
    ("холод", "COLD"),
    ("молн", "LIGHTNING"),
    ("гроз", "STORM"),
    ("шок", "SHOCK"),
    ("буря", "TEMPEST"),
    ("тен", "SHADOW"),
    ("тьм", "DARK"),
    ("мрак", "GLOOM"),
    ("дух", "SPIRIT"),
    ("смерт", "DEATH"),
    ("некро", "NECRO"),
    ("порч", "BLIGHT"),
    ("чум", "PLAGUE"),
    ("свет", "LIGHT"),
    ("исцел", "HEAL"),
    ("леч", "HEAL"),
    ("щит", "SHIELD"),
    ("барьер", "BARRIER"),
    ("аур", "AURA"),
    ("стойк", "STANCE"),
    ("печать", "GLYPH"),
    ("удар", "STRIKE"),
    ("выпад", "LUNGE"),
    ("рассеч", "CLEAVE"),
    ("вихр", "WHIRLWIND"),
    ("выстрел", "SHOT"),
    ("стрел", "ARROW"),
    ("град", "HAIL"),
    ("кинжал", "DAGGER"),
    ("яд", "POISON"),
    ("кислот", "ACID"),
    ("телепорт", "BLINK"),
    ("шаг", "STEP"),
    ("рывок", "RUSH"),
    ("прыжок", "LEAP"),
    ("оглуш", "STUN"),
    ("гнев", "WRATH"),
    ("яр", "FURY"),
    ("страх", "HORROR"),
    ("ужас", "TERROR"),
    ("обет", "VOW"),
    ("суд", "JUDGMENT"),
    ("адск", "INFERNAL"),
    ("сфер", "ORB"),
]

_STOP_WORDS_RU: set[str] = {
    "каждые",
    "каждый",
    "каждую",
    "секунду",
    "секунды",
    "секунд",
    "наносит",
    "врагу",
    "врагам",
    "цели",
    "урон",
    "магии",
    "равный",
    "если",
    "рядом",
    "этот",
    "при",
    "для",
    "или",
    "после",
    "затем",
    "всех",
    "вокруг",
}


def _translate_ru_word(word: str) -> str:
    w = word.lower()
    for stem, eng in _DA2_STEM_TRANSLATIONS:
        if w.startswith(stem):
            return eng
    return "".join(_TRANSLIT_MAP.get(ch, "") for ch in w).upper()


def _slugify_prompt(message: str) -> str:
    title_part = message.split(":", 1).pop(0).strip() if ":" in message else message
    latin_words = [w for w in re.findall(r"[a-zA-Z]+", title_part) if len(w) >= 3]
    if latin_words:
        return "_".join(latin_words[:3]).upper()
    ru_words = [
        w
        for w in re.findall(r"[а-яА-ЯёЁ]+", title_part.lower())
        if len(w) >= 3 and w not in _STOP_WORDS_RU
    ][:3]
    if not ru_words:
        return "CHAT_GENERATED_SKILL"
    translated = [_translate_ru_word(w) for w in ru_words]
    slug = "_".join(w for w in translated if w)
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

    def register_user(self, username: str, password: str, lang: str = "ru") -> User:
        """Регистрирует нового пользователя с проверкой правил и хэшированием пароля."""
        tr = get_translator(lang)
        clean_name = username.strip()
        ok_user, user_err = validate_username(clean_name)
        if not ok_user:
            raise AuthError(tr[user_err])
        ok_pass, pass_err = validate_password(password)
        if not ok_pass:
            raise AuthError(tr[pass_err])
        if self._users.get_by_username(clean_name) is not None:
            raise AuthError(
                "A user with this username already exists"
                if lang == "en"
                else "Пользователь с таким именем уже существует"
            )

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

    def delete_user_account(self, user_id: int) -> bool:
        """Удаляет учётную запись пользователя и все связанные с ней данные."""
        return self._users.delete_by_id(user_id)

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
        """Возвращает историю разборов способностей пользователя (без лор-чата)."""
        all_rows = self._predictions.list_by_user(user_id=user_id, limit=limit * 3)
        abilities_only = [
            row
            for row in all_rows
            if row.prediction.get("is_ability_analysis", True) is not False
            and row.input_data.get("mode") != "lore"
        ]
        return abilities_only[:limit]

    def clear_chat_history(self, user_id: int, mode: str) -> int:
        """Удаляет историю сообщений пользователя для выбранной ветки чата."""
        return self._predictions.delete_by_user_and_mode(user_id=user_id, mode=mode)

    def parse_chat_prompt(self, message: str) -> dict[str, Any]:
        """Преобразует описание способности на естественном языке в полные поля движка DA2."""
        raw_msg = message.strip()
        lines_with_colon = [ln.strip() for ln in raw_msg.splitlines() if ":" in ln]
        if lines_with_colon:
            raw_title, rest_first_line = [
                part.strip() for part in lines_with_colon[0].split(":", 1)
            ]
            other_lines = [
                ln.strip() for ln in raw_msg.splitlines() if ln.strip() != lines_with_colon[0]
            ]
            clean_description = "\n".join([rest_first_line, *other_lines]).strip()
            # Убираем разговорные вступления вроде «Как тебе способность? Тысяча порезов»
            if "?" in raw_title:
                after_q = raw_title.rsplit("?", 1)[-1].strip()
                if after_q:
                    raw_title = after_q
            raw_title = re.sub(
                r"^(?:как\s+тебе|оцени|разбери|проверь|создай|придумай)\s+(?:способност\w*|умени\w*|заклинан\w*|талант\w*)\s*[–—.,!?-]?\s*",
                "",
                raw_title,
                flags=re.IGNORECASE,
            ).strip()
            ability_name = re.sub(
                r"^(?:пассивн\w+\s+эффект|пассивн\w+|активн\w+)\s*[–—:-]\s*",
                "",
                raw_title,
                flags=re.IGNORECASE,
            ).strip()
        else:
            ability_name = ""
            clean_description = raw_msg

        text = clean_description.lower()
        full_lower = raw_msg.lower()
        used_spans: list[tuple[int, int]] = []

        def _is_used(start: int, end: int) -> bool:
            return any(not (end <= s or start >= e) for s, e in used_spans)

        # Определение класса (1=Воин, 2=Маг, 3=Разбойник)
        type_category = 2
        if any(w in full_lower for w in _WARRIOR_KEYWORDS):
            type_category = 1
        elif any(w in full_lower for w in _ROGUE_KEYWORDS):
            type_category = 3

        # Определение стихии (0=физ, 2=огонь, 3=холод, 4=молния, 5=природа, 8=дух)
        element_type = 0 if type_category in (1, 3) else 8
        if any(
            w in full_lower for w in ("огон", "огнен", "плам", "метеор", "взрыв", "адск", "fire")
        ):
            element_type = 2
        elif any(
            w in full_lower for w in ("лёд", "лед", "мороз", "холод", "замороз", "cold", "frost")
        ):
            element_type = 3
        elif any(w in full_lower for w in ("молн", "гроз", "электр", "шок", "lightning")):
            element_type = 4
        elif any(w in full_lower for w in ("яд", "природ", "кислот", "nature", "poison")):
            element_type = 5

        # Определение типа активации (1=актив, 2=переключаемая, 3=пассивка)
        type_use = 1
        if any(w in full_lower for w in ("аура", "стойк", "режим", "переключаем", "modal")):
            type_use = 2
        elif any(w in full_lower for w in ("пассив", "постоян", "passive")):
            type_use = 3

        # Таргетинг (1=себя, 4=враг, 12=AoE)
        is_aoe = any(w in text for w in ("площад", "вокруг", "массов", "всех", "aoe", "област"))
        target_type = 12 if is_aoe else 4

        # float_3: Длительность ("на 5 секунд", "длительностью 5 сек")
        duration = 10.0 if type_use == 2 else 0.0
        dur_match = re.search(
            r"(?:на|длительность[ю]?|в течение)\s*(\d+(?:[.,]\d+)?)\s*сек\w*",
            text,
        )
        if dur_match:
            duration = float(dur_match.group(1).replace(",", "."))
            used_spans.append(dur_match.span())

        # float_4: Интервал ("каждые 2 сек", "раз в 1.5 сек")
        interval = 0.0
        int_match = re.search(
            r"(?:кажды[йех]|раз в|интервал\w*)\s*(\d+(?:[.,]\d+)?)\s*сек\w*",
            text,
        )
        if int_match and not _is_used(*int_match.span()):
            interval = float(int_match.group(1).replace(",", "."))
            used_spans.append(int_match.span())

        # Перезарядка ("откат 18 сек", "перезарядка 18", "18 сек отката")
        cooldown = 20.0 if type_use == 1 else (5.0 if type_use == 2 else 0.0)
        cd_match = re.search(
            r"(?:(?:откат|перезарядк[аиу]?|кулдаун|cd|cooldown)\s*[:=]?\s*(\d+(?:[.,]\d+)?)(?:\s*сек\w*)?|"
            r"(\d+(?:[.,]\d+)?)\s*сек\w*\s*(?:откат|перезаряд|кулдаун|cd))",
            text,
        )
        if cd_match and not _is_used(*cd_match.span()):
            raw_cd = cd_match.group(1) or cd_match.group(2)
            cooldown = float(raw_cd.replace(",", "."))
            used_spans.append(cd_match.span())

        # Стоимость ("35 маны", "35 выносливости", "cost 35")
        cost = 25.0 if type_use in (1, 2) else 0.0
        cost_match = re.search(
            r"(?:(\d+(?:[.,]\d+)?)\s*(?:ман[аыу]|выносливост[иь]|энерги[ия])|"
            r"(?:cost|стоимост[ьи])\s*[:=]?\s*(\d+(?:[.,]\d+)?))",
            text,
        )
        if cost_match and not _is_used(*cost_match.span()):
            raw_cost = cost_match.group(1) or cost_match.group(2)
            cost = float(raw_cost.replace(",", "."))
            used_spans.append(cost_match.span())

        # float_1: Множитель урона ("2.5x", "урон 2.5")
        damage_mult = 0.0
        dmg_match = re.search(
            r"(?:(\d+(?:[.,]\d+)?)\s*(?:x|х)(?![а-яa-z])|"
            r"(?:урон|множител[ья]?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)(?!\s*%))",
            text,
        )
        if dmg_match and not _is_used(*dmg_match.span()):
            raw_dmg = dmg_match.group(1) or dmg_match.group(2)
            damage_mult = float(raw_dmg.replace(",", "."))
            used_spans.append(dmg_match.span())

        # float_2: Сила / пробивание ("сила 1.5x", "силой 2.0")
        force_mult = 0.0
        force_match = re.search(
            r"(?:сил[аыойу]|мощ[ьи])\s*[:=]?\s*(\d+(?:[.,]\d+)?)(?:\s*(?:x|х))?(?!\s*%)",
            text,
        )
        if force_match and not _is_used(*force_match.span()):
            force_mult = float(force_match.group(1).replace(",", "."))
            used_spans.append(force_match.span())

        # float_5: Первый процентный модификатор ("25%" -> 0.25 в долях единицы!)
        modifier_pct = 0.0
        pct_match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", text)
        if pct_match and not _is_used(*pct_match.span()):
            modifier_pct = round(float(pct_match.group(1).replace(",", ".")) / 100.0, 4)
            used_spans.append(pct_match.span())

        # Свободные слоты float_6..float_12 и int_2..int_3 для всех остальных чисел
        free_floats: dict[str, Any] = {}
        free_ints: dict[str, int] = {}
        next_float_idx = 6
        next_int_idx = 2

        count_suffix_re = re.compile(
            r"^\s*(?:раз[а]?|срабатыван\w*|удар\w*|цел\w*|враг\w*|противник\w*|скачк\w*|заряд\w*|стрел\w*|волн\w*|копи[йя]|ти[кк]\w*)"
        )

        for num_match in re.finditer(r"(-?\d+(?:[.,]\d+)?)\s*(%?)", text):
            if _is_used(*num_match.span()):
                continue
            raw_num = num_match.group(1).replace(",", ".")
            is_pct = bool(num_match.group(2))
            val = float(raw_num)
            after_text = text[num_match.end() : num_match.end() + 24]

            if (
                "." not in raw_num
                and not is_pct
                and count_suffix_re.match(after_text)
                and next_int_idx <= 3
            ):
                free_ints[f"int_{next_int_idx}"] = int(val)
                next_int_idx += 1
            elif next_float_idx <= 12:
                free_floats[f"float_{next_float_idx}"] = round(val / 100.0, 4) if is_pct else val
                if is_pct:
                    free_floats[f"_float_{next_float_idx}_is_pct"] = True
                next_float_idx += 1

        label = _slugify_prompt(ability_name or raw_msg)

        result: dict[str, Any] = {
            "ability_name": ability_name,
            "label": label,
            "description": clean_description,
            "type_category": type_category,
            "type_use": type_use,
            "cost": cost,
            "cooldown": cooldown,
            "target_type": target_type,
            "target_range": 5 if type_category in (2, 3) else 1,
            "aoe_primary": 301030 if is_aoe else 0,
            "damage_mult": damage_mult,
            "hit_count": force_mult,
            "duration": duration,
            "float_4": interval,
            "modifier_pct": modifier_pct,
            "element_type": element_type,
            "active_effects": 1,
            "active_passives": 1 if type_use == 3 else 0,
        }
        result.update(free_floats)
        result.update(free_ints)
        result["tlk_template"] = self.build_tlk_template(clean_description, result)
        return result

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

    @staticmethod
    def format_chat_reply(
        mode: str,
        features: dict[str, Any],
        prediction: dict[str, Any],
        lang: str = "ru",
    ) -> str:
        """Формирует ответ Архивариуса Круга в зависимости от выбранного режима кодекса."""
        tr = get_translator(lang)
        if mode == "lore":
            return tr["chat_lore_offline_reply"]

        protos = prediction.get("prototypes") or []
        top_proto = protos[0] if isinstance(protos, list) and len(protos) > 0 else {}
        proto_title = (
            f"{top_proto['name']} ({top_proto['label']})"
            if top_proto.get("name")
            else str(top_proto.get("label", tr["chat_proto_none"]))
        )
        lore_pct = round(float(prediction.get("lore_score", 0.0)) * 100, 1)
        balance = str(prediction.get("balance_verdict", "balanced"))
        conf_pct = round(float(prediction.get("balance_confidence", 0.0)) * 100, 1)

        if mode == "balance":
            advice_key = (
                "chat_bal_advice_op"
                if balance == "overpowered"
                else ("chat_bal_advice_up" if balance == "underpowered" else "chat_bal_advice_ok")
            )
            return tr["chat_bal_reply_tpl"].format(
                verdict=balance.upper(),
                conf=conf_pct,
                cost=features.get("cost"),
                cd=features.get("cooldown"),
                dmg=features.get("damage_mult"),
                advice=tr[advice_key],
            )

        sec_unit = tr["chat_unit_sec"]
        extra_parts: list[str] = []
        if features.get("damage_mult"):
            extra_parts.append(f"float_1={features['damage_mult']}x")
        if features.get("hit_count"):
            extra_parts.append(f"float_2={features['hit_count']}x")
        if features.get("duration"):
            extra_parts.append(f"float_3={features['duration']}{sec_unit}")
        if features.get("float_4"):
            extra_parts.append(f"float_4={features['float_4']}{sec_unit}")
        if features.get("modifier_pct"):
            extra_parts.append(f"float_5={features['modifier_pct']}%")
        for fi in range(6, 13):
            if features.get(f"float_{fi}"):
                extra_parts.append(f"float_{fi}={features[f'float_{fi}']}")
        for ii in range(2, 4):
            if features.get(f"int_{ii}"):
                extra_parts.append(f"int_{ii}={features[f'int_{ii}']}")

        stats_line = ", ".join(extra_parts) if extra_parts else tr["chat_ref_base_params"]
        return tr["chat_ref_reply_tpl"].format(
            label=prediction.get("suggested_label"),
            cls=features.get("type_category"),
            use=features.get("type_use"),
            elem=features.get("element_type"),
            target=features.get("target_type"),
            cost=features.get("cost"),
            cd=features.get("cooldown"),
            stats=stats_line,
            proto=proto_title,
            lore=lore_pct,
            verdict=balance,
        )

    @staticmethod
    def build_tlk_template(clean_description: str, features: dict[str, Any]) -> str:
        """Формирует каноническое описание DA2:
        художественный текст от LLM (или fallback) + блок статов снизу."""
        custom_lore = str(features.get("tlk_lore_body") or "").strip()
        if custom_lore:
            lore_text = custom_lore if custom_lore[-1] in ".!?" else f"{custom_lore}."
        else:
            lore_text = clean_description.strip()
            replacements: list[tuple[str, str]] = [
                # Убираем технические приписки о стоимости и откате в конце/середине
                (
                    r"[,;.]?\s*(?:стоимост[ьи]|затрат[аы]?|расход)\s*[:=]?\s*\d+(?:[.,]\d+)?\s*(?:ман[аыу]|выносливост[иь]|энерги[ия])?",
                    "",
                ),
                (r"[,;.]?\s*\d+(?:[.,]\d+)?\s*(?:ман[аыу]|выносливост[иь]|энерги[ия])", ""),
                (
                    r"[,;.]?\s*(?:откат|перезарядк[аиу]?|кулдаун|cd|cooldown)\s*[:=]?\s*\d+(?:[.,]\d+)?\s*(?:сек\w*)?",
                    "",
                ),
                (r"[,;.]?\s*\d+(?:[.,]\d+)?\s*сек\w*\s*(?:откат\w*|перезаряд\w*|кулдаун\w*)", ""),
                # Заменяем числовые обороты на естественные словесные формулировки
                (r"\b(?:кажды[йех]|раз в|интервал\w*)\s+\d+(?:[.,]\d+)?\s*сек\w*", "периодически"),
                (
                    r"\b(?:на|в течение|длительность[ю]?)\s+\d+(?:[.,]\d+)?\s*сек\w*",
                    "на некоторое время",
                ),
                (
                    r"\b(?:множител[ья]?|урон)\s*[:=]?\s*\d+(?:[.,]\d+)?\s*(?:x|х)(?![а-яa-z])",
                    "значительный урон",
                ),
                (r"\b\d+(?:[.,]\d+)?\s*(?:x|х)\s*(?:урон\w*)?", "повышенный урон"),
                (r"\b(?:в размере|равн\w*)\s+\d+(?:[.,]\d+)?\s*%", "пропорционально"),
                (r"\b(?:не\s+более|до)\s+\d+(?:[.,]\d+)?\s*%", "не более определённой доли"),
                (r"-\d+(?:[.,]\d+)?\b", "штраф"),
                (r"\b\d+(?:[.,]\d+)?\s*%", "долю"),
                (
                    r"\b(?:не\s+более\s+чем\s+на|не\s+более|до)\s+\d+(?:[.,]\d+)?\s*(?:ед\.?|единиц\w*)",
                    "до установленного предела",
                ),
                (r"\b\d+\s+раз[а]?\s+за\s+бой\b", "ограниченное число раз за бой"),
            ]
            for pat, repl in replacements:
                lore_text = re.sub(pat, repl, lore_text, flags=re.IGNORECASE)

            lore_text = re.sub(r"\s{2,}", " ", lore_text)
            lore_text = re.sub(r"\s+([,.;!?])", r"\1", lore_text)
            lore_text = re.sub(r"[,;:]+\s*([.!?]|$)", r"\1", lore_text).strip(" ,;-")
            if lore_text:
                lore_text = lore_text[0].upper() + lore_text[1:]
                if lore_text[-1] not in ".!?":
                    lore_text += "."

        element_labels = {
            0: "Физический урон",
            2: "Урон от огня",
            3: "Урон от холода",
            4: "Урон от электричества",
            5: "Урон от сил природы",
            8: "Духовный урон",
        }
        elem_code = int(features.get("element_type", 0))
        dmg_title = element_labels.get(elem_code, "Урон")

        stat_lines: list[str] = []
        if features.get("damage_mult"):
            stat_lines.append(f"{dmg_title}: <damage/>")
        if features.get("hit_count"):
            stat_lines.append("Сила: <force/>x")
        if features.get("duration"):
            stat_lines.append("Длительность: <duration/> сек.")
        if features.get("float_4"):
            stat_lines.append("Интервал: <interval/> сек.")
        if features.get("modifier_pct"):
            stat_lines.append("Модификатор / шанс: <float5x100/>%")

        for fi in range(6, 13):
            fval = features.get(f"float_{fi}")
            if fval:
                if features.get(f"_float_{fi}_is_pct"):
                    stat_lines.append(f"Доп. эффект ({fi}): <float{fi}x100/>%")
                else:
                    stat_lines.append(f"Доп. параметр ({fi}): <float{fi}/>")

        for ii in range(2, 4):
            if features.get(f"int_{ii}"):
                stat_lines.append(f"Количество целей / зарядов ({ii}): <int{ii}/>")

        if not stat_lines:
            return lore_text or clean_description.strip()

        return f"{lore_text}\n\n" + "\n".join(stat_lines)
