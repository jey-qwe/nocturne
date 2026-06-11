from __future__ import annotations

import abc
import copy
import dataclasses
from dataclasses import dataclass, field
import datetime
from enum import Enum
import json
import math
import random
import uuid
from typing import Any, Dict, List, Optional, Union


class CardType(str, Enum):
    ERROR = "error"
    PREFERENCE = "preference"
    KNOWLEDGE = "knowledge"
    CONSTRAINT = "constraint"
    META = "meta"
    ENGRAM = "engram"


class Certainty(str, Enum):
    FACT = "fact"
    HYPOTHESIS = "hypothesis"
    OBSERVATION = "observation"


@dataclass(slots=True)
class ExecutionMetadata:
    """Параметрический слепок таска для фиксации параметров в памяти Katib."""
    task_id: str
    input_tokens: int
    output_tokens: int
    model_temperature: float
    active_constraints_count: int
    parameters_payload_kb: float
    timestamp: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["timestamp"] = self.timestamp.isoformat()
        return d


@dataclass(slots=True)
class ContextCard:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    card_type: CardType = field(default=CardType.KNOWLEDGE)
    origin_project: Optional[str] = None
    priority_weight: float = 0.0
    domain_tags: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
    ttl: Optional[float] = None  
    initial_ttl: Optional[float] = None  
    created_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    last_accessed_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    certainty: Certainty = field(default=Certainty.OBSERVATION)
    decay_speed: Optional[float] = None
    linked_cards: List[str] = field(default_factory=list)
    utility_score: float = 0.0
    shield_status: Optional[str] = None  
    storage_tier: str = field(default="hot")  
    failure_count: int = 0
    cause: Optional[str] = None
    manual_note: Optional[str] = None
    impact: float = 0.0  
    is_transient: bool = False  
    history_executions: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if isinstance(self.card_type, str):
            self.card_type = CardType(self.card_type)
        if isinstance(self.certainty, str):
            self.certainty = Certainty(self.certainty)

        if self.decay_speed is None:
            if self.certainty == Certainty.FACT:
                self.decay_speed = 0.2
            elif self.certainty == Certainty.HYPOTHESIS:
                self.decay_speed = 3.0
            else:
                self.decay_speed = 1.0

        if self.card_type == CardType.CONSTRAINT:
            self.shield_status = "frozen"

        if self.ttl is not None and self.initial_ttl is None:
            self.initial_ttl = self.ttl

        self.domain_tags = [str(t) for t in self.domain_tags]
        self.linked_cards = [str(l) for l in self.linked_cards]

    def is_expired(self) -> bool:
        if self.shield_status == "frozen":
            return False
        if self.ttl is None:
            return False
        expire_at = self.created_at + datetime.timedelta(seconds=self.ttl)
        return datetime.datetime.now(datetime.timezone.utc) > expire_at

    def register_occurrence(self) -> None:
        self.failure_count += 1
        self.priority_weight += math.log(1 + self.failure_count)
        if self.card_type == CardType.ERROR and self.failure_count >= 3:
            self.certainty = Certainty.FACT
            self.decay_speed = 0.2
            self.shield_status = "frozen"

    def log_execution(self, meta: ExecutionMetadata) -> None:
        self.history_executions.append(meta.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["card_type"] = self.card_type.value
        d["certainty"] = self.certainty.value
        d["created_at"] = self.created_at.isoformat()
        d["last_accessed_at"] = self.last_accessed_at.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ContextCard":
        fields = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in d.items() if k in fields}
        if "created_at" in kwargs and isinstance(kwargs["created_at"], str):
            kwargs["created_at"] = datetime.datetime.fromisoformat(kwargs["created_at"])
        if "last_accessed_at" in kwargs and isinstance(kwargs["last_accessed_at"], str):
            kwargs["last_accessed_at"] = datetime.datetime.fromisoformat(kwargs["last_accessed_at"])
        return cls(**kwargs)

    def calculate_impact(
        self,
        expected_outcome: Optional[str] = None,
        actual_outcome: Optional[str] = None,
        confidence: float = 1.0,
    ) -> None:
        if expected_outcome is None or actual_outcome is None or expected_outcome == actual_outcome:
            return
        confidence = max(0.0, min(1.0, confidence))
        self.impact = 1.0 - confidence

    def decay_factor(self) -> float:
        """
        Расчет линейного угасания карточки.
        """
        if self.shield_status == "frozen" or self.card_type == CardType.CONSTRAINT:
            return 1.0
        if self.ttl is None or self.ttl == 0.0:
            return 1.0

        now = datetime.datetime.now(datetime.timezone.utc)
        elapsed = (now - self.last_accessed_at).total_seconds()

        decay_spd = self.decay_speed if self.decay_speed is not None else 1.0
        factor = 1.0 - (elapsed / self.ttl) * decay_spd
        if factor <= 0.0:
            return 0.0
        return factor


