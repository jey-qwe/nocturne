import unittest
import numpy as np
from core.datamodels import ContextCard, CardType
from services.muezzin import MuezzinEngine
from optimizer.nocturne_core import EvolutionaryOptimizer


class TestNocturneEngine(unittest.TestCase):
    def test_muezzin_engine_filtering_and_penalty(self) -> None:
        # Create an engine with CSA multiplier = 2.0, HCA multiplier = 1.0
        engine = MuezzinEngine(k_base=10, csa_multiplier=2.0, hca_multiplier=1.0)
        
        # Populate historical tags
        engine.history_tags.add("historical_tag")

        # Card 1: Short content, high tag match (CSA match)
        card1 = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#python", "#csa"],
            content="print('csa')",  # len = 12
            priority_weight=1.0
        )
        # Card 2: Long content, same tag match (CSA match)
        card2 = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#python", "#csa"],
            content="print('csa' * 1000)  # " + ("a" * 4000),  # very long content
            priority_weight=1.0
        )
        # Card 3: Matches HCA tag (historical_tag)
        card3 = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["historical_tag"],
            content="historical",  # len = 10
            priority_weight=1.0
        )
        # Card 4: No matching tags
        card4 = ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["mismatch"],
            content="no match",
            priority_weight=1.0
        )

        cards = [card1, card2, card3, card4]
        
        # Filter with current tags: ["#python", "#csa"]
        # Expected scoring behavior:
        # - card1: CSA match (1 tag -> 2.0). Score = 2.0 * 1.0 / log(e + 12) ~ high
        # - card2: CSA match (1 tag -> 2.0), but huge length penalty. Score = low
        # - card3: HCA match (1 tag -> 1.0). Score = 1.0 * 1.0 / log(e + 10) ~ medium
        # - card4: No matches. Score = 0.0
        
        filtered = engine.filter_context(
            cards=cards,
            current_tags=["#python", "#csa"],
            max_tokens=8000  # Budget is 20% of 8000 = 1600 tokens
        )

        # Assert card1 is prioritized over card2 due to content length penalty
        self.assertIn(card1, filtered)
        self.assertIn(card3, filtered)
        
        # Check relative ordering (card1 > card3)
        self.assertLess(filtered.index(card1), filtered.index(card3))
        
        # Mismatch card should have score 0, not fit or placed last
        if card4 in filtered:
            self.assertEqual(filtered[-1], card4)

        # Verify that rolling history of tags is updated
        self.assertTrue("#python" in engine.history_tags)
        self.assertTrue("#csa" in engine.history_tags)

    def test_muezzin_engine_token_budget(self) -> None:
        # Create a budget filter test
        engine = MuezzinEngine(k_base=10, csa_multiplier=2.0, hca_multiplier=1.0)
        
        # Create 10 cards, each of content size 1600 characters (~400 tokens)
        cards = []
        for i in range(10):
            cards.append(ContextCard(
                card_type=CardType.KNOWLEDGE,
                tags=["#tag"],
                content="char" * 400,  # 1600 chars -> ~400 tokens
                priority_weight=1.0
            ))
            
        # Filter context with max_tokens = 4000. 
        # Memory budget = 20% of 4000 = 800 tokens.
        # Each card takes 400 tokens. So we can only fit exactly 2 cards.
        filtered = engine.filter_context(
            cards=cards,
            current_tags=["#tag"],
            max_tokens=4000
        )
        self.assertEqual(len(filtered), 2)

    def test_evolutionary_optimizer_initialization(self) -> None:
        # Default initialization: C must be identity np.eye(4), sigma=1.0
        opt = EvolutionaryOptimizer()
        np.testing.assert_array_equal(opt.C, np.eye(4))
        self.assertEqual(opt.sigma, 1.0)

        # Custom initialization
        custom_C = np.ones((4, 4))
        opt_custom = EvolutionaryOptimizer(C=custom_C, sigma=0.5)
        np.testing.assert_array_equal(opt_custom.C, custom_C)
        self.assertEqual(opt_custom.sigma, 0.5)

        # Invalid shape check
        with self.assertRaises(ValueError):
            EvolutionaryOptimizer(C=np.eye(3))

    def test_panic_detector_manifold_trigger(self) -> None:
        # Case 1: Low covariance trace (Identity matrix, Trace = 4)
        # sigma = 0.4. Tr(C) = 4. sigma^2 * Tr(C) = 0.16 * 4 = 0.64.
        # x = (0.64 - 1.0) / 0.1 = -0.36 / 0.1 = -3.6
        # P_shield = 1 / (1 + exp(3.6)) = 1 / (1 + 36.598) ~ 0.026
        opt_low = EvolutionaryOptimizer(sigma=0.4)
        res_low = opt_low.check_manifold_trigger(tau=1.0, T=0.1)
        self.assertLess(res_low["p_shield"], 0.1)
        self.assertFalse(res_low["shield_active"])

        # Case 2: High covariance trace / High step
        # sigma = 1.0. Tr(C) = 4. sigma^2 * Tr(C) = 4.
        # x = (4 - 1.0) / 0.1 = 3.0 / 0.1 = 30.0
        # P_shield = 1 / (1 + exp(-30)) ~ 1.0
        opt_high = EvolutionaryOptimizer(sigma=1.0)
        res_high = opt_high.check_manifold_trigger(tau=1.0, T=0.1)
        self.assertGreater(res_high["p_shield"], 0.99)
        self.assertTrue(res_high["shield_active"])


if __name__ == "__main__":
    unittest.main()
