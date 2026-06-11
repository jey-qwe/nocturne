from datetime import datetime, timezone, timedelta
import unittest
from core.datamodels import ContextCard, CardType
from services.katib import KatibMemoryManager


class TestNocturneCore(unittest.TestCase):
    def test_context_card_creation(self) -> None:
        # Test default values and UUID generation
        card = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#python", "#api"],
            content="Testing card initialization"
        )
        self.assertIsNotNone(card.id)
        self.assertEqual(len(card.id), 36)  # UUID string format length
        self.assertEqual(card.card_type, CardType.KNOWLEDGE)
        self.assertEqual(card.utility_score, 0.0)
        self.assertEqual(card.priority_weight, 1.0)
        self.assertEqual(card.is_frozen, False)
        # Verify aware datetimes (UTC timezone is not None)
        self.assertIsNotNone(card.created_at.tzinfo)
        self.assertIsNotNone(card.last_used_at.tzinfo)
        self.assertEqual(card.created_at.tzinfo, timezone.utc)

    def test_automatic_constraint_freezing(self) -> None:
        # CONSTRAINT cards must automatically have is_frozen = True
        card = ContextCard(
            card_type=CardType.CONSTRAINT,
            tags=["#deploy"],
            content="Do not deploy on Friday",
            is_frozen=False  # Explicitly set False to check validator override
        )
        self.assertEqual(card.is_frozen, True)

    def test_memory_manager_add_and_retrieve(self) -> None:
        manager = KatibMemoryManager()
        card = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#test"],
            content="Test memory content"
        )
        manager.add_card(card)
        active = manager.get_active_cards()
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].id, card.id)

    def test_memory_manager_apply_decay(self) -> None:
        manager = KatibMemoryManager()
        
        # 1. Normal card with weight 1.0
        card_normal = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#decay"],
            content="Normal decay card",
            priority_weight=1.0
        )
        # 2. Frozen card (CONSTRAINT) with weight 1.0
        card_frozen = ContextCard(
            card_type=CardType.CONSTRAINT,
            tags=["#frozen"],
            content="Frozen card",
            priority_weight=1.0
        )
        # 3. Card close to expiration (weight 0.2)
        card_expiring = ContextCard(
            card_type=CardType.ERROR,
            tags=["#expiring"],
            content="Close to expiration card",
            priority_weight=0.2
        )

        manager.add_card(card_normal)
        manager.add_card(card_frozen)
        manager.add_card(card_expiring)

        now = datetime.now(timezone.utc)
        
        # Apply decay of 0.15
        manager.apply_decay(current_time=now, decay_rate=0.15)

        # Expected priority_weight results:
        # - card_normal: 1.0 - 0.15 = 0.85 (>= 0.1, kept)
        # - card_frozen: 1.0 (frozen, kept, no decay)
        # - card_expiring: 0.2 - 0.15 = 0.05 (< 0.1, deleted)
        
        active_cards = manager.get_active_cards()
        active_ids = {c.id for c in active_cards}
        
        self.assertEqual(len(active_cards), 2)
        self.assertIn(card_normal.id, active_ids)
        self.assertIn(card_frozen.id, active_ids)
        self.assertNotIn(card_expiring.id, active_ids)

        # Retrieve normal card to check exact weight decay
        updated_normal = next(c for c in active_cards if c.id == card_normal.id)
        self.assertAlmostEqual(updated_normal.priority_weight, 0.85)

        # Retrieve frozen card to check it didn't decay
        updated_frozen = next(c for c in active_cards if c.id == card_frozen.id)
        self.assertEqual(updated_frozen.priority_weight, 1.0)


if __name__ == "__main__":
    unittest.main()
