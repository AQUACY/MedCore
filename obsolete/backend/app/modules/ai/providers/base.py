from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.shared.models.user import User


@dataclass
class AIContext:
    """Normalized context blob passed into the AI gateway."""

    module: str
    context_id: str | None
    title: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    sources: list[dict[str, str]] = field(default_factory=list)


class ContextProvider(ABC):
    """Base interface for module-specific AI context providers."""

    module: str

    @abstractmethod
    def build(
        self,
        db: Session,
        user: User | None,
        context_id: str | int | None,
        *,
        include_similar: bool = False,
    ) -> AIContext:
        raise NotImplementedError

    def can_access(self, db: Session, user: User | None, context_id: str | int | None) -> bool:
        return True
