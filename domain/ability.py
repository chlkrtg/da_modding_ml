"""Доменная модель способности Dragon Age на основе abi_base.gda v4.0."""

from dataclasses import dataclass


@dataclass
class Ability:
    """Полная запись способности из abi_base.gda (115 столбцов)."""

    # ── Идентификация (столбцы 1-10) ──
    id: int
    label: str
    name_strref: int
    desc_strref: int
    icon: str

    # ── Дерево способностей (столбцы 11-28) ──
    parent_1: int = 0
    parent_2: int = 0
    parent_3: int = 0
    branch_prereq: int = 0
    prereq_investment: int = 0
    prereq_level: int = 0
    tree_x: int = 0
    tree_y: int = 0
    upgrade_1: int = 0
    upgrade_2: int = 0
    upgrade_3: int = 0
    upgrade_4: int = 0

    # ── Тип и стоимость (столбцы 29-36) ──
    flags: int = 0
    type_category: int = 0
    type_cost: int = 0
    type_use: int = 0
    cost: float = 0.0
    cooldown: float = 0.0
    cooldown_group: int = 0

    # ── Таргетинг (столбцы 37-47) ──
    target_type: int = 1
    target_auto: bool = False
    target_range: int = 0
    projectile: int = 0
    projectile_secondary: int = 0
    aoe_primary: int = 0
    aoe_secondary: int = 0

    # ── Анимация (столбцы 48-59) ──
    animation: int = 0
    animation_base: str = ""
    animation_override: str = ""
    draw_weapon: int = 0
    weapon_trail: int = 0
    ai_threat: float = 0.0

    # ── Скрипт (столбцы 60-63) ──
    script: str = ""
    script_flag_1: bool = False
    script_flag_2: bool = False

    # ── Эффекты (столбцы 76-85) ──
    effect_1: int = 0
    effect_2: int = 0
    effect_3: int = 0
    effect_4: int = 0
    effect_5: int = 0
    effect_6: int = 0
    effect_7: int = 0
    effect_8: int = 0
    effect_9: int = 0
    effect_10: int = 0

    # ── Пассивки (столбцы 86-95) ──
    passive_1: int = 0
    passive_2: int = 0
    passive_3: int = 0
    passive_4: int = 0
    passive_5: int = 0
    passive_6: int = 0
    passive_7: int = 0
    passive_8: int = 0
    passive_9: int = 0
    passive_10: int = 0

    # ── Боевые параметры (столбцы 96-107) ──
    damage_mult: float = 0.0
    hit_count: float = 0.0
    duration: float = 0.0
    float_4: float = 0.0
    modifier_pct: float = 0.0
    float_6: float = 0.0
    float_7: float = 0.0
    float_8: float = 0.0
    float_9: float = 0.0
    float_10: float = 0.0
    float_11: float = 0.0
    float_12: float = 0.0

    # ── Целочисленные параметры (столбцы 108-110) ──
    element_type: int = 0
    combo_strike: int = 0
    max_targets: int = 0

    # ── Звук (столбцы 111-115) ──
    sound_bank: str = ""
    sound_event: str = ""

    # ── Расширенные поля приложения ──
    game: str = "DA2"
    class_id: int = 0
    is_upgrade: bool = False
    parent_id: int = 0
    lore_score: float = 0.0
    balance_verdict: str = "unknown"

    # ── Методы ──

    def get_upgrade_ids(self) -> list[int]:
        ids = (self.upgrade_1, self.upgrade_2, self.upgrade_3, self.upgrade_4)
        return [u for u in ids if u != 0]

    def get_effects(self) -> list[int]:
        return [
            self.effect_1,
            self.effect_2,
            self.effect_3,
            self.effect_4,
            self.effect_5,
            self.effect_6,
            self.effect_7,
            self.effect_8,
            self.effect_9,
            self.effect_10,
        ]

    def get_passives(self) -> list[int]:
        return [
            self.passive_1,
            self.passive_2,
            self.passive_3,
            self.passive_4,
            self.passive_5,
            self.passive_6,
            self.passive_7,
            self.passive_8,
            self.passive_9,
            self.passive_10,
        ]

    def get_floats(self) -> list[float]:
        return [
            self.damage_mult,
            self.hit_count,
            self.duration,
            self.float_4,
            self.modifier_pct,
            self.float_6,
            self.float_7,
            self.float_8,
            self.float_9,
            self.float_10,
            self.float_11,
            self.float_12,
        ]

    def get_ints(self) -> list[int]:
        return [self.element_type, self.combo_strike, self.max_targets]

    def is_passive(self) -> bool:
        return self.type_use in (0, 3)

    def is_sustained(self) -> bool:
        return self.type_use == 2

    def is_active(self) -> bool:
        return self.type_use == 1
