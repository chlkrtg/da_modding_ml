"""Чтение .xml словарей локализации (<tlk>) и бинарная компиляция GFF V4.0 TLK V0.2 (.tlk)."""

from __future__ import annotations

import html
import pickle
import re
import struct
import xml.etree.ElementTree as ET
from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from typing import Any


def _build_v05_byte_lut(
    tree_nodes: tuple[int, ...], root_pair: int
) -> tuple[list[str], list[int], list[bool]]:
    """Строит байтовую таблицу переходов (256 вариантов байта для каждого узла дерева Хаффмана)."""
    num_pairs = len(tree_nodes) // 2
    tree_len = len(tree_nodes)
    lut_chars: list[str] = [""] * (num_pairs * 256)
    lut_next: list[int] = [-1] * (num_pairs * 256)
    lut_done: list[bool] = [False] * (num_pairs * 256)
    _chr = chr

    for state in range(num_pairs):
        base_idx = state * 256
        for byte_val in range(256):
            node = state
            emitted: list[str] = []
            done = False
            broken = False
            for bit_i in range(8):
                bit = (byte_val >> bit_i) & 1
                arr_pos = (node << 1) + bit
                if arr_pos >= tree_len:
                    broken = True
                    break
                node = tree_nodes[arr_pos]
                if node < 0:
                    code_unit = ~node
                    if code_unit == 0:
                        done = True
                        break
                    emitted.append(_chr(code_unit & 0xFFFF))
                    node = root_pair
            if broken:
                lut_next[base_idx + byte_val] = -1
            elif done:
                lut_chars[base_idx + byte_val] = "".join(emitted)
                lut_next[base_idx + byte_val] = -1
                lut_done[base_idx + byte_val] = True
            else:
                lut_chars[base_idx + byte_val] = "".join(emitted)
                lut_next[base_idx + byte_val] = node

    return lut_chars, lut_next, lut_done


