"""FastAPI-приложение для ML-сервиса Dragon Age Modding ML Suite."""

from __future__ import annotations

import logging
import os
import urllib.request
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException

from domain.ports import AbilityPredictorProtocol
from ml_api.schemas import (
    AbilityPredictRequest,
    AbilityPredictResponse,
    HealthResponse,
    ModelInfoResponse,
)
from services.ml_service import MLService

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

MODELS_DIR = Path(os.getenv("MODELS_DIR", "ml_api/models"))
_ml_service = MLService(models_dir=MODELS_DIR)


def get_ml_service() -> AbilityPredictorProtocol:
    """Dependency Injection провайдер для ML-сервиса."""
    return _ml_service


MLServiceDep = Annotated[AbilityPredictorProtocol, Depends(get_ml_service)]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Загружает модели при старте сервера."""
    if (MODELS_DIR / "prototype_finder.joblib").exists():
        _ml_service.load_models()
    else:
        logger.error("Файлы моделей не найдены в %s", MODELS_DIR)
    yield


app = FastAPI(
    title="Dragon Age Modding ML API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse)
def health_check(service: MLServiceDep) -> HealthResponse:
    """Проверка работоспособности локального ML и LLM-сервера."""
    llm_url = os.getenv("LLM_API_URL", "").strip().rstrip("/")
    llm_model = os.getenv("LLM_MODEL_NAME", "archivist-da2").strip()
    llm_online = False
    if llm_url:
        try:
            with urllib.request.urlopen(f"{llm_url}/api/tags", timeout=1.2) as resp:
                llm_online = resp.status == 200
        except Exception:
            llm_online = False

    return HealthResponse(
        status="ok",
        models_loaded=service.is_loaded,
        llm_online=llm_online,
        llm_model=llm_model if llm_online else "",
    )


@app.get("/model-info", response_model=ModelInfoResponse)
def model_info(service: MLServiceDep) -> ModelInfoResponse:
    """Информация о загруженных моделях и датасете."""
    if not service.is_loaded:
        raise HTTPException(status_code=503, detail="ML-модели не загружены")
    info = service.get_model_info()
    return ModelInfoResponse(**info)


@app.post("/predict", response_model=AbilityPredictResponse)
def predict(
    request: AbilityPredictRequest,
    service: MLServiceDep,
) -> AbilityPredictResponse:
    """Предсказание прототипов, префикса, лорности и баланса."""
    if not service.is_loaded:
        raise HTTPException(status_code=503, detail="ML-модели не загружены")
    try:
        result = service.predict(request.model_dump())
        return AbilityPredictResponse(**result)
    except Exception as exc:
        logger.error("Ошибка при выполнении предсказания: %s", exc)
        raise HTTPException(status_code=500, detail="Внутренняя ошибка ML-сервиса") from exc
