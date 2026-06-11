from datetime import datetime
from typing import Dict, List
from core.datamodels import ContextCard


class KatibMemoryManager:
    def __init__(self) -> None:
        self.cards: Dict[str, ContextCard] = {}

    def add_card(self, card: ContextCard) -> None:
        self.cards[card.id] = card

    def get_active_cards(self) -> List[ContextCard]:
        return list(self.cards.values())

    def apply_decay(self, current_time: datetime, decay_rate: float) -> None:
        expired_ids = []
        for card_id, card in self.cards.items():
            if not card.is_frozen:
                card.priority_weight -= decay_rate
                if card.priority_weight < 0.1:
                    expired_ids.append(card_id)

        for card_id in expired_ids:
            del self.cards[card_id]