def _read_tlk_v05_huffman(blob: bytes, endian: str, data_offset: int) -> dict[int, str]:
    """Быстро декодирует сжатый деревом Хаффмана словарь BioWare GFF V4.0 TLK V0.5 (HTLK/HSTR)."""
    if data_offset + 12 > len(blob):
        return {}
    entries_rel, tree_rel, bits_rel = struct.unpack_from(f"{endian}III", blob, data_offset)
    if (
        entries_rel == 0xFFFFFFFF
        or bits_rel == 0xFFFFFFFF
        or tree_rel == 0xFFFFFFFF
        or data_offset + entries_rel + 4 > len(blob)
        or data_offset + bits_rel + 4 > len(blob)
        or data_offset + tree_rel + 4 > len(blob)
    ):
        return {}

    (entry_count,) = struct.unpack_from(f"{endian}I", blob, data_offset + entries_rel)
    (tree_nodes_count,) = struct.unpack_from(f"{endian}I", blob, data_offset + tree_rel)
    (bit_words_count,) = struct.unpack_from(f"{endian}I", blob, data_offset + bits_rel)

    entries_start = data_offset + entries_rel + 4
    tree_start = data_offset + tree_rel + 4
    bits_start = data_offset + bits_rel + 4
    bits_byte_len = bit_words_count * 4

    if (
        bits_start + bits_byte_len > len(blob)
        or tree_start + tree_nodes_count * 4 > len(blob)
        or entries_start + entry_count * 8 > len(blob)
        or tree_nodes_count < 2
    ):
        return {}

    tree_nodes = struct.unpack_from(f"{endian}{tree_nodes_count}i", blob, tree_start)
    raw_pairs = struct.unpack_from(f"{endian}{entry_count * 2}I", blob, entries_start)
    raw_bit_bytes = blob[bits_start : bits_start + bits_byte_len]
    total_bits = bits_byte_len * 8
    root_pair = (tree_nodes_count // 2) - 1

    lut_chars, lut_next, lut_done = _build_v05_byte_lut(tree_nodes, root_pair)
    _chr = chr
    out: dict[int, str] = {}

    for i in range(0, len(raw_pairs), 2):
        str_id = int(raw_pairs[i])
        bit_pos = int(raw_pairs[i + 1])
        if bit_pos == 0xFFFFFFFF or bit_pos >= total_bits:
            continue

        chars: list[str] = []
        cur_bit = bit_pos
        node = root_pair
        valid_end = False

        # Дочитываем невыровненные начальные биты до границы байта
        rem = (8 - (cur_bit & 7)) & 7
        if rem:
            b0 = raw_bit_bytes[cur_bit >> 3]
            start_bit = cur_bit & 7
            for b_off in range(start_bit, 8):
                arr_pos = (node << 1) + ((b0 >> b_off) & 1)
                if arr_pos >= tree_nodes_count:
                    node = -1
                    break
                node = tree_nodes[arr_pos]
                if node < 0:
                    code_unit = ~node
                    if code_unit == 0:
                        valid_end = True
                        break
                    chars.append(_chr(code_unit & 0xFFFF))
                    node = root_pair
            cur_bit += rem

        # Основной цикл по целым байтам через таблицу переходов
        if not valid_end and node >= 0:
            byte_idx = cur_bit >> 3
            max_bytes = min(bits_byte_len, byte_idx + 2048)
            while byte_idx < max_bytes:
                idx = (node << 8) + raw_bit_bytes[byte_idx]
                byte_idx += 1
                chunk = lut_chars[idx]
                if chunk:
                    chars.append(chunk)
                if lut_done[idx]:
                    valid_end = True
                    break
                node = lut_next[idx]
                if node < 0:
                    break

        if valid_end and chars:
            text_val = "".join(chars).strip()
            if text_val:
                out[str_id] = text_val

    return out


def read_tlk_bytes(blob: bytes) -> dict[int, str]:
    """Читает бинарный словарь локализации BioWare GFF V4.0 TLK V0.2 и V0.5 (.tlk)."""
    if len(blob) < 28 or blob[:4] != b"GFF " or blob[12:16] != b"TLK ":
        return {}
    version = blob[4:8]
    tlk_ver = blob[16:20]
    endian = ">" if blob[8:12] == b"X360" else "<"
    if version >= b"V4.1":
        _struct_cnt, _str_cnt, _str_off, data_offset = struct.unpack_from(f"{endian}IIII", blob, 20)
    else:
        _struct_cnt, data_offset = struct.unpack_from(f"{endian}II", blob, 20)

    if tlk_ver == b"V0.5":
        return _read_tlk_v05_huffman(blob, endian, data_offset)

    if data_offset + 4 > len(blob):
        return {}
    (list_rel,) = struct.unpack_from(f"{endian}I", blob, data_offset)
    if list_rel == 0xFFFFFFFF or data_offset + list_rel + 4 > len(blob):
        return {}

    (entry_count,) = struct.unpack_from(f"{endian}I", blob, data_offset + list_rel)
    cursor = data_offset + list_rel + 4
    out: dict[int, str] = {}
    for _ in range(entry_count):
        if cursor + 8 > len(blob):
            break
        str_id, str_rel = struct.unpack_from(f"{endian}II", blob, cursor)
        cursor += 8
        if str_rel == 0xFFFFFFFF or data_offset + str_rel + 4 > len(blob):
            continue
        (char_len,) = struct.unpack_from(f"{endian}I", blob, data_offset + str_rel)
        if char_len <= 0 or data_offset + str_rel + 4 + char_len * 2 > len(blob):
            continue
        raw_text = blob[data_offset + str_rel + 4 : data_offset + str_rel + 4 + char_len * 2]
        text_val = raw_text.decode("utf-16-le", errors="replace").rstrip("\x00").strip()
        if text_val:
            out[int(str_id)] = text_val
    return out


@lru_cache(maxsize=2)
def load_tlk_strings(lang: str = "ru") -> dict[int, str]:
    """Читает словари локализации (.tlk и .xml) для выбранного языка ('ru' или 'en')."""
    norm_lang = "en" if str(lang).strip().lower() == "en" else "ru"
    base_dir = Path(__file__).resolve().parents[2]
    data_dir = base_dir / "data"
    if not data_dir.exists():
        return {}

    exclude_marker = "_ru-ru" if norm_lang == "en" else "_en-us"
    all_tlk = [p for p in sorted(data_dir.rglob("*.tlk")) if exclude_marker not in p.name.lower()]
    all_xml = [p for p in sorted(data_dir.rglob("*.xml")) if exclude_marker not in p.name.lower()]

    # Порядок загрузки: сначала основные словари, затем патчи (_p),
    # женские (_f) — в конце через setdefault
    def _tlk_sort_key(p: Path) -> tuple[int, str]:
        low = p.stem.lower()
        if low.endswith("_f"):
            return (2, str(p))
        if low.endswith("_p"):
            return (1, str(p))
        return (0, str(p))

    tlk_files = sorted(all_tlk, key=_tlk_sort_key)
    sig = tuple(
        (str(p.relative_to(data_dir)), p.stat().st_size, p.stat().st_mtime_ns)
        for p in (*tlk_files, *all_xml)
    )

    cache_path = data_dir / f".tlk_cache_{norm_lang}.pkl"
    if cache_path.exists():
        with suppress(Exception):
            cached = pickle.loads(cache_path.read_bytes())
            if isinstance(cached, dict) and cached.get("sig") == sig:
                cached_strings = cached.get("strings")
                if isinstance(cached_strings, dict):
                    return cached_strings

    strings: dict[int, str] = {}
    for tlk_path in tlk_files:
        try:
            parsed_map = read_tlk_bytes(tlk_path.read_bytes())
            if tlk_path.stem.lower().endswith("_f"):
                for k, v in parsed_map.items():
                    strings.setdefault(k, v)
            else:
                strings.update(parsed_map)
        except Exception:
            continue

    for xml_path in all_xml:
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

    with suppress(Exception):
        cache_path.write_bytes(
            pickle.dumps({"sig": sig, "strings": strings}, protocol=pickle.HIGHEST_PROTOCOL)
        )

    return strings


def format_da2_description(raw_text: str, stats: dict[str, Any], lang: str = "ru") -> str:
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
            zero_patterns.append(rf"<int{ii}(?:div1000)?\s*/?>")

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
        replacements[rf"<int{i}div1000\s*/?>"] = _fmt_num(float(val or 0) / 1000.0)
        replacements[rf"<int{i}\s*/?>"] = _fmt_num(val)

    passives_map = load_passive_abilities_map()
    props_map = load_properties_map()
    tlk_all = load_tlk_strings(lang)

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


def resolve_ability_passives(stats: dict[str, Any], lang: str = "ru") -> list[str]:
    """Динамически формирует строки пассивных бонусов ('Сила: +3', 'Скорость атаки: +10%')."""
    from infrastructure.bioware.gda import load_passive_abilities_map, load_properties_map

    tlk = load_tlk_strings(lang)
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
