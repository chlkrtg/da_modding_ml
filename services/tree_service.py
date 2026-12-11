"""Сервисный слой Древа способностей, пользовательских модулей и экспорта модов."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from domain.ability_tree import (
    CLASS_META,
    _get_cached_base_templates,
    _seed_user_abilities_worker,
    build_user_class_trees,
    invalidate_user_trees_cache,
)
from domain.equipment import compute_weapon_damage_dps
from domain.i18n import get_translator
from infrastructure.bioware import load_passive_abilities_map, load_properties_map, load_tlk_strings
from infrastructure.models import UserAbilityModel
from infrastructure.repositories import (
    SqlAlchemyEquipmentRepository,
    SqlAlchemyModTreeRepository,
    SqlAlchemyProfileRepository,
)
from services.mod_export_service import (
    build_manifest_xml,
    build_module_export_files,
    get_passives_dictionary,
    get_persistent_dictionary,
    get_properties_catalog,
    pack_files_to_zip,
)


def _defaults_for_shape(shape: str, type_use: int) -> tuple[int, int]:
    """Возвращает (type_cost, type_category) по форме и type_use способности в DA2."""
    if shape == "root":
        return 0, 3
    if shape == "upgrade" or type_use == 4:
        return 0, 5
    if shape == "active" or type_use == 1:
        return 1, 2
    if shape == "modal" or type_use == 2:
        return 0, 1
    return 0, 1


class ModTreeService:
    """Оркестратор операций с древом способностей и модулями пользователя."""

    def __init__(self, repo: SqlAlchemyModTreeRepository) -> None:
        self._repo = repo

    def _build_heroes_combat_summary(self, user_id: int) -> list[dict[str, Any]]:
        """Возвращает персонажей пользователя с предрасчитанным базовым уроном для способностей."""
        primary_by_class = {
            "warrior": "Strength",
            "rogue": "Dexterity",
            "mage": "Magic",
        }
        prof_repo = SqlAlchemyProfileRepository(self._repo._session)
        eq_repo = SqlAlchemyEquipmentRepository(self._repo._session)
        chars = prof_repo.list_characters(user_id)
        items = eq_repo.list_items(user_id)
        items_by_id = {int(it["id"]): it for it in items}

        passives_gda = load_passive_abilities_map()
        props_gda = load_properties_map()
        ab_rows = eq_repo.list_passive_abilities(user_id, "campaign")
        passives_by_ab: dict[str, dict[str, float]] = {}
        for row in ab_rows:
            rf = row.get("raw_fields") or {}
            bonuses: dict[str, float] = {}
            for idx in range(1, 13):
                pid = int(rf.get(f"passive_{idx}") or 0)
                pinfo = passives_gda.get(pid)
                if not pinfo:
                    continue
                prop_info = props_gda.get(int(pinfo.get("property") or 0))
                if not prop_info:
                    continue
                stat_label = str(prop_info.get("label") or "").strip()
                if stat_label:
                    bonuses[stat_label] = bonuses.get(stat_label, 0.0) + float(
                        pinfo.get("modifier") or 0.0
                    )
            if bonuses:
                passives_by_ab[str(row["ability_id"])] = bonuses

        result: list[dict[str, Any]] = []
        for ch in chars:
            c_class = str(ch.get("class_key") or "mage")
            c_lvl = max(1, min(30, int(ch.get("level") or 1)))
            prim_key = primary_by_class.get(c_class, "Magic")

            attrs = ch.get("attributes") or {}
            entry = attrs.get(prim_key)
            prim_total = float(
                entry.get("base", 10)
                if isinstance(entry, dict)
                else (entry if entry is not None else 10)
            )

            for ab_id in ch.get("learned_abilities") or []:
                p_bonus = passives_by_ab.get(str(ab_id)) or {}
                prim_total += float(p_bonus.get(prim_key) or 0.0)

            eq = ch.get("equipped_items") or {}
            for item_id in eq.values():
                it = items_by_id.get(int(item_id or 0))
                if it:
                    st = it.get("stats") or {}
                    prim_total += float(st.get(prim_key) or 0.0)

            weapon_dmg = 4.0 + 0.5 * c_lvl
            main_item = items_by_id.get(int(eq.get("main_hand") or 0))
            if main_item:
                rf = main_item.get("raw_fields") or {}
                base_item_id = int(rf.get("base_item_id") or 0)
                eff_lvl = c_lvl if rf.get("is_scalable") else max(1, int(rf.get("item_level") or 1))
                dmg_info = compute_weapon_damage_dps(base_item_id, eff_lvl)
                if dmg_info is not None:
                    weapon_dmg = float(dmg_info[0])
                else:
                    for line in rf.get("display_lines") or []:
                        head = str(line).strip().split(" ", 1)[0]
                        if head.isdigit():
                            weapon_dmg = float(int(head))
                            break

            ability_base_dmg = round(weapon_dmg + 0.5 * max(0.0, prim_total - 10.0), 2)
            result.append(
                {
                    "id": int(ch["id"]),
                    "name": str(ch.get("name") or ""),
                    "class_key": c_class,
                    "level": c_lvl,
                    "primary_stat": round(prim_total, 1),
                    "weapon_damage": round(weapon_dmg, 1),
                    "ability_base_damage": ability_base_dmg,
                }
            )
        return result

    def get_tree_page_context(
        self, user_id: int, class_key: str, module_uid: str, lang: str = "ru"
    ) -> dict[str, Any]:
        """Собирает данные для рендера страницы /tree с учётом выбранного языка."""
        norm_lang = "en" if str(lang).strip().lower() == "en" else "ru"
        tr = get_translator(norm_lang)
        norm_class = class_key if class_key in CLASS_META else "mage"
        user_mods = self._repo.list_modules(user_id)
        modules_list: list[dict[str, Any]] = [
            {
                "uid": "campaign",
                "title": tr["tree_mod_campaign_title"],
                "description": tr["tree_mod_campaign_desc"],
                "version": "1.0",
                "image": "",
                "release_date": "",
                "is_builtin": True,
            },
            *user_mods,
        ]
        active_module = next(
            (m for m in modules_list if m["uid"] == module_uid),
            next(iter(modules_list)),
        )
        active_uid = str(active_module["uid"])
        trees = build_user_class_trees(user_id, norm_class, module_uid=active_uid, lang=norm_lang)

        props_cat = [dict(item) for item in get_properties_catalog()]
        passives_dict = {
            k: dict(v) for k, v in get_passives_dictionary(user_id, active_uid).items()
        }

        if norm_lang == "en":
            tlk_en = load_tlk_strings("en")
            props_raw = load_properties_map()
            for entry in props_cat:
                pid = int(entry.get("id") or 0)
                pinfo = props_raw.get(pid) or {}
                sref = int(pinfo.get("name_strref") or 0)
                if sref and tlk_en.get(sref):
                    entry["name"] = tlk_en[sref].strip()

            for p_entry in passives_dict.values():
                prop_id = int(p_entry.get("property") or 0)
                pinfo = props_raw.get(prop_id) or {}
                sref = int(pinfo.get("name_strref") or 0)
                if sref and tlk_en.get(sref):
                    en_prop_name = tlk_en[sref].strip()
                    p_entry["prop_name"] = en_prop_name
                    mod_val = float(p_entry.get("modifier") or 0.0)
                    sign = "+" if mod_val > 0 else ""
                    if 0 < abs(mod_val) < 1.0:
                        pct = mod_val * 100.0
                        num_str = (
                            f"{int(round(pct))}%" if abs(pct - round(pct)) < 1e-4 else f"{pct:.1f}%"
                        )
                    else:
                        num_str = (
                            str(int(mod_val))
                            if mod_val.is_integer()
                            else f"{mod_val:.2f}".rstrip("0").rstrip(".")
                        )
                    formatted = f"{en_prop_name}: {sign}{num_str}"
                    p_entry["label"] = formatted
                    p_entry["summary"] = formatted

        return {
            "class_key": norm_class,
            "class_meta": CLASS_META,
            "trees": trees,
            "nodes_map": {str(n["id"]): n for s in trees for n in s["nodes"]},
            "modules": modules_list,
            "active_module": active_module,
            "properties_catalog": props_cat,
            "passives_map": passives_dict,
            "persistent_map": get_persistent_dictionary(user_id, active_uid),
            "characters": self._build_heroes_combat_summary(user_id),
        }

    def add_school(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Добавляет новую ветку специализации в модуль пользователя."""
        module_uid = str(payload.get("module_uid") or "campaign").strip() or "campaign"
        if module_uid.lower() == "campaign":
            raise PermissionError("Базовую кампанию изменять нельзя — создайте новый модуль")

        class_key = str(payload.get("class_key") or "mage").strip()
        if class_key not in CLASS_META:
            class_key = "mage"

        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("Укажите название ветки специализации")

        raw_code = str(payload.get("code") or "").strip().upper()
        icon = str(payload.get("icon") or "ico_attack").strip() or "ico_attack"
        description = str(payload.get("description") or "").strip()
        is_spec_flag = (
            1
            if str(payload.get("is_spec", "1")).strip().lower() in ("1", "true", "yes", "да")
            else 0
        )

        class_prefix = str(CLASS_META[class_key]["prefix"])
        clean_code = "".join(
            c if c.isalnum() or c == "_" else "_" for c in (raw_code or "CUSTOM_SPEC")
        )
        clean_code = clean_code.strip("_") or "CUSTOM_SPEC"
        if not clean_code.startswith(class_prefix):
            clean_code = f"{class_prefix}{clean_code}"
        if clean_code.endswith("_ROOT"):
            clean_code = clean_code[:-5]

        existing_prefixes = self._repo.get_existing_school_prefixes(user_id, module_uid, class_key)
        base_code = clean_code
        suffix_idx = 2
        while f"{clean_code}_" in existing_prefixes:
            clean_code = f"{base_code}_{suffix_idx}"
            suffix_idx += 1

        school_prefix = f"{clean_code}_"
        root_label = f"{clean_code}_ROOT"

        base_next = max(self._repo.get_max_ability_id(user_id), 900000)
        prereq_id = ((base_next // 10) + 1) * 10
        root_id = prereq_id + 1

        existing_roots = self._repo.list_custom_roots(user_id, module_uid, class_key)
        base_gui = {"warrior": 150, "rogue": 250, "mage": 350}.get(class_key, 350)
        used_gui_ids = {int((r.raw_fields or {}).get("gui_type_id") or 0) for r in existing_roots}
        gui_type_id = base_gui
        while gui_type_id in used_gui_ids:
            gui_type_id += 1

        prereq_ability = UserAbilityModel(
            user_id=user_id,
            module_uid=module_uid,
            ability_id=prereq_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=clean_code,
            name=title,
            description="",
            prereq_level=0,
            prereq_investment=0,
            shape="passive",
            is_upgrade=False,
            type_use=3,
            icon="",
            x=0.0,
            y=0.0,
            req_1=0,
            req_2=0,
            cost=0.0,
            cooldown=0.0,
            float_1=0.0,
            float_2=0.0,
            is_custom=True,
            is_deleted=True,
            raw_fields={
                "ID": prereq_id,
                "Label": clean_code,
                "$1ABD6665": 0,
                "type_category": 6,
                "type_use": 3,
                "is_prereq_hidden": 1,
            },
        )
        root_ability = UserAbilityModel(
            user_id=user_id,
            module_uid=module_uid,
            ability_id=root_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=root_label,
            name=title,
            description=description,
            prereq_level=1,
            prereq_investment=0,
            shape="root",
            is_upgrade=False,
            type_use=3,
            icon=icon,
            x=200.0,
            y=65.0,
            req_1=0,
            req_2=0,
            cost=0.0,
            cooldown=0.0,
            float_1=0.0,
            float_2=0.0,
            is_custom=True,
            is_deleted=False,
            raw_fields={
                "ID": root_id,
                "Label": root_label,
                "$1ABD6665": 6201951,
                "icon": icon,
                "type_category": 3,
                "type_use": 3,
                "$0CA45F1D": prereq_id,
                "prereq_id": prereq_id,
                "gui_type_id": gui_type_id,
                "is_spec": is_spec_flag,
            },
        )
        node_dict = self._repo.create_school_nodes(prereq_ability, root_ability)
        invalidate_user_trees_cache(user_id)
        return node_dict

    def delete_school(self, user_id: int, module_uid: str, school_prefix: str) -> None:
        """Удаляет пользовательскую ветку из модуля."""
        if not module_uid or module_uid.lower() == "campaign":
            raise PermissionError("Ветки базовой кампании удалить нельзя")
        if not school_prefix:
            raise ValueError("Не указан префикс ветки (school_prefix)")
        if not self._repo.delete_custom_school(user_id, module_uid, school_prefix):
            raise PermissionError("Удалять можно только пользовательские ветки")
        invalidate_user_trees_cache(user_id)

    def add_ability(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Добавляет новую способность в выбранную школу модуля."""
        module_uid = str(payload.get("module_uid") or "campaign").strip() or "campaign"
        if module_uid.lower() == "campaign":
            raise PermissionError("Базовую кампанию изменять нельзя — создайте новый модуль")

        class_key = str(payload.get("class_key") or "mage").strip()
        if class_key not in CLASS_META:
            class_key = "mage"
        school_prefix = str(payload.get("school_prefix") or "").strip()
        if not school_prefix:
            raise ValueError("Не указана ветка (school_prefix)")

        name = str(payload.get("name") or "Новая способность").strip()
        label = str(payload.get("label") or f"{school_prefix}NEW_ABILITY").strip().upper()
        description = str(payload.get("description") or "").strip()
        shape = str(payload.get("shape") or "active").strip()
        if shape not in ("active", "passive", "modal", "upgrade", "root"):
            shape = "active"
        type_use_map = {"active": 1, "modal": 2, "passive": 3, "upgrade": 4, "root": 3}
        type_use = type_use_map.get(shape, 1)

        icon = str(payload.get("icon") or "ico_attack").strip() or "ico_attack"
        x = float(payload.get("x", 200.0))
        y = float(payload.get("y", 200.0))
        req_1 = int(payload.get("req_1", 0))
        req_2 = int(payload.get("req_2", 0))
        cost = float(payload.get("cost", 20.0))
        cooldown = float(payload.get("cooldown", 15.0))
        float_1 = float(payload.get("float_1", 1.5))
        float_2 = float(payload.get("float_2", 1.0))

        t_cost, t_cat = _defaults_for_shape(shape, type_use)
        raw_fields: dict[str, Any] = dict(payload.get("raw_fields") or {})
        raw_fields.update(
            {
                "Label": label,
                "icon": icon,
                "$1ABD6665": 6204881
                if shape == "upgrade"
                else (6201461 if shape == "passive" else 6201951),
                "$C04C7DA3": t_cost,
                "type_cost": t_cost,
                "type_category": t_cat,
                "type_use": type_use,
                "Cost": cost,
                "cooldown": cooldown,
                "float_1": float_1,
                "float_2": float_2,
                "$AFE104A2": x,
                "$B6FA35E3": y,
                "$B2DE6B6B": req_1,
                "$99F338A8": req_2,
            }
        )

        if shape == "upgrade" and req_1 > 0:
            existing_sub_ids = self._repo.get_existing_upgrade_ids(user_id, req_1)
            new_id = req_1 + 1
            while new_id in existing_sub_ids:
                new_id += 1
        else:
            base_next = max(self._repo.get_max_ability_id(user_id), 900000)
            new_id = ((base_next // 10) + 1) * 10
        raw_fields["ID"] = new_id

        ability = UserAbilityModel(
            user_id=user_id,
            module_uid=module_uid,
            ability_id=new_id,
            class_key=class_key,
            school_prefix=school_prefix,
            label=label,
            name=name,
            description=description,
            prereq_level=int(payload.get("prereq_level", 1)),
            prereq_investment=int(payload.get("prereq_investment", 0)),
            shape=shape,
            is_upgrade=(shape == "upgrade"),
            type_use=type_use,
            icon=icon,
            x=x,
            y=y,
            req_1=req_1,
            req_2=req_2,
            cost=cost,
            cooldown=cooldown,
            float_1=float_1,
            float_2=float_2,
            is_custom=True,
            is_deleted=False,
            raw_fields=raw_fields,
        )
        node_dict = self._repo.create_ability_node(ability)
        invalidate_user_trees_cache(user_id)
        return node_dict

    def _clone_campaign_ability(
        self, user_id: int, module_uid: str, ability_id: int
    ) -> UserAbilityModel:
        base_row = self._repo.get_ability(user_id, "campaign", ability_id)
        if base_row is not None:
            return UserAbilityModel(
                user_id=user_id,
                module_uid=module_uid,
                ability_id=base_row.ability_id,
                class_key=base_row.class_key,
                school_prefix=base_row.school_prefix,
                label=base_row.label,
                name=base_row.name,
                description=base_row.description,
                prereq_level=base_row.prereq_level,
                prereq_investment=base_row.prereq_investment,
                shape=base_row.shape,
                is_upgrade=base_row.is_upgrade,
                type_use=base_row.type_use,
                icon=base_row.icon,
                x=base_row.x,
                y=base_row.y,
                req_1=base_row.req_1,
                req_2=base_row.req_2,
                cost=base_row.cost,
                cooldown=base_row.cooldown,
                float_1=base_row.float_1,
                float_2=base_row.float_2,
                is_custom=base_row.is_custom,
                is_deleted=False,
                upgraded_description=base_row.upgraded_description,
                upgraded_stats=dict(base_row.upgraded_stats or {}),
                base_stats=dict(base_row.base_stats or {}),
                raw_fields=dict(base_row.raw_fields or {}),
            )

        for c_key, schools in _get_cached_base_templates().items():
            for school in schools:
                spref = str(school["school_prefix"])
                for node in school.get("nodes") or []:
                    if int(node["id"]) == ability_id:
                        return UserAbilityModel(
                            user_id=user_id,
                            module_uid=module_uid,
                            ability_id=ability_id,
                            class_key=c_key,
                            school_prefix=spref,
                            label=str(node["label"]),
                            name=str(node["name"]),
                            description=str(node.get("description", "")),
                            prereq_level=int(node.get("prereq_level", 0)),
                            prereq_investment=int(node.get("prereq_investment", 0)),
                            shape=str(node["shape"]),
                            is_upgrade=bool(node.get("is_upgrade", False)),
                            type_use=int(node["type_use"]),
                            icon=str(node["icon"]),
                            x=float(node["x"]),
                            y=float(node["y"]),
                            req_1=int(node["req_1"]),
                            req_2=int(node["req_2"]),
                            cost=float(node["cost"]),
                            cooldown=float(node["cooldown"]),
                            float_1=float(node["float_1"]),
                            float_2=float(node["float_2"]),
                            is_custom=False,
                            is_deleted=False,
                            upgraded_description=str(node.get("upgraded_description", "")),
                            upgraded_stats=dict(node.get("upgraded_stats") or {}),
                            base_stats=dict(node.get("base_stats") or {}),
                            raw_fields=dict(node.get("raw_fields") or {}),
                        )
        raise LookupError("Способность не найдена")

    def delete_ability(
        self, user_id: int, module_uid: str, ability_id: int, reset_override: bool
    ) -> dict[str, Any] | None:
        """Удаляет или сбрасывает переопределение способности в модуле."""
        if module_uid.lower() == "campaign":
            raise PermissionError("Базовую кампанию изменять нельзя — создайте новый модуль")

        target = self._repo.get_ability(user_id, module_uid, ability_id)
        if target is None:
            target = self._clone_campaign_ability(user_id, module_uid, ability_id)

        if reset_override or (target.is_custom and target.module_uid == module_uid):
            if target.id is not None:
                self._repo.delete_ability_and_commit(target)
            else:
                target.is_deleted = True
                self._repo.add_and_commit_ability(target)

        if not reset_override:
            for row in self._repo.list_module_abilities(user_id, module_uid):
                rf = dict(row.raw_fields or {})
                changed = False
                for u_idx in range(1, 5):
                    if int(rf.get(f"upgrade_{u_idx}") or 0) == ability_id:
                        rf[f"upgrade_{u_idx}"] = 0
                        changed = True
                if changed:
                    row.raw_fields = rf
            self._repo.commit()

        invalidate_user_trees_cache(user_id)

        if reset_override:
            orig_row = self._repo.get_ability(user_id, "campaign", ability_id)
            if orig_row is not None:
                return orig_row.to_node_dict()
            from domain.ability_tree import _get_cached_base_templates

            for schools in _get_cached_base_templates().values():
                for school in schools:
                    for node in school.get("nodes") or []:
                        if int(node["id"]) == ability_id:
                            return dict(node)
        return None

    def update_ability(
        self, user_id: int, module_uid: str, ability_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Редактирует параметры способности (создаёт override при необходимости)."""
        if module_uid.lower() == "campaign":
            raise PermissionError("Базовую кампанию изменять нельзя — создайте новый модуль")

        target = self._repo.get_ability(user_id, module_uid, ability_id)
        if target is None:
            target = self._clone_campaign_ability(user_id, module_uid, ability_id)

        default_type_use = 4 if target.is_upgrade else int(target.type_use or 0)
        new_shape = str(
            payload.get("shape") or ("upgrade" if target.is_upgrade else target.shape)
        ).strip()
        raw_type_use = payload.get("type_use")
        new_type_use = int(raw_type_use if raw_type_use is not None else default_type_use)

        if (target.is_upgrade or int(target.type_use or 0) == 4) and (
            new_shape != "upgrade" or new_type_use != 4
        ):
            raise ValueError("Нельзя изменить форму существующего улучшения")

        is_root_node = (
            target.shape == "root"
            or target.label.endswith("_ROOT")
            or int((target.raw_fields or {}).get("gui_type_id") or 0) > 0
        )
        if is_root_node and new_shape != "root":
            raise ValueError("Нельзя изменить форму корневого узла ветки")

        if not (target.is_upgrade or int(target.type_use or 0) == 4) and (
            new_shape == "upgrade" or new_type_use == 4
        ):
            raise ValueError("Нельзя превратить обычную способность в улучшение")
        if not is_root_node and new_shape == "root":
            raise ValueError("Нельзя превратить обычную способность в корень школы")

        for text_field in ("name", "label", "description", "icon", "shape"):
            if text_field in payload and payload[text_field] is not None:
                setattr(target, text_field, str(payload[text_field]).strip())

        for int_field in ("prereq_level", "prereq_investment", "req_1", "req_2", "type_use"):
            if int_field in payload and payload[int_field] is not None:
                setattr(target, int_field, int(payload[int_field]))

        for float_field in ("x", "y", "cost", "cooldown", "float_1", "float_2"):
            if float_field in payload and payload[float_field] is not None:
                setattr(target, float_field, float(payload[float_field]))

        incoming_raw = payload.get("raw_fields")
        merged_raw = dict(target.raw_fields or {})
        if isinstance(incoming_raw, dict):
            for rk, rv in incoming_raw.items():
                merged_raw[str(rk)] = rv

        has_upgrades = any(int(merged_raw.get(f"upgrade_{idx}") or 0) > 0 for idx in range(1, 5))
        if has_upgrades and (target.shape in ("passive", "root") or int(target.type_use) == 3):
            raise ValueError("Нельзя сделать способность пассивной, пока к ней привязаны улучшения")

        target.is_upgrade = target.shape == "upgrade" or int(target.type_use) == 4
        t_cost, t_cat = _defaults_for_shape(target.shape, int(target.type_use))
        merged_raw.update(
            {
                "Label": target.label,
                "icon": target.icon,
                "$1ABD6665": 6204881
                if target.is_upgrade
                else (6201461 if target.shape == "passive" else 6201951),
                "$C04C7DA3": t_cost,
                "type_category": t_cat,
                "type_use": int(target.type_use),
                "Cost": target.cost,
                "cooldown": target.cooldown,
                "float_1": target.float_1,
                "float_2": target.float_2,
                "$AFE104A2": target.x,
                "$B6FA35E3": target.y,
                "$B2DE6B6B": target.req_1,
                "$99F338A8": target.req_2,
            }
        )
        target.raw_fields = merged_raw

        new_base_stats = dict(target.base_stats or {})
        for k in ("cost", "cooldown", "float_1", "float_2"):
            v = float(getattr(target, k))
            if abs(v) > 1e-9:
                new_base_stats[k] = round(v, 2)
            else:
                new_base_stats.pop(k, None)
        for rk, rv in merged_raw.items():
            if rk.startswith(("float_", "int_", "passive_")) and rv not in (None, ""):
                try:
                    num = float(rv)
                    if abs(num) > 1e-9:
                        new_base_stats[rk] = (
                            int(num) if rk.startswith(("int_", "passive_")) else round(num, 2)
                        )
                    else:
                        new_base_stats.pop(rk, None)
                except (TypeError, ValueError):
                    pass
        target.base_stats = new_base_stats
        target.is_deleted = False

        node_dict = self._repo.add_and_commit_ability(target)
        invalidate_user_trees_cache(user_id)
        return node_dict

    def save_module(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Создаёт или обновляет паспорт модуля пользователя."""
        mode = str(payload.get("mode") or "create").strip()
        original_uid = str(payload.get("original_uid") or "").strip()
        uid = str(payload.get("uid") or "").strip()
        title = str(payload.get("title") or "").strip()

        if not uid or uid.lower() == "campaign":
            raise ValueError("Укажите уникальный UID модуля (не campaign)")
        if not title:
            raise ValueError("Укажите название модуля")

        res = self._repo.save_module(
            user_id=user_id,
            mode=mode,
            original_uid=original_uid,
            uid=uid,
            title=title,
            description=str(payload.get("description") or "").strip(),
            version=str(payload.get("version") or "1.0").strip() or "1.0",
            image=str(payload.get("image") or "").strip(),
            release_date=str(payload.get("release_date") or "").strip(),
        )
        invalidate_user_trees_cache(user_id)
        return res

    def reset_campaign(self, user_id: int) -> None:
        """Сбрасывает локальные изменения в базовой кампании."""
        self._repo.reset_campaign_abilities(user_id)
        invalidate_user_trees_cache(user_id)
        _seed_user_abilities_worker(user_id)

    def build_manifest(self, user_id: int, uid: str, username: str) -> str:
        """Формирует manifest.xml для модуля пользователя."""
        mod = self._repo.get_module(user_id, uid)
        if mod is None:
            raise LookupError("Модуль не найден")
        return build_manifest_xml(mod, username)

    def delete_module(self, user_id: int, uid: str) -> None:
        """Удаляет пользовательский модуль."""
        clean_uid = uid.strip()
        if not clean_uid or clean_uid.lower() == "campaign":
            raise ValueError("Базовую кампанию удалить нельзя")
        if not self._repo.delete_module(user_id, clean_uid):
            raise LookupError("Модуль не найден")
        invalidate_user_trees_cache(user_id)

    def create_passive(
        self, user_id: int, uid: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Создаёт пользовательскую пассивную способность в модуле."""
        clean_uid = uid.strip()
        if not clean_uid or clean_uid.lower() == "campaign":
            raise PermissionError("Создавать пассивки можно только в пользовательском модуле")

        property_id = int(payload.get("property_id") or 0)
        if property_id <= 0:
            raise ValueError("Выберите характеристику (property)")
        modifier = float(payload.get("modifier") or 0.0)
        custom_label = str(payload.get("label") or "").strip().upper()

        new_pid = self._repo.create_passive(user_id, clean_uid, property_id, modifier, custom_label)
        return get_passives_dictionary(user_id, clean_uid).get(str(new_pid))

    def delete_passive(self, user_id: int, uid: str, passive_id: int) -> None:
        """Удаляет пользовательскую пассивную способность."""
        clean_uid = uid.strip()
        if not clean_uid or clean_uid.lower() == "campaign":
            raise PermissionError("Базовые пассивки удалить нельзя")
        if not self._repo.delete_passive(user_id, clean_uid, passive_id):
            raise LookupError("Пассивка не найдена")

    def create_persistent(
        self, user_id: int, uid: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Создаёт пользовательскую область действия в модуле."""
        clean_uid = uid.strip()
        if not clean_uid or clean_uid.lower() == "campaign":
            raise PermissionError("Создавать области можно только в пользовательском модуле")

        radius = float(payload.get("radius") or 0.0)
        if radius <= 0:
            raise ValueError("Укажите положительный радиус области (в метрах)")

        new_aid = self._repo.create_persistent(
            user_id=user_id,
            module_uid=clean_uid,
            shape_type=int(payload.get("shape_type") or 1),
            radius=radius,
            param_2=float(payload.get("param_2") or 0.0),
            custom_id=int(payload.get("persistent_id") or 0),
        )
        return get_persistent_dictionary(user_id, clean_uid).get(str(new_aid))

    def delete_persistent(self, user_id: int, uid: str, persistent_id: int) -> None:
        """Удаляет пользовательскую область действия."""
        clean_uid = uid.strip()
        if not clean_uid or clean_uid.lower() == "campaign":
            raise PermissionError("Базовые области удалить нельзя")
        if not self._repo.delete_persistent(user_id, clean_uid, persistent_id):
            raise LookupError("Область не найдена")

    def export_module(
        self,
        user_id: int,
        uid: str,
        username: str,
        parts: list[str],
        strref_mode: str,
    ) -> tuple[dict[str, bytes], str, str]:
        """Собирает экспортируемые файлы модуля и обновляет отметку экспорта."""
        clean_uid = uid.strip()
        mod = self._repo.get_module(user_id, clean_uid)
        if mod is None:
            raise LookupError("Модуль не найден")

        files = build_module_export_files(
            user_id=user_id,
            mod=mod,
            publisher=username,
            selected_parts=parts,
            strref_mode=strref_mode,
        )
        now_dt = datetime.now(UTC)
        self._repo.mark_module_exported(mod, now_dt)
        exported_str = now_dt.astimezone().strftime("%d.%m.%Y %H:%M")
        return files, exported_str, clean_uid

    @staticmethod
    def pack_zip(files: dict[str, bytes], module_uid: str) -> bytes:
        return pack_files_to_zip(files, module_uid=module_uid)
