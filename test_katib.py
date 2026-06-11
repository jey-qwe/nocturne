import json
import os
import tempfile
import unittest
import datetime
import uuid

from katib import (
    ContextCard,
    CardType,
    Certainty,
    KatibMemory,
    ExecutionMetadata,
    KatibReflector,
)
from muezzin import (
    MuezzinEngine,
)


class TestKatibMemory(unittest.TestCase):
    def setUp(self):
        self.mem = KatibMemory()

    def test_create_and_get(self):
        c = self.mem.create_card(card_type="knowledge", domain_tags=["#python", "#api"])
        fetched = self.mem.get_card(c.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.id, c.id)
        self.assertEqual(fetched.card_type, CardType.KNOWLEDGE)

    def test_filter_tags(self):
        self.mem.create_card(card_type="knowledge", domain_tags=["#python"])
        self.mem.create_card(card_type="knowledge", domain_tags=["#frontend"])
        res = self.mem.get_cards_by_tags(["#python"])
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].domain_tags, ["#python"])

    def test_register_occurrence_priority(self):
        c = self.mem.create_card(card_type="error", domain_tags=["#python"], priority_weight=0.0)
        self.assertEqual(c.failure_count, 0)
        self.mem.register_occurrence(c.id)
        updated_c = self.mem.get_card(c.id)
        self.assertEqual(updated_c.failure_count, 1)
        self.assertGreater(updated_c.priority_weight, 0.0)

    def test_constraint_frozen_on_create_and_update(self):
        c = self.mem.create_card(card_type="constraint", domain_tags=["#deploy"], shield_status=None)
        self.assertEqual(c.shield_status, "frozen")

        # attempt to update shield_status via update_card
        updated = self.mem.update_card(uuid.UUID(c.id), shield_status="frozen_with_manual_note")
        self.assertTrue(updated)
        fetched = self.mem.get_card(c.id)
        # c.card_type is CONSTRAINT, so update_card enforces "frozen" at the end
        self.assertEqual(fetched.shield_status, "frozen")

    def test_ttl_demote(self):
        # create card with ttl in the past
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2)
        c = ContextCard(card_type="knowledge", domain_tags=["#old"], ttl=60)
        c.created_at = past
        c.last_accessed_at = past
        self.mem.add_card(c)
        demoted = self.mem.demote_expired_to_cold()
        self.assertEqual(demoted, 1)
        
        fetched = self.mem.get_card(c.id)
        self.assertEqual(fetched.storage_tier, "cold")

    def test_decay_factor(self):
        # card with ttl=100, created 10 seconds ago
        c = ContextCard(card_type="knowledge", domain_tags=["#decay"], ttl=100)
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=10)
        c.created_at = past
        c.last_accessed_at = past
        self.mem.add_card(c)
        factor = c.decay_factor()
        # Linear decay: 1.0 - (10 / 100) = 0.9
        self.assertAlmostEqual(factor, 0.9, places=2)

    def test_decay_factor_with_certainty(self):
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=10)
        
        # FACT card (decay_speed = 0.2)
        c_fact = ContextCard(card_type="knowledge", certainty=Certainty.FACT, ttl=100)
        c_fact.created_at = past
        c_fact.last_accessed_at = past
        # Linear decay with speed: 1.0 - (10 / 100) * 0.2 = 0.98
        self.assertAlmostEqual(c_fact.decay_factor(), 0.98, places=2)

        # HYPOTHESIS card (decay_speed = 3.0)
        c_hyp = ContextCard(card_type="knowledge", certainty=Certainty.HYPOTHESIS, ttl=100)
        c_hyp.created_at = past
        c_hyp.last_accessed_at = past
        # Linear decay with speed: 1.0 - (10 / 100) * 3.0 = 0.70
        self.assertAlmostEqual(c_hyp.decay_factor(), 0.70, places=2)

    def test_frozen_not_expired_and_decay(self):
        c = self.mem.create_card(card_type="constraint", domain_tags=["#deploy"], ttl=1)
        # simulate old creation time
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)
        c.created_at = past
        c.last_accessed_at = past
        self.assertFalse(c.is_expired())
        self.assertEqual(c.decay_factor(), 1.0)

    def test_load_from_json(self):
        cards = [
            {"card_type": "knowledge", "domain_tags": ["#json", "#test1"], "storage_tier": "hot"},
            {"card_type": "preference", "domain_tags": ["#json", "#test2"], "storage_tier": "cold"}
        ]
        fd, path = tempfile.mkstemp()
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(cards, f)
            count = self.mem.load_from_json(path)
            self.assertEqual(count, 2)
            self.assertEqual(len(self.mem), 2)
            
            # verify loaded data
            loaded_cards = self.mem.list_cards()
            types = {c.card_type for c in loaded_cards}
            self.assertEqual(types, {CardType.KNOWLEDGE, CardType.PREFERENCE})
        finally:
            os.remove(path)

    def test_update_card_type(self):
        c = self.mem.create_card(card_type="knowledge")
        self.assertEqual(c.card_type, CardType.KNOWLEDGE)
        
        # update card_type to preference
        updated = self.mem.update_card(c.id, card_type="preference")
        self.assertTrue(updated)
        fetched = self.mem.get_card(c.id)
        self.assertEqual(fetched.card_type, CardType.PREFERENCE)

        # update card_type to constraint and verify shield_status becomes "frozen"
        updated = self.mem.update_card(c.id, card_type="constraint")
        self.assertTrue(updated)
        fetched2 = self.mem.get_card(c.id)
        self.assertEqual(fetched2.card_type, CardType.CONSTRAINT)
        self.assertEqual(fetched2.shield_status, "frozen")

    def test_error_card_upgrades_to_shield(self):
        c = self.mem.create_card(card_type=CardType.ERROR, failure_count=0)
        self.mem.register_occurrence(c.id)
        self.mem.register_occurrence(c.id)
        self.mem.register_occurrence(c.id)
        fetched = self.mem.get_card(c.id)
        self.assertEqual(fetched.failure_count, 3)
        self.assertEqual(fetched.certainty, Certainty.FACT)
        self.assertEqual(fetched.shield_status, "frozen")
        self.assertEqual(fetched.decay_factor(), 1.0)