class KatibMemory:
    def __init__(self) -> None:
        self.registry: Dict[str, ContextCard] = {}
        self._cards = self.registry

    def add_card(self, card: ContextCard) -> None:
        self.registry[card.id] = card

    def create_card(self, **kwargs) -> ContextCard:
        c = ContextCard(**kwargs)
        self.add_card(c)
        return self.get_card(c.id)

    def get_card(self, card_id: Union[str, uuid.UUID]) -> Optional[ContextCard]:
        card_id_str = str(card_id)
        if card_id_str not in self.registry:
            return None
        card = self.registry[card_id_str]
        card.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
        return copy.deepcopy(card)

    def get_cards_by_tags(self, tags: List[str], active_only: bool = True) -> List[ContextCard]:
        tags_set = {t.lower() for t in tags}
        results = []
        for c in self.registry.values():
            c_tags = {t.lower() for t in c.domain_tags}
            if tags_set.intersection(c_tags):
                if active_only and (c.storage_tier == "cold" or c.is_expired() or c.decay_factor() == 0.0):
                    continue
                c.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
                results.append(copy.deepcopy(c))
        return results

    def filter_by_card_type(self, card_type: Union[str, CardType]) -> List[ContextCard]:
        target = CardType(card_type) if isinstance(card_type, str) else card_type
        results = []
        for c in self.registry.values():
            if c.card_type == target:
                c.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
                results.append(copy.deepcopy(c))
        return results

    def get_hot_cards(self) -> List[ContextCard]:
        results = []
        for c in self.registry.values():
            if c.storage_tier == "hot" and not c.is_expired():
                c.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
                results.append(copy.deepcopy(c))
        return results

    def register_occurrence(self, card_id: Union[str, uuid.UUID]) -> bool:
        card_id_str = str(card_id)
        if card_id_str not in self.registry:
            return False
        card = self.registry[card_id_str]
        card.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
        card.register_occurrence()
        return True

    def log_task_parameters(self, card_id: str, meta: ExecutionMetadata) -> bool:
        if card_id not in self.registry:
            return False
        card = self.registry[card_id]
        card.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
        card.log_execution(meta)
        return True

    def update_card(self, card_id: Union[str, uuid.UUID], **kwargs) -> bool:
        card_id_str = str(card_id)
        if card_id_str not in self.registry:
            return False
        
        c = self.registry[card_id_str]
        c.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
        
        updatable = {
            "card_type", "utility_score", "shield_status", "storage_tier", "priority_weight",
            "domain_tags", "linked_cards", "cause", "ttl", "origin_project",
            "certainty", "embedding", "is_transient", "impact", "manual_note", "decay_speed"
        }

        for k, v in kwargs.items():
            if k in updatable:
                if k == "card_type" and isinstance(v, str): v = CardType(v)
                if k == "certainty" and isinstance(v, str): v = Certainty(v)
                setattr(c, k, v)

        if "certainty" in kwargs and "decay_speed" not in kwargs:
            if c.certainty == Certainty.FACT:
                c.decay_speed = 0.2
            elif c.certainty == Certainty.HYPOTHESIS:
                c.decay_speed = 3.0
            else:
                c.decay_speed = 1.0

        if c.card_type == CardType.CONSTRAINT:
            c.shield_status = "frozen"
        return True

    def demote_expired_to_cold(self) -> int:
        demoted = 0
        for c in self.registry.values():
            if c.card_type != CardType.CONSTRAINT:
                if c.decay_factor() == 0.0 and c.storage_tier != "cold":
                    c.storage_tier = "cold"
                    demoted += 1
            elif c.is_expired() and c.storage_tier != "cold":
                c.storage_tier = "cold"
                demoted += 1
        return demoted

    def list_cards(self) -> List[ContextCard]:
        results = []
        for c in self.registry.values():
            c.last_accessed_at = datetime.datetime.now(datetime.timezone.utc)
            results.append(copy.deepcopy(c))
        return results

    def __len__(self) -> int:
        return len(self.registry)

    def load_from_json(self, filepath: str) -> int:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON must be a list.")
        loaded_count = 0
        for item in data:
            card = ContextCard.from_dict(item)
            self.add_card(card)
            loaded_count += 1
        return loaded_count


