"""ORM-модели SQLAlchemy для таблиц БД (PostgreSQL + JSONB)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from infrastructure.db import Base

# JSONB для PostgreSQL с автоматическим fallback на обычный JSON (для тестов на SQLite)
JsonType = JSON().with_variant(JSONB(), "postgresql")


class UserModel(Base):
    """Таблица пользователей."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    predictions: Mapped[list[PredictionModel]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    modules: Mapped[list[ModModuleModel]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    characters: Mapped[list[CharacterModel]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class PredictionModel(Base):
    """Таблица истории предсказаний ML-моделей."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    input_data: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    prediction: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[UserModel] = relationship(back_populates="predictions")


class ModModuleModel(Base):
    """Пользовательский модуль / аддон (метаданные из manifest.xml)."""

    __tablename__ = "mod_modules"
    __table_args__ = (UniqueConstraint("user_id", "uid", name="uq_user_module_uid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uid: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    image: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    release_date: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    last_exported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[UserModel] = relationship(back_populates="modules")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "uid": self.uid,
            "title": self.title,
            "description": self.description,
            "version": self.version,
            "image": self.image,
            "release_date": self.release_date,
            "last_exported_at": (
                self.last_exported_at.astimezone().strftime("%d.%m.%Y %H:%M")
                if self.last_exported_at
                else ""
            ),
        }


class UserAbilityModel(Base):
    """Способности дерева пользователя по модулям (базовая кампания в abi_base не меняется)."""

    __tablename__ = "user_abilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    module_uid: Mapped[str] = mapped_column(
        String(128),
        default="campaign",
        nullable=False,
        index=True,
    )
    ability_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    class_key: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    school_prefix: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    prereq_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prereq_investment: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    shape: Mapped[str] = mapped_column(String(24), nullable=False)
    is_upgrade: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    type_use: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    icon: Mapped[str] = mapped_column(String(128), nullable=False)
    x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    req_1: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    req_2: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cooldown: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    float_1: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    float_2: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    upgraded_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    upgraded_stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    base_stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    raw_fields: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)

    def to_node_dict(self) -> dict[str, Any]:
        return {
            "id": self.ability_id,
            "db_id": self.id,
            "module_uid": self.module_uid,
            "school_prefix": self.school_prefix,
            "label": self.label,
            "name": self.name,
            "description": self.description,
            "prereq_level": self.prereq_level,
            "prereq_investment": self.prereq_investment,
            "shape": self.shape,
            "is_upgrade": self.is_upgrade,
            "type_use": self.type_use,
            "icon": self.icon,
            "x": self.x,
            "y": self.y,
            "req_1": self.req_1,
            "req_2": self.req_2,
            "cost": self.cost,
            "cooldown": self.cooldown,
            "float_1": self.float_1,
            "float_2": self.float_2,
            "upgraded_description": self.upgraded_description,
            "upgraded_stats": self.upgraded_stats or {},
            "base_stats": self.base_stats or {},
            "raw_fields": self.raw_fields or {},
            "is_custom": self.is_custom,
            "is_deleted": self.is_deleted,
            "in_module_db": self.module_uid != "campaign",
        }


class UserPassiveModel(Base):
    """Пользовательские пассивные эффекты (passive_abilities.gda) по модулям."""

    __tablename__ = "user_passives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    module_uid: Mapped[str] = mapped_column(
        String(128),
        default="campaign",
        nullable=False,
        index=True,
    )
    passive_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    property_id: Mapped[int] = mapped_column(Integer, nullable=False)
    modifier: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.passive_id,
            "db_id": self.id,
            "module_uid": self.module_uid,
            "label": self.label,
            "property": self.property_id,
            "modifier": self.modifier,
            "is_custom": True,
        }


class EquipmentItemModel(Base):
    """База снаряжения DA2 (загружается из .xml + пользовательские предметы)."""

    __tablename__ = "equipment_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    item_tag: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slot: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    item_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    class_restriction: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    level_req: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    icon: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    raw_fields: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "item_tag": self.item_tag,
            "name": self.name,
            "slot": self.slot,
            "item_type": self.item_type,
            "class_restriction": self.class_restriction,
            "level_req": self.level_req,
            "icon": self.icon,
            "description": self.description,
            "stats": self.stats or {},
            "raw_fields": self.raw_fields or {},
        }


class CharacterModel(Base):
    """Персонажи пользователя в Профиле (созданные вручную или импортированные из сейва DA2)."""

    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    class_key: Mapped[str] = mapped_column(String(16), default="mage", nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    learned_abilities: Mapped[list[int]] = mapped_column(JsonType, default=list, nullable=False)
    equipped_items: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    source_save: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[UserModel] = relationship(back_populates="characters")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "class_key": self.class_key,
            "level": self.level,
            "attributes": self.attributes or {},
            "learned_abilities": self.learned_abilities or [],
            "equipped_items": self.equipped_items or {},
            "source_save": self.source_save,
        }


class UserPersistentModel(Base):
    """Пользовательские области действия (persistent.gda) по модулям."""

    __tablename__ = "user_persistent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    module_uid: Mapped[str] = mapped_column(
        String(128),
        default="campaign",
        nullable=False,
        index=True,
    )
    persistent_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    shape_type: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    radius: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    param_2: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.persistent_id,
            "db_id": self.id,
            "module_uid": self.module_uid,
            "shape_type": self.shape_type,
            "radius": self.radius,
            "param_2": self.param_2,
            "is_custom": True,
        }
