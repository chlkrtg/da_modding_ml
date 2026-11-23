"""Доменная модель пользователя."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class User:
    """Пользователь системы."""

    username: str
    hashed_password: str
    id: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)

    def is_authenticated(self) -> bool:
        return True

    def is_active(self) -> bool:
        return True

    def is_anonymous(self) -> bool:
        return False

    def get_id(self) -> str:
        return str(self.id)
