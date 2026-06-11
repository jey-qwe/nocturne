import unittest
from katib import KatibMemory, CardType, Certainty, ContextCard
from muezzin import MuezzinIntuition, HyperKey


class TestNocturneMemoryCore(unittest.TestCase):
    def setUp(self):
        """Инициализация чистого слоя памяти и интуиции."""
        self.memory = KatibMemory()
        # Инициализируем Муэдзина без Qdrant (работаем только с Hot-слоем в RAM)
        self.intuition = MuezzinIntuition(memory=self.memory, qdrant_adapter=None)

    def test_slots_enforcement(self):
        """Проверка оптимизации памяти. Карточки не должны разрешать динамические атрибуты."""
        card = self.memory.create_card(
            card_type=CardType.ENGRAM,
            domain_tags=["python"],
            cause="Test memory footprint",
            priority_weight=1.0,
            certainty=Certainty.FACT,
            storage_tier="hot"
        )
        
        # Запись в существующий слот должна проходить
        card.priority_weight = 2.0
        self.assertEqual(card.priority_weight, 2.0)
        
        # Попытка создать левое поле на лету должна вызывать AttributeError
        with self.assertRaises(AttributeError):
            card.undefined_dynamic_field = "leak"  # type: ignore

    def test_context_budget_splitting_80_20(self):
        """Проверяем, что Муэдзин жестко соблюдает лимиты токенов для разных типов данных."""
        # Создаем тяжелую карточку факта (Engram)
        self.memory.create_card(
            card_type=CardType.ENGRAM,
            domain_tags=["rust", "tokio"],
            cause="Heavy async runtime context payload",
            priority_weight=3.0,
            certainty=Certainty.FACT,
            storage_tier="hot"
        )
        
        # Создаем карточку ограничения (Constraint)
        self.memory.create_card(
            card_type=CardType.CONSTRAINT,
            domain_tags=["rust", "tokio"],
            cause="Do not block tokio threadpool with sync calls",
            priority_weight=5.0,
            certainty=Certainty.FACT,
            storage_tier="hot"
        )

        # Задаем общий лимит в 1000 токенов
        # По правилу 80/20: Engram макс = 800 токенов, Constraint макс = 200 токенов
        hyper_key = HyperKey.from_task(current_tags=["rust", "tokio"])
        pool = self.intuition.perceive(hyper_key, context_window_total=1000)

        for item in pool:
            card: ContextCard = item["card"]
            allocated_budget = item["allocated_budget"]
            
            if card.card_type == CardType.ENGRAM:
                self.assertLessEqual(allocated_budget, 800)
            elif card.card_type == CardType.CONSTRAINT:
                self.assertLessEqual(allocated_budget, 200)

    def test_tag_intersection_and_filtering(self):
        """Проверяем, пересекаются ли хэш-индексы тегов при поиске."""
        # Карточка 1: совпадает по одному тегу
        card_1 = self.memory.create_card(
            card_type=CardType.ENGRAM,
            domain_tags=["python", "fastapi"],
            cause="FastAPI routing setup",
            priority_weight=1.0,
            certainty=Certainty.FACT,
            storage_tier="hot"
        )
        
        # Карточка 2: мимо (другой домен)
        self.memory.create_card(
            card_type=CardType.ENGRAM,
            domain_tags=["rust", "actix"],
            cause="Rust web setup",
            priority_weight=1.0,
            certainty=Certainty.FACT,
            storage_tier="hot"
        )

        hyper_key = HyperKey.from_task(current_tags=["python", "asyncio"])
        pool = self.intuition.perceive(hyper_key, context_window_total=2000)

        # В пуле должна быть только карточка по Python, Actix должен отсечься
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]["card"].id, card_1.id)


if __name__ == "__main__":
    unittest.main()
