"""Реализация репозиториев пользователей и предсказаний на SQLAlchemy."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, desc, func, select, update
from sqlalchemy.orm import Session

from domain.ability_tree import schedule_user_abilities_seed
from domain.prediction import Prediction
from domain.user import User
from infrastructure.models import (
    CharacterModel,
    EquipmentItemModel,
    ModModuleModel,
    PredictionModel,
    UserAbilityModel,
    UserModel,
    UserPassiveModel,
    UserPersistentModel,
)


class SqlAlchemyUserRepository:
    """Репозиторий для работы с таблицей users."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: UserModel) -> User:
        return User(
            id=row.id,
            username=row.username,
            hashed_password=row.hashed_password,
            created_at=row.created_at,
        )

    def get_by_id(self, user_id: int) -> User | None:
        row = self._session.get(UserModel, user_id)
        return self._to_domain(row) if row is not None else None

    def get_by_username(self, username: str) -> User | None:
        stmt = select(UserModel).where(UserModel.username == username)
        row = self._session.scalar(stmt)
        return self._to_domain(row) if row is not None else None

    def create(self, username: str, hashed_password: str) -> User:
        row = UserModel(username=username, hashed_password=hashed_password)
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        schedule_user_abilities_seed(row.id)
        return self._to_domain(row)

    def delete_by_id(self, user_id: int) -> bool:
        row = self._session.get(UserModel, user_id)
        if row is None:
            return False
        self._session.delete(row)
        self._session.commit()
        return True


