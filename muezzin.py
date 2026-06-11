from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

# Импортируем всё необходимое из katib
from katib import (
    ContextCard,
    CardType,
    Certainty,
    KatibMemory,
    ExecutionMetadata,
    EmbeddingProvider,
    RandomEmbeddingProvider,
    QdrantAdapter,
    KatibReflector,
)

logger = logging.getLogger("Nocturne.Muezzin")


class MuezzinEngine:
    def __init__(self, memory: KatibMemory, k_base: int = 10):
        self.memory = memory
        self.k_base = k_base

    def calculate_card_budget(self, card: ContextCard, relevance_score: float) -> int:
        # Убери проверку if card.ttl == 0. Используй decay_factor() == 0.0
        if card.decay_factor() == 0.0:
            return 0
        
        k = self.k_base * 2 if card.is_transient else self.k_base
        w = card.priority_weight
        r = relevance_score
        
        cause_len = len(card.cause) if card.cause else 0
        note_len = len(card.manual_note) if card.manual_note else 0
        denom = math.log(1 + cause_len + note_len)
        c = 1.0 / denom if denom > 0.0 else 1.0
        
        if card.shield_status in ("frozen", "frozen_with_manual_note") or card.card_type == CardType.CONSTRAINT:
            multiplier = 1.5
        else:
            multiplier = card.decay_factor()
            
        return math.ceil(k * w * r * c * multiplier)

    def select_context_pool(
        self, 
        query_tags: List[str], 
        embeddings_scores: Dict[str, float], 
        context_window_total: int
    ) -> List[Dict[str, Any]]:
        target_limit = int(context_window_total * 0.20)
        # Вызываем get_cards_by_tags без match_all
        candidates = self.memory.get_cards_by_tags(query_tags, active_only=False)
        
        scored_candidates = []
        for card in candidates:
            r = embeddings_scores.get(card.id, 0.0)
            if r < 0.2:  
                continue
                
            b_score = self.calculate_card_budget(card, r)
            if b_score > 0:
                scored_candidates.append((card, b_score))
        
        scored_candidates.sort(key=lambda x: x[1], reverse=True)
        
        inject_pool = []
        current_context_accum = 0
        
        for card, b_score in scored_candidates:
            if current_context_accum + b_score <= target_limit:
                inject_pool.append({
                    "card": card,
                    "allocated_budget": b_score,
                    "relevance": embeddings_scores[card.id]
                })
                current_context_accum += b_score
                
        return inject_pool


@dataclass(slots=True)
class HyperKey:
    """
    MVP-представление гипер-ключа от Mahoraga.
    Объединяет текущие фокус-теги (CSA) и латентный исторический контекст (HCA).
    """
    csa_tags: Set[str] = field(default_factory=set)  # Прямые теги таска (#python, #api)
    hca_tags: Set[str] = field(default_factory=set)  # Скрытые/смежные теги из истории
    project_origin: Optional[str] = None
    
    @classmethod
    def from_task(cls, current_tags: List[str], history_tags: List[str] = None, project: str = None) -> HyperKey:
        return cls(
            csa_tags={t.strip().lower() for t in current_tags},
            hca_tags={t.strip().lower() for t in (history_tags or [])},
            project_origin=project
        )