class EmbeddingProvider(abc.ABC):
    def __init__(self) -> None:
        self._cache: Dict[str, List[float]] = {}

    def embed(self, texts: List[str]) -> List[List[float]]:
        results: List[Optional[List[float]]] = [None] * len(texts)
        texts_to_embed = []
        indices_to_embed = []

        for i, text in enumerate(texts):
            if text in self._cache:
                results[i] = self._cache[text]
            else:
                texts_to_embed.append(text)
                indices_to_embed.append(i)

        if texts_to_embed:
            new_embeddings = self._compute_embeddings(texts_to_embed)
            for idx, text, emb in zip(indices_to_embed, texts_to_embed, new_embeddings):
                results[idx] = emb
                self._cache[text] = emb

        return [res for res in results if res is not None]

    @abc.abstractmethod
    def _compute_embeddings(self, texts: List[str]) -> List[List[float]]:
        pass


class RandomEmbeddingProvider(EmbeddingProvider):
    def __init__(self, dimension: int = 384) -> None:
        super().__init__()
        self.dimension = dimension

    def _compute_embeddings(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        for _ in texts:
            vec = [random.gauss(0, 1) for _ in range(self.dimension)]
            norm = math.sqrt(sum(v * v for v in vec))
            if norm > 0:
                vec = [v / norm for v in vec]
            embeddings.append(vec)
        return embeddings


class QdrantAdapter:
    def __init__(self, provider: EmbeddingProvider, collection_name: str, url: str = "http://localhost:6333", api_key: Optional[str] = None) -> None:
        self.provider = provider
        self.collection_name = collection_name
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.http import models as qmodels
            self.qmodels = qmodels
            self.client = QdrantClient(url=url, api_key=api_key)
        except ImportError:
            raise ImportError("Please install qdrant-client")

    def _get_text_to_embed(self, card: ContextCard) -> str:
        parts = []
        if card.cause: parts.append(card.cause)
        if card.domain_tags: parts.extend(card.domain_tags)
        parts.append(card.card_type.value)
        return " ".join(parts)

    def add_card(self, card: ContextCard) -> None:
        text_to_embed = self._get_text_to_embed(card)
        embeddings = self.provider.embed([text_to_embed])
        if embeddings and embeddings[0] is not None:
            card.embedding = embeddings[0]
        payload = card.to_dict()
        self.client.upsert(
            collection_name=self.collection_name,
            points=[self.qmodels.PointStruct(id=card.id, vector=card.embedding or [], payload=payload)]
        )

    def search_by_embedding(self, collection_name: str, embedding: List[float], limit: int = 5) -> List[Any]:
        return self.client.search(
            collection_name=collection_name,
            query_vector=embedding,
            limit=limit
        )


class KatibReflector:
    def __init__(self, memory: KatibMemory) -> None:
        self.memory = memory

    def reflect(self) -> Dict:
        return {"status": "MVP Active", "total_cards": len(self.memory)}


__all__ = [
    "ContextCard",
    "CardType",
    "Certainty",
    "ExecutionMetadata",
    "KatibMemory",
    "EmbeddingProvider",
    "RandomEmbeddingProvider",
    "QdrantAdapter",
    "KatibReflector",
]
