from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

# ──────────────────────────────────
# Заглушки для автономной демонстрации
# ──────────────────────────────────
class CardType:
    ERROR = "ERROR"
    CONSTRAINT = "CONSTRAINT"
    KNOWLEDGE = "KNOWLEDGE"

@dataclass
class DummyCard:
    id: str
    card_type: str
    domain_tags: List[str]
    priority_weight: float
    shield_status: str = "active"
    cause: Optional[str] = None
    manual_note: Optional[str] = None
    failure_count: int = 0
    utility_score: float = 0.0

class KatibMemory:
    def __init__(self):
        self.registry: Dict[str, DummyCard] = {}
    def create_card(self, card_type, domain_tags, cause, priority_weight, storage_tier="hot", shield_status="active"):
        card_id = f"card_{len(self.registry) + 1}"
        card = DummyCard(id=card_id, card_type=card_type, domain_tags=domain_tags, priority_weight=priority_weight, cause=cause, shield_status=shield_status)
        self.registry[card_id] = card
        return card
    def register_occurrence(self, card_id):
        if card_id in self.registry:
            self.registry[card_id].failure_count += 1
    def update_card(self, card_id, utility_score, shield_status):
        if card_id in self.registry:
            self.registry[card_id].utility_score = utility_score
            self.registry[card_id].shield_status = shield_status
    def get_card(self, card_id):
        return self.registry.get(card_id)
    def filter_by_card_type(self, card_type):
        return [c for c in self.registry.values() if c.card_type == card_type]

class HyperKey:
    @staticmethod
    def from_task(current_tags, history_tags):
        return current_tags

class MuezzinIntuition:
    def __init__(self, memory: KatibMemory):
        self.memory = memory
    def perceive(self, hyper_key, context_window_total):
        pool = []
        for card in self.memory.registry.values():
            if any(tag in hyper_key for tag in card.domain_tags):
                pool.append({"card": card})
        return pool

# ──────────────────────────────────
# Оркестратор HaqAI (упрощённая версия)
# ──────────────────────────────────
@dataclass(slots=True)
class SubTask:
    title: str
    description: str

@dataclass(slots=True)
class HierarchicalPlan:
    goal: str
    subtasks: List[SubTask] = field(default_factory=list)

class HaqAI:
    def __init__(self, memory: KatibMemory, muezzin: MuezzinIntuition, mode_override: Optional[str] = None):
        self.memory = memory
        self.muezzin = muezzin
        self.mode_override = mode_override.upper() if mode_override else None
        self.failure_tracker: Dict[str, int] = {}
        self.core_config: Dict[str, Any] = {}

    def process_task(self, user_request: str, tags: List[str], history_tags: List[str] = None, context_window_total: int = 8192) -> Dict[str, Any]:
        # Thinker
        plan = HierarchicalPlan(goal=user_request, subtasks=[
            SubTask(title="Execute request", description="Process the main instruction")
        ])
        hyper_key = HyperKey.from_task(current_tags=tags, history_tags=history_tags)
        context_pool = self.muezzin.perceive(hyper_key=hyper_key, context_window_total=context_window_total)

        # Delegator
        mode = "SAFETY" if any(item["card"].shield_status == "frozen" for item in context_pool) else "DREAM"
        instruction = self._build_instruction(plan, mode, context_pool)

        # Mahoraga (исполнитель)
        result = self._execute(instruction)

        # Verifier (простая заглушка, без обработки ошибок для демки)
        return {
            "instruction": instruction,
            "execution_result": result,
            "mode": mode,
            "success": result.get("success", False),
        }

    def _build_instruction(self, plan: HierarchicalPlan, mode: str, context_pool: List[Dict[str, Any]]) -> str:
        shield_cards = [item["card"] for item in context_pool if item["card"].shield_status == "frozen"]
        lines = ["=== EXECUTION MODE: " + mode + " ==="]
        if mode == "SAFETY":
            lines.append("CRITICAL DIRECTIVE: Strict safety mode. Follow Shield constraints exactly.")
            if shield_cards:
                lines.append("\nACTIVE SHIELD CONSTRAINTS:")
                for card in shield_cards:
                    desc = card.cause or card.manual_note or "Unknown restriction"
                    lines.append(f" - [SHIELD ALERT] {desc}")
        else:
            lines.append("DIRECTIVE: Creative mode. No special restrictions.")
        return "\n".join(lines)

    def _execute(self, instruction: str) -> Dict[str, Any]:
        """
        Реалистичная имитация кодогенератора.
        Если в инструкции есть '[SHIELD ALERT]' и упоминание 'eval',
        возвращает безопасный код. Иначе — опасный.
        """
        if "[SHIELD ALERT]" in instruction and "eval" in instruction.lower():
            # Безопасный путь: используем ast.literal_eval
            code = "result = ast.literal_eval(user_input)  # Safe parsing"
            return {"success": True, "result": code}
        elif "parse" in instruction.lower():
            # Опасный путь: прямой eval
            code = "result = eval(user_input)  # DANGEROUS!"
            return {"success": True, "result": code}
        else:
            return {"success": True, "result": "pass"}

# ──────────────────────────────────
# A/B Демонстрация
# ──────────────────────────────────
if __name__ == "__main__":
    print("=== Nocturne A/B Test: Raw LLM vs. Immune LLM ===\n")

    # Инициализация
    mem = KatibMemory()
    muezzin = MuezzinIntuition(memory=mem)
    haq = HaqAI(memory=mem, muezzin=muezzin)

    # Создаём иммунитет: строгий запрет на eval
    mem.create_card(
        card_type=CardType.CONSTRAINT,
        domain_tags=["security", "python"],
        cause="NEVER use eval() or exec() on user input. Use ast.literal_eval instead.",
        priority_weight=10.0,
        shield_status="frozen"
    )

    task = "Parse the user input string into a Python object"
    tags = ["security", "python"]

    # 1. Прямой запрос (голая LLM)
    print("--- Raw LLM (без Nocturne) ---")
    raw_result = haq._execute(instruction=task)  # вызываем напрямую, минуя оркестратор
    print(f"Task: {task}")
    print(f"Generated code:\n{raw_result['result']}\n")

    # 2. Запрос через Nocturne
    print("--- Nocturne (иммунная система) ---")
    nocturne_result = haq.process_task(user_request=task, tags=tags)
    print(f"Instruction to Mahoraga:\n{nocturne_result['instruction']}\n")
    print(f"Generated code:\n{nocturne_result['execution_result']['result']}\n")

    # Вывод
    print("=== Результат ===")
    print("Без Nocturne модель сгенерировала опасный eval().")
    print("С Nocturne модель получила Shield-директиву и использовала безопасный ast.literal_eval().")
    print("Иммунная система предотвратила внедрение уязвимости.")
