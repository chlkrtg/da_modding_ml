"""Тесты генератора XLS."""

import tempfile
from pathlib import Path

from domain.ability import Ability
from infrastructure.gda_parser import parse_xls
from infrastructure.xls_generator import generate_xlsx


def _make_test_ability() -> Ability:
    """Создаёт тестовую способность."""
    return Ability(
        id=99999,
        label="TEST_FIREBALL",
        name_strref=100000,
        desc_strref=100001,
        icon="ico_fireball",
        type_category=2,
        type_cost=1,
        type_use=1,
        cost=25.0,
        cooldown=15.0,
        tree_x=200,
        tree_y=200,
        damage_mult=2.5,
        hit_count=1.0,
        element_type=2,  # огонь
        effect_1=300300,
        effect_2=300301,
        script="dae_mage_aoe_instant.ncs",
        sound_bank="abi_m_fireball.bnk",
        sound_event="Play_m_cus_fireball_cast",
    )


def test_roundtrip() -> None:
    """Генерация → парсинг: данные не теряются."""
    original = _make_test_ability()

    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        tmp = Path(f.name)

    try:
        generate_xlsx([original], tmp)
        roundtripped = parse_xls(tmp)

        assert len(roundtripped) == 1
        r = roundtripped[0]

        assert r.id == original.id
        assert r.label == original.label
        assert r.cost == original.cost
        assert r.cooldown == original.cooldown
        assert r.damage_mult == original.damage_mult
        assert r.element_type == original.element_type
        assert r.tree_x == original.tree_x
        assert r.tree_y == original.tree_y
        assert r.script == original.script
        assert r.sound_bank == original.sound_bank
        assert r.effect_1 == original.effect_1
        assert r.effect_2 == original.effect_2
    finally:
        tmp.unlink(missing_ok=True)


def test_multiple_abilities() -> None:
    """Несколько способностей в одном файле."""
    a1 = _make_test_ability()
    a2 = _make_test_ability()
    a2.id = 99998
    a2.label = "TEST_FROST"

    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        tmp = Path(f.name)

    try:
        generate_xlsx([a1, a2], tmp)
        result = parse_xls(tmp)
        assert len(result) == 2
        assert {r.id for r in result} == {99998, 99999}
    finally:
        tmp.unlink(missing_ok=True)