class SqlAlchemyPredictionRepository:
    """Репозиторий для работы с таблицей predictions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: PredictionModel) -> Prediction:
        return Prediction(
            id=row.id,
            user_id=row.user_id,
            input_data=dict(row.input_data),
            prediction=dict(row.prediction),
            created_at=row.created_at,
        )

    def create(
        self,
        user_id: int,
        input_data: dict[str, Any],
        prediction: dict[str, Any],
    ) -> Prediction:
        row = PredictionModel(
            user_id=user_id,
            input_data=input_data,
            prediction=prediction,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        return self._to_domain(row)

    def list_by_user(self, user_id: int, limit: int = 50) -> list[Prediction]:
        stmt = (
            select(PredictionModel)
            .where(PredictionModel.user_id == user_id)
            .order_by(desc(PredictionModel.created_at))
            .limit(limit)
        )
        rows = self._session.scalars(stmt).all()
        return [self._to_domain(r) for r in rows]

    def delete_by_user_and_mode(self, user_id: int, mode: str) -> int:
        stmt = select(PredictionModel).where(PredictionModel.user_id == user_id)
        rows = self._session.scalars(stmt).all()
        ids_to_delete = [
            row.id
            for row in rows
            if isinstance(row.input_data, dict) and row.input_data.get("mode") == mode
        ]
        if not ids_to_delete:
            return 0
        for row in rows:
            if row.id in ids_to_delete:
                self._session.delete(row)
        self._session.commit()
        return len(ids_to_delete)


class SqlAlchemyEquipmentRepository:
    """Репозиторий для работы со снаряжением, персонажами и пассивками пользователя."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_modules(self, user_id: int) -> list[dict[str, str]]:
        mods = list(
            self._session.scalars(
                select(ModModuleModel)
                .where(ModModuleModel.user_id == user_id)
                .order_by(ModModuleModel.id.asc())
            ).all()
        )
        return [{"uid": "campaign", "title": "Основная кампания DA2"}] + [
            {"uid": m.uid, "title": f"{m.title} ({m.uid})"} for m in mods
        ]

    def list_characters(self, user_id: int) -> list[dict[str, Any]]:
        chars = list(
            self._session.scalars(
                select(CharacterModel)
                .where(CharacterModel.user_id == user_id)
                .order_by(CharacterModel.id.desc())
            ).all()
        )
        return [c.to_dict() for c in chars]

    def sync_server_items(self, user_id: int) -> int:
        return 0

    def list_items(self, user_id: int) -> list[dict[str, Any]]:
        from services.item_catalog_service import get_virtual_base_items

        db_rows = list(
            self._session.scalars(
                select(EquipmentItemModel)
                .where(EquipmentItemModel.user_id == user_id)
                .order_by(EquipmentItemModel.id.desc())
            ).all()
        )
        user_items = [it.to_dict() for it in db_rows]
        user_tags = {
            str(it.get("item_tag") or "").strip().lower() for it in user_items if it.get("item_tag")
        }

        base_items = [
            dict(b_it)
            for b_it in get_virtual_base_items()
            if str(b_it.get("item_tag") or "").strip().lower() not in user_tags
        ]
        return user_items + base_items

    def list_passive_abilities(self, user_id: int, module_uid: str) -> list[dict[str, Any]]:
        rows = list(
            self._session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.module_uid.in_(["campaign", module_uid]),
                    UserAbilityModel.is_deleted.is_(False),
                )
            ).all()
        )
        by_id: dict[int, UserAbilityModel] = {}
        for r in rows:
            if r.ability_id not in by_id or r.module_uid == module_uid:
                by_id[r.ability_id] = r
        return [
            {
                "ability_id": ab.ability_id,
                "shape": ab.shape,
                "raw_fields": dict(ab.raw_fields or {}),
            }
            for ab in by_id.values()
        ]

    def create_item(self, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
        item = EquipmentItemModel(user_id=user_id, **data)
        self._session.add(item)
        self._session.commit()
        self._session.refresh(item)
        return item.to_dict()

    def update_item(
        self, user_id: int, item_id: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        if item_id < 0:
            from services.item_catalog_service import get_virtual_base_items

            base_match = next(
                (b for b in get_virtual_base_items() if int(b["id"]) == item_id), None
            )
            if base_match is None:
                return None
            clone_data = {
                "item_tag": base_match["item_tag"],
                "name": base_match["name"],
                "slot": base_match["slot"],
                "item_type": base_match["item_type"],
                "class_restriction": base_match.get("class_restriction") or "all",
                "level_req": base_match["level_req"],
                "icon": base_match["icon"],
                "description": base_match["description"],
                "stats": dict(base_match["stats"]),
                "raw_fields": dict(base_match["raw_fields"]),
            }
            clone_data.update(updates)
            return self.create_item(user_id, clone_data)

        item = self._session.scalars(
            select(EquipmentItemModel).where(
                EquipmentItemModel.id == item_id,
                EquipmentItemModel.user_id == user_id,
            )
        ).first()
        if item is None:
            return None
        for key, val in updates.items():
            setattr(item, key, val)
        self._session.commit()
        self._session.refresh(item)
        return item.to_dict()

    def delete_item(self, user_id: int, item_id: int) -> bool:
        item = self._session.scalars(
            select(EquipmentItemModel).where(
                EquipmentItemModel.id == item_id,
                EquipmentItemModel.user_id == user_id,
            )
        ).first()
        if item is None:
            return False
        self._session.delete(item)
        self._session.commit()
        return True

    def upsert_items_batch(
        self, user_id: int, items_payloads: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        existing_by_tag = {
            row.item_tag: row
            for row in self._session.scalars(
                select(EquipmentItemModel).where(EquipmentItemModel.user_id == user_id)
            ).all()
            if row.item_tag
        }
        result_items: list[dict[str, Any]] = []
        for item_data in items_payloads:
            tag_val = str(item_data.get("item_tag") or "").strip()
            existing = existing_by_tag.get(tag_val)
            if existing is not None:
                existing.name = item_data["name"]
                existing.slot = item_data["slot"]
                existing.item_type = item_data["item_type"]
                existing.level_req = item_data["level_req"]
                existing.icon = item_data["icon"]
                existing.description = item_data["description"]
                existing.stats = item_data["stats"]
                existing.raw_fields = item_data["raw_fields"]
                self._session.flush()
                result_items.append(existing.to_dict())
            else:
                new_item = EquipmentItemModel(
                    user_id=user_id,
                    class_restriction="all",
                    **{**item_data, "item_tag": tag_val or "imported_uti"},
                )
                self._session.add(new_item)
                self._session.flush()
                if tag_val:
                    existing_by_tag[tag_val] = new_item
                result_items.append(new_item.to_dict())

        self._session.commit()
        return result_items


class SqlAlchemyProfileRepository:
    """Репозиторий профиля пользователя, персонажей и связанных каталогов."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_summary_counts(self, user_id: int) -> dict[str, Any]:
        from services.item_catalog_service import get_virtual_base_items

        mods = list(
            self._session.scalars(
                select(ModModuleModel).where(ModModuleModel.user_id == user_id)
            ).all()
        )
        custom_abs = list(
            self._session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.is_custom.is_(True),
                )
            ).all()
        )
        db_items_count = int(
            self._session.scalar(
                select(func.count(EquipmentItemModel.id)).where(
                    EquipmentItemModel.user_id == user_id
                )
            )
            or 0
        )
        return {
            "mods_count": len(mods),
            "mod_names": [f"{m.title} ({m.uid})" for m in mods],
            "custom_abilities_count": len(custom_abs),
            "ab_names": [f"{a.name or a.label} (ID {a.ability_id})" for a in custom_abs[:12]],
            "items_count": len(get_virtual_base_items()) + db_items_count,
        }

    def list_characters(self, user_id: int) -> list[dict[str, Any]]:
        chars = list(
            self._session.scalars(
                select(CharacterModel)
                .where(CharacterModel.user_id == user_id)
                .order_by(CharacterModel.id.desc())
            ).all()
        )
        return [c.to_dict() for c in chars]

    def get_user_password_hash(self, user_id: int) -> str | None:
        row = self._session.get(UserModel, user_id)
        return row.hashed_password if row is not None else None

    def update_user_password_hash(self, user_id: int, new_hash: str) -> bool:
        row = self._session.get(UserModel, user_id)
        if row is None:
            return False
        row.hashed_password = new_hash
        self._session.commit()
        return True

    def create_character(self, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
        char = CharacterModel(user_id=user_id, **data)
        self._session.add(char)
        self._session.commit()
        self._session.refresh(char)
        return char.to_dict()

    def get_character_model(self, user_id: int, char_id: int) -> CharacterModel | None:
        return self._session.scalars(
            select(CharacterModel).where(
                CharacterModel.id == char_id,
                CharacterModel.user_id == user_id,
            )
        ).first()

    def save_character_model(self, char: CharacterModel) -> dict[str, Any]:
        self._session.commit()
        self._session.refresh(char)
        return char.to_dict()

    def delete_character(self, user_id: int, char_id: int) -> bool:
        char = self.get_character_model(user_id, char_id)
        if char is None:
            return False
        self._session.delete(char)
        self._session.commit()
        return True

    def ensure_user_items_synced(self, user_id: int) -> list[EquipmentItemModel]:
        return list(
            self._session.scalars(
                select(EquipmentItemModel).where(EquipmentItemModel.user_id == user_id)
            ).all()
        )

    def schedule_items_sync(self, user_id: int) -> None:
        return None

    def add_character_and_flush(self, user_id: int, data: dict[str, Any]) -> CharacterModel:
        char = CharacterModel(user_id=user_id, **data)
        self._session.add(char)
        self._session.flush()
        return char

    def upsert_save_equipment_item(
        self,
        user_id: int,
        existing_row: EquipmentItemModel | None,
        item_data: dict[str, Any],
    ) -> EquipmentItemModel:
        if existing_row is not None:
            existing_row.name = item_data["name"]
            existing_row.slot = item_data["slot"]
            existing_row.item_type = item_data["item_type"]
            existing_row.level_req = item_data["level_req"]
            existing_row.icon = item_data["icon"]
            existing_row.description = item_data["description"]
            existing_row.stats = item_data["stats"]
            existing_row.raw_fields = item_data["raw_fields"]
            self._session.flush()
            return existing_row

        new_row = EquipmentItemModel(
            user_id=user_id,
            class_restriction="all",
            **item_data,
        )
        self._session.add(new_row)
        self._session.flush()
        return new_row

    def commit(self) -> None:
        self._session.commit()


class SqlAlchemyModTreeRepository:
    """Репозиторий для работы с модулями, древами способностей, пассивками и областями."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_modules(self, user_id: int) -> list[dict[str, Any]]:
        mods = list(
            self._session.scalars(
                select(ModModuleModel)
                .where(ModModuleModel.user_id == user_id)
                .order_by(ModModuleModel.id.asc())
            ).all()
        )
        return [m.to_dict() for m in mods]

    def get_module(self, user_id: int, uid: str) -> ModModuleModel | None:
        return self._session.scalars(
            select(ModModuleModel).where(
                ModModuleModel.user_id == user_id,
                ModModuleModel.uid == uid,
            )
        ).first()

    def save_module(
        self,
        user_id: int,
        mode: str,
        original_uid: str,
        uid: str,
        title: str,
        description: str,
        version: str,
        image: str,
        release_date: str,
    ) -> dict[str, Any]:
        if mode == "edit" and original_uid and original_uid.lower() != "campaign":
            mod = self.get_module(user_id, original_uid)
            if mod is None:
                raise LookupError("Редактируемый модуль не найден")

            if uid != original_uid:
                if self.get_module(user_id, uid) is not None:
                    raise ValueError(f"Модуль с UID '{uid}' уже существует")
                self._session.execute(
                    update(UserAbilityModel)
                    .where(
                        UserAbilityModel.user_id == user_id,
                        UserAbilityModel.module_uid == original_uid,
                    )
                    .values(module_uid=uid)
                )
                mod.uid = uid

            mod.title = title
            mod.description = description
            mod.version = version
            mod.image = image
            mod.release_date = release_date
        else:
            if self.get_module(user_id, uid) is not None:
                raise ValueError(f"Модуль с UID '{uid}' уже существует")
            mod = ModModuleModel(
                user_id=user_id,
                uid=uid,
                title=title,
                description=description,
                version=version,
                image=image,
                release_date=release_date,
            )
            self._session.add(mod)

        self._session.commit()
        self._session.refresh(mod)
        return mod.to_dict()

    def delete_module(self, user_id: int, uid: str) -> bool:
        mod = self.get_module(user_id, uid)
        if mod is None:
            return False
        self._session.execute(
            delete(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid == uid,
            )
        )
        self._session.delete(mod)
        self._session.commit()
        return True

    def reset_campaign_abilities(self, user_id: int) -> None:
        self._session.execute(
            delete(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid == "campaign",
            )
        )
        self._session.commit()

    def mark_module_exported(self, mod: ModModuleModel, exported_at: Any) -> None:
        mod.last_exported_at = exported_at
        self._session.commit()

    def get_existing_school_prefixes(
        self, user_id: int, module_uid: str, class_key: str
    ) -> set[str]:
        return set(
            self._session.scalars(
                select(UserAbilityModel.school_prefix).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.module_uid == module_uid,
                    UserAbilityModel.class_key == class_key,
                )
            ).all()
        )

    def get_max_ability_id(self, user_id: int) -> int:
        val = self._session.scalar(
            select(func.max(UserAbilityModel.ability_id)).where(UserAbilityModel.user_id == user_id)
        )
        return int(val or 900000)

    def list_custom_roots(
        self, user_id: int, module_uid: str, class_key: str
    ) -> list[UserAbilityModel]:
        return list(
            self._session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.module_uid == module_uid,
                    UserAbilityModel.class_key == class_key,
                    UserAbilityModel.shape == "root",
                    UserAbilityModel.is_custom.is_(True),
                )
            ).all()
        )

    def create_school_nodes(
        self, prereq_ability: UserAbilityModel, root_ability: UserAbilityModel
    ) -> dict[str, Any]:
        self._session.add(prereq_ability)
        self._session.add(root_ability)
        self._session.commit()
        self._session.refresh(root_ability)
        return root_ability.to_node_dict()

    def delete_custom_school(self, user_id: int, module_uid: str, school_prefix: str) -> bool:
        custom_root = self._session.scalars(
            select(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid == module_uid,
                UserAbilityModel.school_prefix == school_prefix,
                UserAbilityModel.shape == "root",
                UserAbilityModel.is_custom.is_(True),
            )
        ).first()
        if custom_root is None:
            return False

        self._session.execute(
            delete(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid == module_uid,
                UserAbilityModel.school_prefix == school_prefix,
            )
        )
        self._session.commit()
        return True

    def get_existing_upgrade_ids(self, user_id: int, parent_id: int) -> set[int]:
        return set(
            self._session.scalars(
                select(UserAbilityModel.ability_id).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.ability_id >= parent_id + 1,
                    UserAbilityModel.ability_id <= parent_id + 9,
                )
            ).all()
        )

    def create_ability_node(self, ability: UserAbilityModel) -> dict[str, Any]:
        self._session.add(ability)
        self._session.commit()
        self._session.refresh(ability)
        return ability.to_node_dict()

    def get_ability(
        self, user_id: int, module_uid: str, ability_id: int
    ) -> UserAbilityModel | None:
        return self._session.scalars(
            select(UserAbilityModel).where(
                UserAbilityModel.user_id == user_id,
                UserAbilityModel.module_uid == module_uid,
                UserAbilityModel.ability_id == ability_id,
            )
        ).first()

    def list_module_abilities(self, user_id: int, module_uid: str) -> list[UserAbilityModel]:
        return list(
            self._session.scalars(
                select(UserAbilityModel).where(
                    UserAbilityModel.user_id == user_id,
                    UserAbilityModel.module_uid == module_uid,
                )
            ).all()
        )

    def add_and_commit_ability(self, ability: UserAbilityModel) -> dict[str, Any]:
        self._session.add(ability)
        self._session.commit()
        self._session.refresh(ability)
        return ability.to_node_dict()

    def delete_ability_and_commit(self, ability: UserAbilityModel) -> None:
        self._session.delete(ability)
        self._session.commit()

    def commit(self) -> None:
        self._session.commit()

    def create_passive(
        self, user_id: int, module_uid: str, property_id: int, modifier: float, custom_label: str
    ) -> int:
        max_pid = self._session.scalar(
            select(func.max(UserPassiveModel.passive_id)).where(UserPassiveModel.user_id == user_id)
        )
        new_pid = max(int(max_pid or 900000) + 1, 900001)
        label = custom_label or f"MOD_PASSIVE_{new_pid}"
        row = UserPassiveModel(
            user_id=user_id,
            module_uid=module_uid,
            passive_id=new_pid,
            label=label,
            property_id=property_id,
            modifier=modifier,
        )
        self._session.add(row)
        self._session.commit()
        return new_pid

    def delete_passive(self, user_id: int, module_uid: str, passive_id: int) -> bool:
        row = self._session.scalars(
            select(UserPassiveModel).where(
                UserPassiveModel.user_id == user_id,
                UserPassiveModel.module_uid == module_uid,
                UserPassiveModel.passive_id == passive_id,
            )
        ).first()
        if row is None:
            return False
        self._session.delete(row)
        self._session.commit()
        return True

    def create_persistent(
        self,
        user_id: int,
        module_uid: str,
        shape_type: int,
        radius: float,
        param_2: float,
        custom_id: int,
    ) -> int:
        if custom_id > 0:
            exists = self._session.scalars(
                select(UserPersistentModel.id).where(
                    UserPersistentModel.user_id == user_id,
                    UserPersistentModel.module_uid == module_uid,
                    UserPersistentModel.persistent_id == custom_id,
                )
            ).first()
            if exists is not None:
                raise ValueError(f"Область с ID {custom_id} уже существует в этом модуле")
            new_aid = custom_id
        else:
            max_aid = self._session.scalar(
                select(func.max(UserPersistentModel.persistent_id)).where(
                    UserPersistentModel.user_id == user_id
                )
            )
            new_aid = max(int(max_aid or 900000) + 1, 900001)

        row = UserPersistentModel(
            user_id=user_id,
            module_uid=module_uid,
            persistent_id=new_aid,
            shape_type=shape_type,
            radius=radius,
            param_2=param_2,
        )
        self._session.add(row)
        self._session.commit()
        return new_aid

    def delete_persistent(self, user_id: int, module_uid: str, persistent_id: int) -> bool:
        row = self._session.scalars(
            select(UserPersistentModel).where(
                UserPersistentModel.user_id == user_id,
                UserPersistentModel.module_uid == module_uid,
                UserPersistentModel.persistent_id == persistent_id,
            )
        ).first()
        if row is None:
            return False
        self._session.delete(row)
        self._session.commit()
        return True
