"""Integration test: KatibMemory → QdrantAdapter.

Requires a running Qdrant instance at http://localhost:6333.
If the connection is unavailable the test is automatically skipped.
"""
from __future__ import annotations

import unittest
import datetime

from katib import (
    ContextCard,
    CardType,
    Certainty,
    KatibMemory,
    RandomEmbeddingProvider,
    QdrantAdapter,
)

COLLECTION_NAME = "test_nocturne"
VECTOR_DIM = 384


class TestKatibIntegration(unittest.TestCase):
    """End-to-end test: populate KatibMemory → persist to Qdrant → search."""

    @classmethod
    def _try_build_adapter(
        cls,
        provider: RandomEmbeddingProvider,
    ) -> QdrantAdapter | None:
        """Return a QdrantAdapter or None when Qdrant is not reachable."""
        try:
            adapter = QdrantAdapter(
                provider=provider,
                collection_name=COLLECTION_NAME,
                url="http://localhost:6333",
            )
            # Try to perform a simple client call to check connection
            adapter.client.get_collections()
            return adapter
        except Exception:
            return None

    @classmethod
    def _ensure_collection(cls, adapter: QdrantAdapter) -> None:
        """Re-create the test collection so every run starts clean."""
        from qdrant_client.http import models as qmodels

        try:
            adapter.client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass

        adapter.client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=qmodels.VectorParams(
                size=VECTOR_DIM,
                distance=qmodels.Distance.COSINE,
            ),
        )

    def test_add_and_search(self) -> None:
        """
        Scenario
        --------
        1. Build memory with 3 cards.
        2. Create RandomEmbeddingProvider(dim=384).
        3. Connect to Qdrant; skip if unavailable.
        4. Re-create a clean test collection.
        5. Transfer every card from KatibMemory to QdrantAdapter.
        6. Embed the first card's text via provider.embed and search.
        7. Assert at least one result shares the id of the first card.
        """
        # ---- step 1: populate memory ----
        memory = KatibMemory()
        memory.create_card(
            card_type=CardType.PREFERENCE,
            manual_note="Используй Python для всех задач разработки",
            domain_tags=["python", "lang"]
        )
        memory.create_card(
            card_type=CardType.CONSTRAINT,
            manual_note="Никогда не подключайся к продакшену без флага --safe",
            domain_tags=["deploy", "security"]
        )
        memory.create_card(
            card_type=CardType.ERROR,
            manual_note="Проверяй типы параметров в API-вызовах",
            domain_tags=["api", "types"],
            failure_count=1,
            priority_weight=1.0
        )

        cards = memory.list_cards()
        self.assertEqual(len(cards), 3)

        # ---- step 2: embedding provider ----
        provider = RandomEmbeddingProvider(dimension=VECTOR_DIM)

        # ---- step 3: connect to Qdrant ----
        adapter = self._try_build_adapter(provider)
        if adapter is None:
            raise unittest.SkipTest(
                "Qdrant is not reachable at http://localhost:6333 — skipping integration test."
            )

        # ---- step 4: clean collection ----
        self._ensure_collection(adapter)

        # ---- step 5: persist all cards ----
        for card in cards:
            adapter.add_card(card)

        # After add_card each card.embedding is populated by the adapter
        first_card = cards[0]
        self.assertIsNotNone(first_card.embedding)
        self.assertEqual(len(first_card.embedding), VECTOR_DIM)

        # ---- step 6: embed via provider and search ----
        text_to_embed = adapter._get_text_to_embed(first_card)
        query_embeddings = provider.embed([text_to_embed])
        self.assertEqual(len(query_embeddings), 1)

        query_vector = query_embeddings[0]
        self.assertEqual(len(query_vector), VECTOR_DIM)

        # Since QdrantAdapter doesn't expose search_by_embedding in the new code,
        # we call the client directly.
        response = adapter.client.query_points(
            collection_name=adapter.collection_name,
            query=query_vector,
            limit=5
        )

        # ---- step 7: assert first card is in results ----
        self.assertGreater(len(response.points), 0)

        result_ids = {point.id for point in response.points}
        self.assertIn(first_card.id, result_ids)

    @classmethod
    def tearDownClass(cls) -> None:
        """Best-effort cleanup: delete the test collection after all tests."""
        provider = RandomEmbeddingProvider(dimension=VECTOR_DIM)
        adapter = cls._try_build_adapter(provider)
        if adapter is not None:
            try:
                adapter.client.delete_collection(COLLECTION_NAME)
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
