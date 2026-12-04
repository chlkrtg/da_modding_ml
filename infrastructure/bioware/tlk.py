"""Чтение .xml словарей локализации (<tlk>) и бинарная компиляция GFF V4.0 TLK V0.2 (.tlk)."""

from __future__ import annotations

import html
import re
import struct
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache(maxsize=1)
def load_tlk_strings() -> dict[int, str]:
    """Читает все .xml файлы формата <tlk> из папки data/ и кэширует словарь {id: text}."""
    base_dir = Path(__file__).resolve().parents[2]
    data_dir = base_dir / "data"
    strings: dict[int, str] = {}

    if not data_dir.exists():
        return strings

    for xml_path in sorted(data_dir.rglob("*.xml")):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            if root.tag.lower() != "tlk":
                continue
            for elem in root.findall(".//string"):
                raw_id = elem.attrib.get("id", "").strip()
                if raw_id.isdigit() and elem.text:
                    strings[int(raw_id)] = html.unescape(elem.text).strip()
        except Exception:
            continue

    return strings


def format_da2_description(raw_text: str, stats: dict[str, Any]) -> str:
    """Подставляет значения float_1..12, int_1..3 и скрывает блоки улучшений с нулевым float."""
    if not raw_text:
        return ""

    from infrastructure.bioware.gda import load_passive_abilities_map, load_properties_map

    text = re.sub(r"(?m)^\s*(?:10|13)\s*$", "", raw_text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    def _fmt_num(val: Any) -> str:
        try:
            f = float(val)
            return str(int(f)) if f.is_integer() else f"{f:.2f}".rstrip("0").rstrip(".")
        except (TypeError, ValueError):
            return "0"

    def _fmt_pct(val: Any) -> str:
        try:
            f = float(val) * 100.0
            return str(int(round(f))) if abs(f - round(f)) < 1e-4 else f"{f:.1f}"
        except (TypeError, ValueError):
            return "0"

    zero_patterns: list[str] = []
    alias_to_float = {
        1: r"<damage\s*/?>",
        2: r"<force\s*/?>",
        3: r"<duration\s*/?>",
        4: r"<interval\s*/?>",
    }

    zero_float_indices = {
        i for i in range(1, 13) if abs(float(stats.get(f"float_{i}", 0) or 0)) < 1e-9
    }
    for idx in zero_float_indices:
        zero_patterns.append(rf"<float{idx}(?:x100)?\s*/?>")
        if idx in alias_to_float:
            zero_patterns.append(alias_to_float[idx])

    for ii in range(1, 4):
        if int(stats.get(f"int_{ii}", 0) or 0) == 0:
            zero_patterns.append(rf"<int{ii}\s*/?>")

    if zero_patterns:
        if 5 in zero_float_indices and 6 in zero_float_indices:
            text = re.sub(r"<upgrade1>.*?</upgrade1>", "", text, flags=re.IGNORECASE | re.DOTALL)

        combined_zero_re = re.compile("|".join(zero_patterns), flags=re.IGNORECASE)
        filtered_lines = [line for line in text.splitlines() if not combined_zero_re.search(line)]
        text = "\n".join(filtered_lines)

    replacements: dict[str, str] = {
        r"<damage\s*/?>": f"{_fmt_num(stats.get('float_1', 0))}x",
        r"<force\s*/?>": _fmt_num(stats.get("float_2", 0)),
        r"<duration\s*/?>": _fmt_num(stats.get("float_3", 0)),
        r"<interval\s*/?>": _fmt_num(stats.get("float_4", 0)),
    }

    for i in range(1, 13):
        val = stats.get(f"float_{i}", 0)
        replacements[rf"<float{i}\s*/?>"] = _fmt_num(val)
        replacements[rf"<float{i}x100\s*/?>"] = _fmt_pct(val)

    for i in range(1, 4):
        val = stats.get(f"int_{i}", 0)
        replacements[rf"<int{i}\s*/?>"] = _fmt_num(val)

    passives_map = load_passive_abilities_map()
    props_map = load_properties_map()
    tlk_all = load_tlk_strings()

    for i in range(1, 11):
        passive_id = int(stats.get(f"passive_{i}", 0) or 0)
        p_info = passives_map.get(passive_id)
        mod_val = float(p_info["modifier"]) if p_info else 0.0
        prop_id = int(p_info["property"]) if p_info else 0

        prop_info = props_map.get(prop_id, {})
        prop_name = tlk_all.get(int(prop_info.get("name_strref", 0)), "").strip() or str(
            prop_info.get("stat", "")
        )

        if prop_name:
            sign = "+" if mod_val > 0 else ""
            display_num = _fmt_pct(mod_val) if 0 < abs(mod_val) < 1.0 else _fmt_num(mod_val)
            full_passive = f"{prop_name}: {sign}{display_num}"
            text = re.sub(
                rf"(?m)^(?:<[^>]+>|\s)*<passive{i}\s*/?>\s*$",
                full_passive,
                text,
                flags=re.IGNORECASE,
            )
            replacements[rf"<passive{i}\s*/?>"] = full_passive
        else:
            text = re.sub(
                rf"(?m)^(?:<[^>]+>|\s)*<passive{i}\s*/?>\s*$\n?",
                "",
                text,
                flags=re.IGNORECASE,
            )
            replacements[rf"<passive{i}\s*/?>"] = ""

        replacements[rf"<passive{i}x100\s*/?>"] = _fmt_pct(mod_val)

    for pattern, repl in replacements.items():
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)

    status_icons = {
        r"<staggericon\s*/?>": "[[ICON:ico_stagger]]",
        r"<brittleicon\s*/?>": "[[ICON:ico_brittle]]",
        r"<disorienticon\s*/?>": "[[ICON:ico_disorient]]",
        r"<nocopy\s*/?>": "",
        r"<upgrade1\s*/?>": "",
    }

    for pattern, repl in status_icons.items():
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)

    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"(?m)^\s*(?:10|13)\s*$\n?", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def resolve_ability_passives(stats: dict[str, Any]) -> list[str]:
    """Динамически формирует строки пассивных бонусов ('Сила: +3', 'Скорость атаки: +10%')."""
    from infrastructure.bioware.gda import load_passive_abilities_map, load_properties_map

    tlk = load_tlk_strings()
    passives_map = load_passive_abilities_map()
    props_map = load_properties_map()
    resolved: list[str] = []

    for i in range(1, 11):
        pid = int(stats.get(f"passive_{i}", 0) or 0)
        p_info = passives_map.get(pid)
        if not p_info:
            continue

        prop_id = int(p_info["property"])
        mod_val = float(p_info["modifier"])
        if mod_val == 0:
            continue

        prop_info = props_map.get(prop_id, {})
        name_strref = int(prop_info.get("name_strref", 0))
        prop_name = tlk.get(name_strref, "").strip() or str(
            prop_info.get("stat", f"Stat #{prop_id}")
        )

        if not prop_name:
            continue

        sign = "+" if mod_val > 0 else ""
        if 0 < abs(mod_val) < 1.0:
            pct = mod_val * 100.0
            num_str = f"{int(round(pct))}%" if abs(pct - round(pct)) < 1e-4 else f"{pct:.1f}%"
        else:
            num_str = (
                str(int(mod_val))
                if mod_val.is_integer()
                else f"{mod_val:.2f}".rstrip("0").rstrip(".")
            )

        resolved.append(f"{prop_name}: {sign}{num_str}")

    return resolved


