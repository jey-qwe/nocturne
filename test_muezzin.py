import unittest
from unittest.mock import MagicMock
from katib import ContextCard, CardType, KatibMemory
from muezzin import HyperKey, MuezzinIntuition


class TestHyperKey(unittest.TestCase):
    def test_from_task(self):
        hk = HyperKey.from_task(
            current_tags=["Python ", " API"],
            history_tags=["Deploy", "Security"],
            project="Nocturne"
        )
        self.assertEqual(hk.csa_tags, {"python", "api"})
        self.assertEqual(hk.hca_tags, {"deploy", "security"})
        self.assertEqual(hk.project_origin, "Nocturne")


class TestMuezzinIntuition(unittest.TestCase):
    def setUp(self):
        self.mem = KatibMemory()
        self.muezzin = MuezzinIntuition(self.mem)

    def test_fast_hdc_lookup_match(self):
        # 1. Card with matching tag (CSA match)
        c1 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["python"],
            cause="cause1",
            priority_weight=1.0,
            storage_tier="hot"
        )
        # 2. Card with mismatching tag
        c2 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["javascript"],
            cause="cause2",
            priority_weight=1.0,
            storage_tier="hot"
        )
        # 3. Card with cold storage tier (should be ignored by _fast_hdc_lookup)
        c3 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["python"],
            cause="cause3",
            priority_weight=1.0,
            storage_tier="cold"
        )

        hk = HyperKey.from_task(current_tags=["python"])
        scored = self.muezzin._fast_hdc_lookup(hk)
        
        # Only c1 should be scored (c2 mismatch, c3 is cold)
        self.assertEqual(len(scored), 1)
        self.assertEqual(scored[0][0].id, c1.id)
        # Relevance score should be normalized: 1.5 (csa_score) + 0.2 = 1.7 / 10 = 0.17 + 0.2 = 0.37
        # Wait, get_cards_by_tags returns a copy, so score matches.
        self.assertAlmostEqual(scored[0][1], 0.35)

    def test_fast_hdc_lookup_project_bonus(self):
        c = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["python"],
            cause="cause",
            origin_project="Trinity",
            priority_weight=1.0,
            storage_tier="hot"
        )
        hk = HyperKey.from_task(current_tags=["python"], project="Trinity")
        scored = self.muezzin._fast_hdc_lookup(hk)
        self.assertEqual(len(scored), 1)
        # csa_score = 1.5, project_bonus = 1.0, total = 2.5
        # score = 0.2 + 2.5/10 = 0.45
        self.assertAlmostEqual(scored[0][1], 0.45)

    def test_deep_graph_expansion(self):
        c1 = self.mem.create_card(card_type=CardType.KNOWLEDGE)
        c2 = self.mem.create_card(card_type=CardType.KNOWLEDGE)
        c1.linked_cards = [c2.id]
        
        expanded = self.muezzin._deep_graph_expansion([c1])
        self.assertEqual(len(expanded), 2)
        self.assertEqual(expanded[0].id, c1.id)
        self.assertEqual(expanded[1].id, c2.id)

    def test_perceive_standard(self):
        c = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["python"],
            cause="cause of python error",
            priority_weight=1.0,
            storage_tier="hot"
        )
        hk = HyperKey.from_task(current_tags=["python"])
        pool = self.muezzin.perceive(hk, context_window_total=1000)
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]["card"].id, c.id)

    def test_perceive_stuck_with_qdrant_mock(self):
        # Create a mock QdrantAdapter
        qdrant_mock = MagicMock()
        self.muezzin.qdrant = qdrant_mock
        
        c = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["python"],
            cause="mock cause",
            priority_weight=1.0,
            storage_tier="cold" # cold so it's not picked up by fast lookup
        )
        
        # Mock the Qdrant search response
        hit = MagicMock()
        hit.payload = c.to_dict()
        hit.score = 0.8
        
        qdrant_mock.search_by_embedding.return_value = [hit]
        qdrant_mock.collection_name = "test_collection"
        qdrant_mock.provider.embed.return_value = [[0.1] * 384]

        hk = HyperKey.from_task(current_tags=["python"])
        
        # perceive with stuck=True to trigger qdrant search & graph expansion
        pool = self.muezzin.perceive(hk, context_window_total=1000, stuck=True)
        
        qdrant_mock.search_by_embedding.assert_called_once()
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]["card"].id, c.id)


if __name__ == "__main__":
    unittest.main()