class MuezzinIntuition:
    def __init__(self, memory: KatibMemory, qdrant_adapter: Optional[QdrantAdapter] = None):
        self.memory = memory
        self.qdrant = qdrant_adapter
        # Внутренний движок Katib для расчета лимитов памяти (Engram 80/20)
        self.engine = MuezzinEngine(memory=self.memory, k_base=10)

    def _fast_hdc_lookup(self, key: HyperKey) -> List[Tuple[ContextCard, float]]:
        """
        Упрощенный HDC поиск.
        Вместо ручного перебора всех карточек использует прямой запрос к памяти get_cards_by_tags.
        Рассчитывает скор на основе CSA/HCA пересечения.
        """
        # Прямой запрос к памяти по csa_tags
        candidates = self.memory.get_cards_by_tags(list(key.csa_tags))
        
        # Также достаем constraint-карточки отдельно, чтобы они всегда попадали в пул
        constraints = self.memory.filter_by_card_type(CardType.CONSTRAINT)
        
        # Объединяем, убирая дубликаты
        candidate_map = {c.id: c for c in candidates}
        for c in constraints:
            candidate_map[c.id] = c
            
        scored_candidates: List[Tuple[ContextCard, float]] = []

        for card in candidate_map.values():
            card_tags_set = {t.lower() for t in card.domain_tags}
            
            # 1. CSA (текущие теги)
            csa_intersection = key.csa_tags.intersection(card_tags_set)
            csa_score = len(csa_intersection) * 1.5
            
            # 2. HCA (латентные/исторические связи)
            hca_intersection = key.hca_tags.intersection(card_tags_set)
            hca_score = len(hca_intersection) * 0.5
            
            # Бонус за совпадение проекта
            project_bonus = 1.0 if key.project_origin and card.origin_project == key.project_origin else 0.0
            
            total_relevance = csa_score + hca_score + project_bonus
            
            # Constraint карточки всегда должны иметь минимальный вес в пуле
            if card.card_type == CardType.CONSTRAINT:
                total_relevance = max(total_relevance, 1.0)
                
            if total_relevance > 0.0 or card.card_type == CardType.CONSTRAINT:
                # Нормализация
                normalized_score = min(1.0, 0.2 + (total_relevance / 10.0))
                scored_candidates.append((card, normalized_score))
                    
        return scored_candidates

    def _deep_graph_expansion(self, base_cards: List[ContextCard]) -> List[ContextCard]:
        expanded_cards = list(base_cards)
        seen_ids = {c.id for c in base_cards}
        
        for card in base_cards:
            for linked_id in card.linked_cards:
                if linked_id not in seen_ids:
                    linked_card = self.memory.get_card(linked_id)
                    if linked_card:
                        expanded_cards.append(linked_card)
                        seen_ids.add(linked_id)
        return expanded_cards

    def perceive(
        self, 
        hyper_key: HyperKey, 
        context_window_total: int = 8192, 
        stuck: bool = False
    ) -> List[Dict[str, Any]]:
        scored_pool = self._fast_hdc_lookup(hyper_key)
        
        if stuck or not scored_pool:
            logger.info("Muezzin triggered 'Stuck' mode. Engaging heavy analytics...")
            
            if self.qdrant:
                query_text = " ".join(list(hyper_key.csa_tags))
                try:
                    # Вычисление эмбеддинга
                    embedding = []
                    if hasattr(self.qdrant, "provider") and self.qdrant.provider:
                        query_embeddings = self.qdrant.provider.embed([query_text])
                        if query_embeddings:
                            embedding = query_embeddings[0]
                    
                    if not embedding:
                        embedding = [0.1] * getattr(self.qdrant.provider, "dimension", 384)
                        
                    # Используем search_by_embedding
                    search_results = self.qdrant.search_by_embedding(
                        collection_name=self.qdrant.collection_name,
                        embedding=embedding,
                        limit=5
                    )
                    for hit in search_results:
                        card = ContextCard.from_dict(hit.payload)
                        if not any(c.id == card.id for c, _ in scored_pool):
                            scored_pool.append((card, hit.score))
                except Exception as e:
                    logger.error(f"Qdrant lookup failed during stuck state: {e}")

            existing_scores = {c.id: score for c, score in scored_pool}
            base_cards = [c for c, _ in scored_pool]
            expanded_pool = self._deep_graph_expansion(base_cards)
            
            scored_pool = []
            for card in expanded_pool:
                score = existing_scores.get(card.id, 0.4)
                scored_pool.append((card, score))

        embeddings_scores = {card.id: score for card, score in scored_pool}
        query_tags_list = list(hyper_key.csa_tags)
        
        final_context_pool = self.engine.select_context_pool(
            query_tags=query_tags_list,
            embeddings_scores=embeddings_scores,
            context_window_total=context_window_total
        )
        
        return final_context_pool


if __name__ == "__main__":
    # Инициализируем чистую память
    mem = KatibMemory()
    
    # Создаем тестовую жесткую карточку-барьер (Constraint)
    mem.create_card(
        card_type=CardType.CONSTRAINT,
        domain_tags=["python", "asyncio"],
        cause="Do not block thread loop with synchronous time.sleep!",
        priority_weight=2.0,
        storage_tier="hot"
    )
    
    # Инициализируем Муэдзина
    muezzin = MuezzinIntuition(memory=mem)
    
    # Симулируем таск от Antigravity IDE 2.0 (Пишем асинхронный код на Python)
    hk = HyperKey.from_task(current_tags=["python", "asyncio"], project="Trinity")
    
    # Смотрим предчувствие Муэдзина в стандартном режиме O(1)
    context_pool = muezzin.perceive(hyper_key=hk, context_window_total=4000, stuck=False)
    
    print(f"[Muezzin v0.3] Найдено карт в пуле: {len(context_pool)}")
    for item in context_pool:
        print(f" -> Card ID: {item['card'].id} | Allocated Budget: {item['allocated_budget']} tokens")
