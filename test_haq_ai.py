import unittest
from katib import KatibMemory, CardType
from muezzin import MuezzinIntuition
from haq_ai import HaqAI, SubTask, HierarchicalPlan


class TestHaqAI(unittest.TestCase):
    def setUp(self):
        self.mem = KatibMemory()
        self.muezzin = MuezzinIntuition(self.mem)
        self.orchestrator = HaqAI(memory=self.mem, muezzin=self.muezzin)

    def test_initialization(self):
        self.assertEqual(self.orchestrator.memory, self.mem)
        self.assertEqual(self.orchestrator.muezzin, self.muezzin)
        self.assertIsNone(self.orchestrator.mode_override)
        self.assertEqual(self.orchestrator.failure_tracker, {})

    def test_mode_override(self):
        orch_safety = HaqAI(memory=self.mem, muezzin=self.muezzin, mode_override="safety")
        self.assertEqual(orch_safety.mode_override, "SAFETY")
        
        res = orch_safety.process_task("Some user request", tags=["general"])
        self.assertEqual(res["mode"], "SAFETY")

    def test_dream_mode_default(self):
        # Empty memory should default to DREAM mode and 20B capacity
        res = self.orchestrator.process_task("Test query for database connectivity", tags=["database"])
        self.assertEqual(res["mode"], "DREAM")
        self.assertEqual(res["model_capacity"], "20B")
        self.assertTrue(res["success"])
        self.assertIn("Initialize Database Schema", [st["title"] for st in res["plan"]["subtasks"]])

    def test_safety_mode_frozen_card(self):
        # Add a card with shield_status == "frozen"
        self.mem.create_card(
            card_type=CardType.CONSTRAINT,
            domain_tags=["asyncio"],
            cause="Do not block thread",
            priority_weight=2.0,
            shield_status="frozen"
        )
        res = self.orchestrator.process_task("Run async loop", tags=["asyncio"])
        self.assertEqual(res["mode"], "SAFETY")
        self.assertEqual(res["model_capacity"], "20B")

    def test_capacity_high_priority_weight(self):
        # Add a card with priority_weight > 7.0 (should trigger 70B+ and SAFETY)
        self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["security"],
            cause="Leaked key",
            priority_weight=8.5,
            storage_tier="hot"
        )
        res = self.orchestrator.process_task("Audit security", tags=["security"])
        self.assertEqual(res["mode"], "SAFETY")
        self.assertEqual(res["model_capacity"], "70B+")

    def test_execute_success_and_failure(self):
        # Successful run
        res_ok = self.orchestrator.process_task("Do standard work", tags=["general"])
        self.assertTrue(res_ok["success"])
        self.assertIsNone(res_ok["error"])
        self.assertIsNotNone(res_ok["result"])

        # Failed run (simulated)
        res_fail = self.orchestrator.process_task(
            "Run query with simulate_failure: ConnectionTimeoutError",
            tags=["database"]
        )
        self.assertFalse(res_fail["success"])
        self.assertEqual(res_fail["error"], "ConnectionTimeoutError")
        self.assertIsNone(res_fail["result"])

    def test_verifier_path_collapse(self):
        error_cause = "DiskSpaceError"
        
        # 1st failure
        self.orchestrator.process_task(
            f"Run task with simulate_failure: {error_cause}",
            tags=["disk"]
        )
        # Verify card is created
        err_cards = self.mem.filter_by_card_type(CardType.ERROR)
        self.assertEqual(len(err_cards), 1)
        self.assertEqual(err_cards[0].cause, error_cause)
        self.assertEqual(err_cards[0].failure_count, 1)
        self.assertNotEqual(err_cards[0].shield_status, "frozen")

        # 2nd failure
        self.orchestrator.process_task(
            f"Run task with simulate_failure: {error_cause}",
            tags=["disk"]
        )
        updated_card = self.mem.get_card(err_cards[0].id)
        self.assertEqual(updated_card.failure_count, 2)
        self.assertNotEqual(updated_card.shield_status, "frozen")

        # 3rd failure (triggers path collapse)
        self.orchestrator.process_task(
            f"Run task with simulate_failure: {error_cause}",
            tags=["disk"]
        )
        collapsed_card = self.mem.get_card(err_cards[0].id)
        self.assertEqual(collapsed_card.utility_score, -1.0)
        self.assertEqual(collapsed_card.shield_status, "frozen")
        # Counter in memory is reset to 0 by _handle_failure
        self.assertEqual(collapsed_card.failure_count, 0)
        # Tracker in orchestrator is reset to 0
        self.assertEqual(self.orchestrator.failure_tracker.get(error_cause, 0), 0)

    def test_moe_experts(self):
        # Create style card and user_state card
        self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["style"],
            priority_weight=1.0,
            storage_tier="hot"
        )
        self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["user_state"],
            priority_weight=1.0,
            storage_tier="hot"
        )
        # Create frozen constraint card to trigger incident_expert
        self.mem.create_card(
            card_type=CardType.CONSTRAINT,
            domain_tags=["security"],
            cause="Security constraint active",
            priority_weight=2.0,
            shield_status="frozen"
        )
        
        # This task has security, style, and user_state tags.
        # It should trigger all 4 experts (Security, Incident, Style, User State).
        res = self.orchestrator.process_task(
            "Perform refactoring task",
            tags=["security", "style", "user_state"]
        )
        instruction = res["instruction"]
        self.assertIn("ACTIVE EXPERT DIRECTIVES", instruction)
        self.assertIn("SECURITY VALIDATION", instruction)
        self.assertIn("CRITICAL INCIDENT RESPONSE", instruction)
        self.assertIn("STYLE GUIDELINE", instruction)
        self.assertIn("USER STATE RECOMMENDATION", instruction)

    def test_core_integration(self):
        # Verify initial config
        self.assertEqual(self.orchestrator.core_config["k_base"], 10)
        self.assertEqual(self.orchestrator.core_config["decay_speed_FACT"], 0.2)

        # Apply new config
        self.orchestrator.apply_core_config({"k_base": 12, "decay_speed_FACT": 0.1})
        self.assertEqual(self.orchestrator.core_config["k_base"], 12)
        self.assertEqual(self.orchestrator.core_config["decay_speed_FACT"], 0.1)


if __name__ == "__main__":
    unittest.main()
