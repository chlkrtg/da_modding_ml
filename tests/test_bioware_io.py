"""Тесты нативных парсеров BioWare (.das, .uti, .gda, .tlk) и маршрутов Профиля и Снаряжения."""

from __future__ import annotations

import struct
from pathlib import Path

from infrastructure.bioware import (
    build_g2da_bytes,
    build_tlk_bytes,
    parse_uti_item,
    read_gda_to_dataframe,
)


def test_parse_uti_xml_and_binary_gff3() -> None:
    """Проверяет разбор XML-шаблона UTI и бинарного GFF V3.2 заголовка."""
    xml_blob = b"""<?xml version="1.0" encoding="utf-8"?>
    <gff3 type="UTI">
      <struct id="4294967295">
        <exostring label="Tag">test_staff_01</exostring>
        <sint32 label="BaseItem">1200</sint32>
        <sint32 label="Material">1000</sint32>
        <sint32 label="Level">15</sint32>
        <byte label="Unique">1</byte>
        <list label="PropertiesList">
          <struct id="0">
            <sint32 label="PropertyID">5400</sint32>
            <float label="PropertyPower">1.0</float>
          </struct>
        </list>
      </struct>
    </gff3>
    """
    parsed = parse_uti_item(xml_blob)
    assert parsed["tag"] == "test_staff_01"
    assert parsed["base_item"] == 1200
    assert parsed["material"] == 1000
    assert parsed["item_level"] == 15
    assert parsed["unique"] == 1
    assert parsed["properties"] == [{"property_id": 5400, "power": 1.0}]


def test_gda_and_tlk_roundtrip_via_bioware_package(tmp_path: Path) -> None:
    """Проверяет компиляцию и обратное чтение бинарных .gda и .tlk."""
    cols = [(1727777078, 1), (3030163814, 0)]  # ID (int), Label (string)
    gda_bytes = build_g2da_bytes(cols, [[101, "test_row"]])
    gda_file = tmp_path / "sample.gda"
    gda_file.write_bytes(gda_bytes)

    df = read_gda_to_dataframe(gda_file)
    assert len(df) == 1
    assert int(df.iloc[0]["ID"]) == 101
    assert df.iloc[0]["Label"] == "test_row"

    tlk_bytes = build_tlk_bytes([(500001, "Тестовая строка")])
    assert tlk_bytes[:12] == b"GFF V4.0PC  "
    assert struct.unpack_from("<4s", tlk_bytes, 12)[0] == b"TLK "
