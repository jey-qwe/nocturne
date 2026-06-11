import math
from typing import List, Set
from core.datamodels import ContextCard


class MuezzinEngine:
    def __init__(self, k_base: int, csa_multiplier: float, hca_multiplier: float) -> None:
        self.k_base = k_base
        self.csa_multiplier = csa_multiplier
        self.hca_multiplier = hca_multiplier
        self.history_tags: Set[str] = set()

    def filter_context(
        self, cards: List[ContextCard], current_tags: List[str], max_tokens: int = 8000
    ) -> List[ContextCard]:
        current_tags_set = {t.strip().lower() for t in current_tags}
        
        scored_cards = []
        for card in cards:
            card_tags_set = {t.strip().lower() for t in card.tags}
            
            # CSA: Intersection with current tags
            csa_intersection = card_tags_set.intersection(current_tags_set)
            csa_score = len(csa_intersection) * self.csa_multiplier
            
            # HCA: Intersection with historical tags
            hca_intersection = card_tags_set.intersection(self.history_tags)
            hca_score = len(hca_intersection) * self.hca_multiplier
            
            # Logarithmic content length penalty
            content_len = len(card.content)
            penalty = math.log(math.e + content_len)
            
            # Calculate final relevance score
            relevance = (csa_score + hca_score) * card.priority_weight
            score = relevance / penalty
            
            # Estimate card size in tokens (4 characters per token average)
            estimated_tokens = max(1, content_len // 4)
            
            scored_cards.append((card, score, estimated_tokens))

        # Sort by score descending
        scored_cards.sort(key=lambda x: x[1], reverse=True)

        # Allocate 20% of max_tokens for context memory
        budget_limit = int(max_tokens * 0.20)
        
        result = []
        current_tokens = 0
        
        for card, _, tokens in scored_cards:
            if current_tokens + tokens <= budget_limit:
                result.append(card)
                current_tokens += tokens

        # Update rolling history of tags
        self.history_tags.update(current_tags_set)
        
        return result
