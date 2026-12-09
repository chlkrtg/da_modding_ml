"""Словарь локализации интерфейса (RU / EN) для шаблонов Jinja и JS."""

from __future__ import annotations

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "site_title": "Dragon Age Modding ML Suite",
        "curtain_opening": "Открытие хроник...",
        "curtain_gear": "Оружейная Киркволла...",
        "curtain_profile": "Хроники героев...",
        "curtain_gear_s1": "Индексация каталога предметов .uti...",
        "curtain_gear_s2": "Загрузка формул скейлинга от уровня героя...",
        "curtain_gear_s3": "Расчёт пассивных бонусов и рун...",
        "curtain_prof_s1": "Чтение профилей героев и 59 характеристик...",
        "curtain_prof_s2": "Проверка изученных умений и снаряжения...",
        "curtain_prof_s3": "Сборка хроник Киркволла...",
        "menu_chat": "Чат с моделью",
        "menu_tree": "Дерево способностей",
        "menu_profile": "Профиль и Герои",
        "menu_gear": "Снаряжение и Калькулятор",
        "menu_history": "История создания",
        "menu_logout": "Выйти",
        "menu_login": "Войти в профиль",
        "menu_register": "Создать профиль",
        "footer_about": "О приложении",
        "footer_privacy": "Политика конфиденциальности и ПД",
        "splash_press_start": "Нажмите любую клавишу или кликните, чтобы продолжить",
    },
    "en": {
        "site_title": "Dragon Age Modding ML Suite",
        "curtain_opening": "Opening Chronicles...",
        "curtain_gear": "Kirkwall Armory...",
        "curtain_profile": "Hero Chronicles...",
        "curtain_gear_s1": "Indexing .uti item catalog...",
        "curtain_gear_s2": "Loading hero-level scaling formulas...",
        "curtain_gear_s3": "Calculating passive bonuses and runes...",
        "curtain_prof_s1": "Reading hero profiles and 59 attributes...",
        "curtain_prof_s2": "Checking learned abilities and equipment...",
        "curtain_prof_s3": "Assembling Kirkwall chronicles...",
        "menu_chat": "Model Chat",
        "menu_tree": "Ability Tree",
        "menu_profile": "Profile & Heroes",
        "menu_gear": "Equipment & Calculator",
        "menu_history": "Creation History",
        "menu_logout": "Log Out",
        "menu_login": "Sign In",
        "menu_register": "Create Profile",
        "footer_about": "About",
        "footer_privacy": "Privacy Policy & Data",
        "splash_press_start": "Press any key or click to continue",
    },
}


def get_translator(lang: str) -> dict[str, str]:
    """Возвращает словарь переводов для выбранного языка ('ru' или 'en')."""
    return TRANSLATIONS.get(lang, TRANSLATIONS["ru"])
