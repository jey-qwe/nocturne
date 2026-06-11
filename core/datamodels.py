from datetime import datetime, timezone
from enum import Enum
from typing import List
import uuid
from pydantic import BaseModel, Field, model_validator


class CardType(str, Enum):
    ERROR = "ERROR"
    CONSTRAINT = "CONSTRAINT"
    KNOWLEDGE = "KNOWLEDGE"


class ContextCard(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    card_type: CardType
    tags: List[str] = Field(default_factory=list)
    content: str
    utility_score: float = 0.0
    priority_weight: float = 1.0
    impact: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_used_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_frozen: bool = False

    @model_validator(mode="after")
    def enforce_frozen_constraint(self) -> "ContextCard":
        if self.card_type == CardType.CONSTRAINT:
            self.is_frozen = True
        return self