class TestContextCardImpact(unittest.TestCase):
    def test_calculate_impact_no_change(self):
        c = ContextCard(card_type="knowledge")
        c.calculate_impact()
        self.assertEqual(c.impact, 0.0)

        c.calculate_impact(expected_outcome="a")
        self.assertEqual(c.impact, 0.0)

        c.calculate_impact(expected_outcome="a", actual_outcome="a")
        self.assertEqual(c.impact, 0.0)

    def test_calculate_impact_divergence(self):
        c = ContextCard(card_type="knowledge")
        c.calculate_impact(expected_outcome="a", actual_outcome="b", confidence=0.8)
        self.assertAlmostEqual(c.impact, 0.2)

        c.calculate_impact(expected_outcome="a", actual_outcome="b", confidence=0.0)
        self.assertAlmostEqual(c.impact, 1.0)

        # check clamping
        c.calculate_impact(expected_outcome="a", actual_outcome="b", confidence=1.5)
        self.assertAlmostEqual(c.impact, 0.0)
        
        c.calculate_impact(expected_outcome="a", actual_outcome="b", confidence=-0.5)
        self.assertAlmostEqual(c.impact, 1.0)

    def test_impact_calculation(self):
        c = ContextCard(card_type=CardType.ERROR)
        c.calculate_impact(expected_outcome="success", actual_outcome="failure", confidence=0.6)
        self.assertAlmostEqual(c.impact, 0.4)


class TestExecutionMetadataAndAntigravity(unittest.TestCase):
    def test_log_execution(self):
        c = ContextCard(card_type=CardType.KNOWLEDGE)
        meta = ExecutionMetadata(
            task_id="task-123",
            input_tokens=100,
            output_tokens=200,
            model_temperature=0.7,
            active_constraints_count=2,
            parameters_payload_kb=1.5
        )
        c.log_execution(meta)
        self.assertEqual(len(c.history_executions), 1)
        self.assertEqual(c.history_executions[0]["task_id"], "task-123")
        self.assertEqual(c.history_executions[0]["input_tokens"], 100)

    def test_log_task_parameters_in_memory(self):
        mem = KatibMemory()
        c = mem.create_card(card_type=CardType.KNOWLEDGE)
        meta = ExecutionMetadata(
            task_id="task-456",
            input_tokens=120,
            output_tokens=250,
            model_temperature=0.5,
            active_constraints_count=1,
            parameters_payload_kb=2.0
        )
        success = mem.log_task_parameters(c.id, meta)
        self.assertTrue(success)
        
        fetched = mem.get_card(c.id)
        self.assertEqual(len(fetched.history_executions), 1)
        self.assertEqual(fetched.history_executions[0]["task_id"], "task-456")


class TestMuezzinEngine(unittest.TestCase):
    def setUp(self):
        self.mem = KatibMemory()
        self.engine = MuezzinEngine(self.mem, k_base=10)

    def test_calculate_card_budget(self):
        c = ContextCard(
            card_type=CardType.KNOWLEDGE,
            priority_weight=2.0,
            cause="some cause text",
            manual_note="some note text",
            is_transient=False
        )
        # relevance = 0.5
        # multiplier = decay_factor = 1.0 (since ttl is default 3600)
        # k = 10
        # w = 2.0
        # r = 0.5
        # cause + note len = 15 + 14 = 29
        # c = 1.0 / log(1 + 29) = 1.0 / log(30) ≈ 0.294
        # budget = k * w * r * c * multiplier = 10 * 2.0 * 0.5 * 0.294 * 1.0 = 2.94...
        # ceil(2.94) = 3
        budget = self.engine.calculate_card_budget(c, 0.5)
        self.assertEqual(budget, 3)

    def test_select_context_pool(self):
        c1 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["tag1"],
            priority_weight=1.0,
            cause="test cause",
            is_transient=False
        )
        c2 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["tag1"],
            priority_weight=2.0,
            cause="another test cause",
            is_transient=True
        )
        # relevance score < 0.2 -> will be filtered out
        c3 = self.mem.create_card(
            card_type=CardType.KNOWLEDGE,
            domain_tags=["tag1"],
            priority_weight=1.0,
            cause="filtered cause",
        )

        embeddings_scores = {
            c1.id: 0.8,
            c2.id: 0.9,
            c3.id: 0.1
        }
        
        # total context window = 1000
        # target limit = 20% of 1000 = 200
        pool = self.engine.select_context_pool(
            query_tags=["tag1"],
            embeddings_scores=embeddings_scores,
            context_window_total=1000
        )
        
        # Should contain c2 and c1 (sorted by allocated budget desc)
        # c3 is filtered out because relevance < 0.2
        self.assertEqual(len(pool), 2)
        self.assertEqual(pool[0]["card"].id, c2.id)
        self.assertEqual(pool[1]["card"].id, c1.id)


class TestKatibReflector(unittest.TestCase):
    def test_reflect(self):
        mem = KatibMemory()
        mem.create_card(card_type=CardType.KNOWLEDGE)
        mem.create_card(card_type=CardType.PREFERENCE)
        
        reflector = KatibReflector(mem)
        res = reflector.reflect()
        self.assertEqual(res["status"], "MVP Active")
        self.assertEqual(res["total_cards"], 2)


if __name__ == "__main__":
    unittest.main()
