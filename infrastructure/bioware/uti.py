"""Парсер шаблонов предметов снаряжения Dragon Age II (.uti V3.2, GFF V4.0 и <gff3 type='UTI'>)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from infrastructure.bioware.gff import (
    GFF_ITEM_BASEID,
    GFF_ITEM_COST,
    GFF_ITEM_DESCRIPTION,
    GFF_ITEM_MATERIAL,
    GFF_ITEM_MODELVARIATION,
    GFF_ITEM_PROP_PROPERTYNAME,
    GFF_ITEM_PROPERTY_EFFECTID,
    GFF_ITEM_PROPERTY_POWERS,
    GFF_ITEM_PROPERTYLIST,
    GFF_NAME,
    GFF_SCRIPTVARTABLE,
    GFF_SCRIPTVARTABLE_NAME,
    GFF_SCRIPTVARTABLE_VALUE,
    GFF_TAG,
    GFF_TEMPLATERESREF,
    read_gff3_bytes,
    read_gff4_bytes,
)


def _parse_uti_xml(blob: bytes) -> dict[str, Any]:
    xml_root = ET.fromstring(blob.decode("utf-8", errors="replace"))
    top_struct = xml_root.find("./struct")
    fields_by_label: dict[str, Any] = {}
    props_xml: list[dict[str, Any]] = []
    vars_xml: dict[str, Any] = {}
    name_strref = 0
    desc_strref = 0

    if top_struct is not None:
        for elem in top_struct:
            lbl = elem.attrib.get("label", "")
            if elem.tag == "locstring":
                sref = int(elem.attrib.get("strref") or 0)
                if lbl == "LocalizedName":
                    name_strref = sref
                elif lbl == "Description":
                    desc_strref = sref
                fields_by_label[lbl] = (elem.text or "").strip()
            elif elem.tag == "list" and lbl == "PropertiesList":
                for st in elem.findall("./struct"):
                    p_entry: dict[str, Any] = {}
                    for pe in st:
                        plbl = pe.attrib.get("label", "")
                        if plbl == "PropertyID":
                            p_entry["property_id"] = int(pe.text or 0)
                        elif plbl == "PropertyPower":
                            p_entry["power"] = float(pe.text or 1.0)
                    if p_entry:
                        props_xml.append(p_entry)
            elif elem.tag == "list" and lbl == "VarTable":
                for st in elem.findall("./struct"):
                    vname = ""
                    vval: Any = None
                    for ve in st:
                        vlbl = ve.attrib.get("label", "")
                        if vlbl == "Name":
                            vname = (ve.text or "").strip()
                        elif vlbl == "Value":
                            vval = (ve.text or "").strip()
                    if vname:
                        vars_xml[vname] = vval
            else:
                fields_by_label[lbl] = (elem.text or "").strip()

    return {
        "tag": str(fields_by_label.get("Tag") or ""),
        "resref": str(fields_by_label.get("TemplateResRef") or ""),
        "name": str(fields_by_label.get("LocalizedName") or ""),
        "name_strref": name_strref,
        "description": str(fields_by_label.get("Description") or ""),
        "desc_strref": desc_strref,
        "base_item": int(fields_by_label.get("BaseItem") or 0),
        "material": int(fields_by_label.get("Material") or 0),
        "item_level": int(fields_by_label.get("Level") or 0),
        "level_req": int(fields_by_label.get("MinLevel") or fields_by_label.get("LevelRestriction") or 1),
        "cost": int(fields_by_label.get("CostModifier") or 0),
        "model_variation": int(fields_by_label.get("ModelVariation") or 0),
        "unique": int(fields_by_label.get("Unique") or 0),
        "icon": str(fields_by_label.get("Icon") or ""),
        "properties": props_xml,
        "var_table": vars_xml,
    }


def _parse_uti_gff3(blob: bytes) -> dict[str, Any]:
    top = read_gff3_bytes(blob)
    loc_name = top.get("LocalizedName")
    name_strref, name_text = loc_name if isinstance(loc_name, tuple) else (0, str(loc_name or ""))
    loc_desc = top.get("Description")
    desc_strref, desc_text = loc_desc if isinstance(loc_desc, tuple) else (0, str(loc_desc or ""))

    props: list[dict[str, Any]] = []
    for p in top.get("PropertiesList") or []:
        if isinstance(p, dict):
            props.append(
                {
                    "property_id": int(p.get("PropertyID") or 0),
                    "power": float(p.get("PropertyPower") or 1.0),
                }
            )

    var_table: dict[str, Any] = {}
    for v in top.get("VarTable") or []:
        if isinstance(v, dict) and v.get("Name"):
            var_table[str(v["Name"])] = v.get("Value")

    return {
        "tag": str(top.get("Tag") or ""),
        "resref": str(top.get("TemplateResRef") or ""),
        "name": name_text,
        "name_strref": name_strref,
        "description": desc_text,
        "desc_strref": desc_strref,
        "base_item": int(top.get("BaseItem") or 0),
        "material": int(top.get("Material") or 0),
        "item_level": int(top.get("Level") or 0),
        "level_req": int(top.get("MinLevel") or top.get("LevelRestriction") or 1),
        "cost": int(top.get("CostModifier") or 0),
        "model_variation": int(top.get("ModelVariation") or 0),
        "unique": int(top.get("Unique") or 0),
        "icon": str(top.get("Icon") or ""),
        "properties": props,
        "var_table": var_table,
    }


def parse_uti_item(blob: bytes) -> dict[str, Any]:
    """Разбирает бинарный (.uti) или XML (<gff3 type='UTI'>) предмет снаряжения DA2."""
    stripped = blob.lstrip()
    if stripped.startswith(b"<"):
        return _parse_uti_xml(stripped)

    if blob[:4] == b"UTI " and blob[4:8] == b"V3.2":
        return _parse_uti_gff3(blob)

    doc = read_gff4_bytes(blob)
    root = doc.root

    loc_name = root.get(GFF_NAME)
    name_strref, name_text = loc_name if isinstance(loc_name, tuple) else (0, str(loc_name or ""))
    loc_desc = root.get(GFF_ITEM_DESCRIPTION)
    desc_strref, desc_text = loc_desc if isinstance(loc_desc, tuple) else (0, str(loc_desc or ""))

    props: list[dict[str, Any]] = []
    for p in root.get(GFF_ITEM_PROPERTYLIST) or []:
        if isinstance(p, dict):
            pid = int(p.get(GFF_ITEM_PROPERTY_EFFECTID) or p.get(GFF_ITEM_PROP_PROPERTYNAME) or 0)
            power = float(p.get(GFF_ITEM_PROPERTY_POWERS) or 1.0)
            props.append({"property_id": pid, "power": power})

    var_table: dict[str, Any] = {}
    for v in root.get(GFF_SCRIPTVARTABLE) or []:
        if isinstance(v, dict):
            vname = str(v.get(GFF_SCRIPTVARTABLE_NAME) or "").strip("\x00")
            if vname:
                var_table[vname] = v.get(GFF_SCRIPTVARTABLE_VALUE)

    return {
        "tag": str(root.get(GFF_TAG) or "").strip("\x00"),
        "resref": str(root.get(GFF_TEMPLATERESREF) or "").strip("\x00"),
        "name": name_text.strip("\x00"),
        "name_strref": name_strref,
        "description": desc_text.strip("\x00"),
        "desc_strref": desc_strref,
        "base_item": int(root.get(GFF_ITEM_BASEID) or 0),
        "material": int(root.get(GFF_ITEM_MATERIAL) or 0),
        "item_level": int(root.get(1025) if root.get(1025) is not None else 0),
        "level_req": int(root.get(1026) or 1),
        "cost": int(root.get(GFF_ITEM_COST) or 0),
        "model_variation": int(root.get(GFF_ITEM_MODELVARIATION) or 0),
        "unique": int(root.get(1021) or 0),
        "icon": str(root.get(1018) or "").strip("\x00"),
        "properties": props,
        "var_table": var_table,
    }
