"""Реализация репозиториев пользователей и предсказаний на SQLAlchemy."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from domain.ability_tree import schedule_user_abilities_seed
from domain.prediction import Prediction
from domain.user import User
from infrastructure.models import PredictionModel, UserModel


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
