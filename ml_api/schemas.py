"""Pydantic-схемы запросов и ответов для FastAPI ML API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AbilityPredictRequest(BaseModel):
    """Входные параметры способности для оценки ML-моделями."""

    label: str = Field(default="CUSTOM_ABILITY", description="Техническое имя способности")
    description: str = Field(default="", description="Описание способности")
    mode: str = Field(
        default="refactor", description="Режим работы диалога (refactor, lore, balance)"
    )
    history: list[dict[str, str]] = Field(
        default_factory=list, description="История последних реплик чата"
    )
    type_category: int = Field(default=2, ge=0, le=15)
    type_use: int = Field(default=1, ge=0, le=5)
    cost: float = Field(default=20.0, ge=0.0, le=500.0)
    cooldown: float = Field(default=15.0, ge=0.0, le=600.0)
    target_type: int = Field(default=4, ge=0, le=20)
    target_range: int = Field(default=5, ge=0, le=50)
    aoe_primary: int = Field(default=0, ge=0)
    damage_mult: float = Field(default=1.5, ge=0.0, le=50.0)
    hit_count: float = Field(default=0.0, ge=0.0, le=50.0)
    duration: float = Field(default=0.0, ge=0.0, le=300.0)
    float_4: float = Field(default=0.0, ge=0.0, le=300.0)
    modifier_pct: float = Field(default=0.0, ge=-100.0, le=500.0)
    tlk_template: str = Field(default="")
    element_type: int = Field(default=0, ge=0, le=10)
    active_effects: int = Field(default=1, ge=0, le=10)
    active_passives: int = Field(default=0, ge=0, le=10)


class PrototypeItem(BaseModel):
    """Найденный прототип способности из игровой базы DA2."""

    id: int
    label: str
    name: str = ""
    icon: str
    type_category: int
    type_use: int
    cost: float
    cooldown: float
    damage_mult: float
    element_type: int
    script: str
    similarity: float


class AbilityPredictResponse(BaseModel):
    """Результат гибридного анализа: ответ LLM + аудит классических ML-моделей."""

    suggested_label: str
    tlk_prefix: str
    lore_score: float
    is_lore_friendly: bool
    balance_verdict: str
    balance_confidence: float
    prototypes: list[PrototypeItem]
    llm_reply: str = ""
    llm_fields: dict[str, Any] = Field(default_factory=dict)
    is_ability_analysis: bool = True


class HealthResponse(BaseModel):
    """Статус работоспособности сервиса и подключённой LLM."""

    status: str
    models_loaded: bool
    llm_online: bool = False
    llm_model: str = ""


class ModelInfoResponse(BaseModel):
    """Информация о загруженных ML-моделях."""

    service: str
    version: str
    models: dict[str, str]
    dataset_size: int
    metrics: dict[str, Any] = Field(default_factory=dict)
