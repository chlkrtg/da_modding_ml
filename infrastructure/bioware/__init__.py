"""Пакет нативной работы с форматами BioWare Dragon Age II (.gda, .tlk, .gff, .das, .uti)."""

from __future__ import annotations

from infrastructure.bioware.das import (
    DA2_SAVE_STAT_INDEX_MAP,
    DA2_STAT_NAMES,
    parse_das_save,
)
from infrastructure.bioware.gda import (
    ABI_BASE_GDA_COLUMNS,
    GUITYPES_GDA_COLUMNS,
    PASSIVE_ABILITIES_GDA_COLUMNS,
    PERSISTENT_GDA_COLUMNS,
    build_g2da_bytes,
    find_abi_table,
    load_abi_base_df,
    load_effects_map,
    load_guitypes_list,
    load_passive_abilities_map,
    load_persistent_map,
    load_properties_map,
    parse_xls,
    read_gda_to_dataframe,
)
from infrastructure.bioware.gff import Gff4Document, read_gff3_bytes, read_gff4_bytes
from infrastructure.bioware.tlk import (
    build_tlk_bytes,
    format_da2_description,
    load_tlk_strings,
    read_tlk_bytes,
    resolve_ability_passives,
)
from infrastructure.bioware.uti import parse_uti_item

from .erf import ErfArchive, ErfEntry, build_erf, build_erf_v2, build_erf_v3

__all__ = [
    "ABI_BASE_GDA_COLUMNS",
    "DA2_SAVE_STAT_INDEX_MAP",
    "DA2_STAT_NAMES",
    "GUITYPES_GDA_COLUMNS",
    "Gff4Document",
    "PASSIVE_ABILITIES_GDA_COLUMNS",
    "PERSISTENT_GDA_COLUMNS",
    "build_g2da_bytes",
    "build_tlk_bytes",
    "find_abi_table",
    "format_da2_description",
    "load_abi_base_df",
    "load_effects_map",
    "load_guitypes_list",
    "load_passive_abilities_map",
    "load_persistent_map",
    "load_properties_map",
    "load_tlk_strings",
    "parse_das_save",
    "parse_uti_item",
    "parse_xls",
    "read_gda_to_dataframe",
    "read_gff3_bytes",
    "read_gff4_bytes",
    "resolve_ability_passives",
    "read_tlk_bytes",
    "ErfArchive",
    "ErfEntry",
    "build_erf",
    "build_erf_v2",
    "build_erf_v3",
]
