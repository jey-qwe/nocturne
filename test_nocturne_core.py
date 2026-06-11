import unittest
from katib import KatibMemory, CardType
from muezzin import MuezzinIntuition
from haq_ai import HaqAI
from nocturne_core import EvolutionaryOptimizer


class TestEvolutionaryOptimizer(unittest.TestCase):
    def setUp(self):
        self.mem = KatibMemory()
        self.muezzin = MuezzinIntuition(self.mem)
        self.haq_ai = HaqAI(memory=self.mem, muezzin=self.muezzin)
        self.optimizer = EvolutionaryOptimizer(memory=self.mem, haq_ai=self.haq_ai)

    def test_initialization(self):
        self.assertEqual(self.optimizer.memory, self.mem)
        self.assertEqual(self.optimizer.haq_ai, self.haq_ai)

    def test_evolve_low_error_count(self):
        # Scenario A: error cards count < 3
        # Initially, decay_speed_FACT is 0.2
        self.assertEqual(self.haq_ai.core_config["decay_speed_FACT"], 0.2)
        
        # Add 1 error card (low impact)
        self.mem.create_card(
            card_type=CardType.ERROR,
            domain_tags=["db"],
            cause="DbErr",
            impact=0.1,
            utility_score=0.0
        )
        
        self.optimizer.evolve()
        # decay_speed_FACT should decrease from 0.2 to 0.15
        self.assertEqual(self.haq_ai.core_config["decay_speed_FACT"], 0.15)

    def test_evolve_high_impact_negative_utility(self):
        # Scenario B: High impact cards with negative utility score
        # Initially, csa_multiplier is 1.5, r_min is 0.2
        self.assertEqual(self.haq_ai.core_config["csa_multiplier"], 1.5)
        self.assertEqual(self.haq_ai.core_config["r_min"], 0.2)

        # Create 3 error cards so that Rule B is triggered and error count is >= 3 (preventing Rule A)
        self.mem.create_card(
            card_type=CardType.ERROR,
            domain_tags=["sec1"],
            cause="SecLeak1",
            impact=0.9,
            utility_score=-3.0
        )
        self.mem.create_card(
            card_type=CardType.ERROR,
            domain_tags=["sec2"],
            cause="SecLeak2",
            impact=0.8,
            utility_score=-2.0
        )
        self.mem.create_card(
            card_type=CardType.ERROR,
            domain_tags=["db"],
            cause="DbErr",
            impact=0.2,
            utility_score=-1.0
        )

        self.optimizer.evolve()
        # csa_multiplier should increase to 1.7
        # r_min should increase to 0.25
        self.assertEqual(self.haq_ai.core_config["csa_multiplier"], 1.7)
        self.assertEqual(self.haq_ai.core_config["r_min"], 0.25)


if __name__ == "__main__":
    unittest.main()