def build_tlk_bytes(entries: list[tuple[int, str]]) -> bytes:
    """Компилирует список (strref_id, text) в бинарный формат BioWare GFF V4.0 TLK V0.2 PC."""
    sorted_entries = sorted(entries, key=lambda x: int(x[0]))
    data_section = bytearray()

    def _align_end(align: int = 4) -> int:
        offset = len(data_section)
        rem = offset % align
        if rem:
            pad = align - rem
            data_section.extend(b"\xff" * pad)
            offset += pad
        return offset

    def _allocate(size: int, align: int = 4) -> int:
        offset = _align_end(align)
        data_section.extend(b"\xff" * size)
        return offset

    def _write_ecstring(text: str) -> int:
        if not text:
            return 0xFFFFFFFF
        offset = _align_end(4)
        text_z = text if text.endswith("\x00") else (text + "\x00")
        encoded = text_z.encode("utf-16-le")
        data_section.extend(struct.pack("<I", len(text_z)))
        data_section.extend(encoded)
        return offset

    _allocate(4, 4)

    count = len(sorted_entries)
    if count == 0:
        struct.pack_into("<I", data_section, 0, 0xFFFFFFFF)
    else:
        list_addr = _align_end(4)
        struct.pack_into("<I", data_section, 0, list_addr)
        data_section.extend(struct.pack("<I", count))
        elem_offset = _allocate(count * 8, 1)

        for str_id, text in sorted_entries:
            str_addr = _write_ecstring(text)
            struct.pack_into("<II", data_section, elem_offset, int(str_id) & 0xFFFFFFFF, str_addr)
            elem_offset += 8

    fields_bytes = (
        struct.pack("<III", 19001, (0xC000 << 16) | 1, 0)
        + struct.pack("<III", 19002, 4, 0)
        + struct.pack("<III", 19003, 14, 4)
    )

    struct_offset = 28
    field_offset = struct_offset + 2 * 16
    data_offset = field_offset + len(fields_bytes)

    structs_bytes = struct.pack("<4sIII", b"TLK ", 1, field_offset, 4) + struct.pack(
        "<4sIII", b"STRN", 2, field_offset + 12, 8
    )

    header_bytes = struct.pack(
        "<4s4s4s4s4sII",
        b"GFF ",
        b"V4.0",
        b"PC  ",
        b"TLK ",
        b"V0.2",
        2,
        data_offset,
    )

    return header_bytes + structs_bytes + fields_bytes + bytes(data_section)
