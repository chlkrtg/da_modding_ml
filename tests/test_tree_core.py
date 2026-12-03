"""Автотесты ядра конструктора способностей и бинарного экспорта DA2 (.gda / .tlk)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from flask.testing import FlaskClient

from infrastructure.gda_reader import read_gda_to_dataframe
from infrastructure.gda_writer import ABI_BASE_GDA_COLUMNS, build_g2da_bytes
from infrastructure.tlk_writer import build_tlk_bytes


def _create_module_and_school(
    client: FlaskClient, uid: str = "test_mod"
) -> tuple[str, dict[str, Any]]:
    """Создаёт тестовый модуль и ветку специализации, возвращает (school_prefix, root_node)."""
    resp_mod = client.post(
        "/api/modules",
        json={"mode": "create", "uid": uid, "title": "Тестовый аддон", "version": "1.0"},
    )
    assert resp_mod.status_code == 200

    resp_school = client.post(
        "/api/tree/school",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "title": "Магия крови теста",
            "code": "BLOOD_TEST",
            "icon": "mage_bloodmagic",
        },
    )
    assert resp_school.status_code == 200
    root_node: dict[str, Any] = resp_school.get_json()["node"]
    assert root_node["shape"] == "root"
    assert root_node["raw_fields"]["type_category"] == 3
    return str(root_node["school_prefix"]), root_node


def test_ability_defaults_and_shape_guards(auth_client: FlaskClient) -> None:
    """Проверяет $C04C7DA3/type_category и запрет некорректной смены формы узлов."""
    uid = "guard_mod"
    school_prefix, root_node = _create_module_and_school(auth_client, uid=uid)

    # 1. Корень ветки нельзя переделать в ромб или пассивку
    bad_root = auth_client.put(
        f"/api/tree/ability/{root_node['id']}",
        json={"module_uid": uid, "shape": "active", "type_use": 1},
    )
    assert bad_root.status_code == 400

    # 2. Создаём активную способность -> $C04C7DA3 = 1, type_category = 2
    r_act = auth_client.post(
        "/api/tree/ability",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "school_prefix": school_prefix,
            "name": "Огненный импульс",
            "shape": "active",
            "icon": "mage_fireball",
            "cost": 25,
            "cooldown": 12,
        },
    )
    assert r_act.status_code == 200
    act_node = r_act.get_json()["node"]
    assert act_node["raw_fields"]["$C04C7DA3"] == 1
    assert act_node["raw_fields"]["type_category"] == 2

    # 3. Обычную способность нельзя превратить в улучшение или корень школы
    assert (
        auth_client.put(
            f"/api/tree/ability/{act_node['id']}",
            json={"module_uid": uid, "shape": "upgrade", "type_use": 4},
        ).status_code
        == 400
    )
    assert (
        auth_client.put(
            f"/api/tree/ability/{act_node['id']}",
            json={"module_uid": uid, "shape": "root", "type_use": 3},
        ).status_code
        == 400
    )

    # 4. Создаём улучшение -> $C04C7DA3 = 0, type_category = 5, ID = parent_id + 1
    r_up = auth_client.post(
        "/api/tree/ability",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "school_prefix": school_prefix,
            "name": "Огненный импульс II",
            "shape": "upgrade",
            "type_use": 4,
            "req_1": act_node["id"],
        },
    )
    assert r_up.status_code == 200
    up_node = r_up.get_json()["node"]
    assert up_node["id"] == act_node["id"] + 1
    assert up_node["raw_fields"]["$C04C7DA3"] == 0
    assert up_node["raw_fields"]["type_category"] == 5

    # 5. Существующее улучшение нельзя переделать в активную/пассивную
    assert (
        auth_client.put(
            f"/api/tree/ability/{up_node['id']}",
            json={"module_uid": uid, "shape": "active", "type_use": 1},
        ).status_code
        == 400
    )

    # 6. Привязываем улучшение в upgrade_1 родителя -> перевод родителя в пассивку запрещён
    r_link = auth_client.put(
        f"/api/tree/ability/{act_node['id']}",
        json={"module_uid": uid, "raw_fields": {"upgrade_1": up_node["id"]}},
    )
    assert r_link.status_code == 200

    r_to_passive = auth_client.put(
        f"/api/tree/ability/{act_node['id']}",
        json={"module_uid": uid, "shape": "passive", "type_use": 3},
    )
    assert r_to_passive.status_code == 400


def test_delete_upgrade_clears_parent_slot(auth_client: FlaskClient) -> None:
    """Удаление улучшения автоматически обнуляет ссылку upgrade_1 у родителя."""
    uid = "cleanup_mod"
    school_prefix, _ = _create_module_and_school(auth_client, uid=uid)

    act_id = auth_client.post(
        "/api/tree/ability",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "school_prefix": school_prefix,
            "name": "Ледяной шип",
            "shape": "active",
        },
    ).get_json()["node"]["id"]

    up_id = auth_client.post(
        "/api/tree/ability",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "school_prefix": school_prefix,
            "name": "Ледяной шип II",
            "shape": "upgrade",
            "req_1": act_id,
        },
    ).get_json()["node"]["id"]

    auth_client.put(
        f"/api/tree/ability/{act_id}",
        json={"module_uid": uid, "raw_fields": {"upgrade_1": up_id}},
    )

    # Удаляем улучшение и проверяем, что теперь родитель свободно переводится в пассивку
    del_resp = auth_client.delete(f"/api/tree/ability/{up_id}?module={uid}")
    assert del_resp.status_code == 200

    ok_passive = auth_client.put(
        f"/api/tree/ability/{act_id}",
        json={"module_uid": uid, "shape": "passive", "type_use": 3},
    )
    assert ok_passive.status_code == 200
    assert ok_passive.get_json()["node"]["raw_fields"]["upgrade_1"] == 0


def test_gda_and_tlk_binary_roundtrip(auth_client: FlaskClient, tmp_path: Path) -> None:
    """Проверяет бинарную запись .gda (без мусорных символов в строках) и экспорт ZIP."""
    # 1. Прямая проверка G2DA writer -> reader
    row: list[Any] = [0] * len(ABI_BASE_GDA_COLUMNS)
    row[0] = 900100
    row[1] = "MAGE_CUSTOM_SPELL"
    row[5] = "mage_DispelMagic"
    gda_bytes = build_g2da_bytes(ABI_BASE_GDA_COLUMNS, [row])
    gda_file = tmp_path / "abi_test.gda"
    gda_file.write_bytes(gda_bytes)

    df = read_gda_to_dataframe(gda_file)
    assert len(df) == 1
    assert df.iloc[0]["Label"] == "MAGE_CUSTOM_SPELL"
    assert df.iloc[0]["icon"] == "mage_DispelMagic"
    assert "\x00" not in df.iloc[0]["icon"]

    # 2. Проверка TLK writer
    tlk_bytes = build_tlk_bytes([(9500001, "Тестовое умение")])
    assert tlk_bytes[:16] == b"GFF V4.0PC  TLK "

    # 3. Проверка полного экспорта модуля через API
    uid = "export_mod"
    school_prefix, _ = _create_module_and_school(auth_client, uid=uid)
    ab_id = auth_client.post(
        "/api/tree/ability",
        json={
            "module_uid": uid,
            "class_key": "mage",
            "school_prefix": school_prefix,
            "name": "Экспортный луч",
            "shape": "active",
            "icon": "mage_fireball",
        },
    ).get_json()["node"]["id"]

    auth_client.put(
        f"/api/tree/ability/{ab_id}",
        json={
            "module_uid": uid,
            "name": "Экспортный луч",
            "description": "Описание экспортного луча",
        },
    )

    exp_resp = auth_client.post(
        f"/api/modules/{uid}/export",
        json={
            "parts": ["manifest", "abi", "guitypes", "tlk"],
            "strref_mode": "replace",
            "tlk_locales": ["ru-ru", "en-us"],
        },
    )
    assert exp_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exp_resp.data), "r") as zf:
        names = zf.namelist()
        assert any(n.endswith("manifest.xml") for n in names)
        assert any(n.endswith(f"abi_{uid}.gda") for n in names)
        assert any(n.endswith(f"guitypes_{uid}.gda") for n in names)
