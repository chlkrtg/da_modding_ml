"""ORM-модели SQLAlchemy для таблиц users и predictions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from infrastructure.db import Base

# JSONB для PostgreSQL с автоматическим fallback на обычный JSON (удобно для тестов на SQLite)
JsonType = JSON().with_variant(JSONB(), "postgresql")


class UserModel(Base):
    """Таблица пользователей."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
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


class UserAbilityModel(Base):
    """Персональное дерево способностей пользователя (клон abi_base + добавленные таланты)."""

    __tablename__ = "user_abilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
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
    upgraded_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    upgraded_stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    base_stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)

    def to_node_dict(self) -> dict[str, Any]:
        return {
            "id": self.ability_id,
            "db_id": self.id,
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
            "is_custom": self.is_custom,
        }
