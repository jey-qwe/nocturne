from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

# Заглушки для типов данных, чтобы демка запускалась без внешних файлов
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
    impact: float = 0.0

class KatibMemory:
    def __init__(self):
        self.registry: Dict[str, DummyCard] = {}
    def create_card(self, card_type, domain_tags, cause=None, priority_weight=1.0, storage_tier="hot", shield_status="active", impact=0.0, utility_score=0.0):
        card_id = f"card_{len(self.registry) + 1}"
        card = DummyCard(id=card_id, card_type=card_type, domain_tags=domain_tags, priority_weight=priority_weight, cause=cause, shield_status=shield_status, impact=impact, utility_score=utility_score)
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
        # MVP имитация поиска карт по тегам
        pool = []
        for card in self.memory.registry.values():
            if any(tag in hyper_key for tag in card.domain_tags):
                pool.append({"card": card})
        return pool

logger = logging.getLogger("Nocturne.HaqAI")

@dataclass(slots=True)
class SubTask:
    """Представление подзадачи в плане Thinker'а."""
    title: str
    description: str

@dataclass(slots=True)
class HierarchicalPlan:
    """Иерархический план, сгенерированный стратегическим Thinker'ом."""
    goal: str
    subtasks: List[SubTask] = field(default_factory=list)

class HaqAI:
    """
    Класс HaqAI (Дирижёр / Оркестратор).
    Связывает иммунную память (KatibMemory) и интуитивный поиск (MuezzinIntuition)
    для интеллектуального планирования, обогащения контекста и верификации задач.
    """
    def __init__(
        self,
        memory: KatibMemory,
        muezzin: MuezzinIntuition,
        mode_override: Optional[str] = None,
    ) -> None:
        self.memory = memory
        self.muezzin = muezzin
        self.mode_override = mode_override.upper() if mode_override else None
        self.failure_tracker: Dict[str, int] = {}
        self.core_config: Dict[str, Any] = {
            "k_base": 10,
            "csa_multiplier": 1.5,
            "hca_multiplier": 0.5,
            "r_min": 0.2,
            "decay_speed_FACT": 0.2,
            "decay_speed_OBSERVATION": 1.0,
            "decay_speed_HYPOTHESIS": 3.0
        }

    def process_task(
        self,
        user_request: str,
        tags: List[str],
        history_tags: List[str] = None,
        context_window_total: int = 8192,
    ) -> Dict[str, Any]:
        """
        Основной цикл обработки задачи: Thinker -> Delegator -> Mahoraga -> Verifier.
        """
        # ==========================================
        # 1. Thinker (Стратег)
        # ==========================================
        subtasks = self._generate_plan_subtasks(user_request)
        plan = HierarchicalPlan(goal=user_request, subtasks=subtasks)
        
        hyper_key = HyperKey.from_task(current_tags=tags, history_tags=history_tags)
        context_pool = self.muezzin.perceive(hyper_key=hyper_key, context_window_total=context_window_total)
        
        max_weight = max([item["card"].priority_weight for item in context_pool]) if context_pool else 0.0
        model_capacity = "20B" if max_weight < 7.0 else "70B+"

        # ==========================================
        # 2. Delegator (Тактик) + MoE
        # ==========================================
        mode = self._determine_mode(context_pool, max_weight)
        instruction = self._build_instruction(plan, mode, context_pool)

        # ==========================================
        # 3. Вызов Mahoraga (Исполнитель в песочнице)
        # ==========================================
        execution_result = self._execute(instruction)

        # ==========================================
        # 4. Verifier (Ревизор)
        # ==========================================
        success = execution_result.get("success", False)
        result_text = execution_result.get("result")
        error_cause = execution_result.get("cause")

        if success:
            self._record_outcome(success=True, context_pool=context_pool, mode=mode)
            return {
                "success": True,
                "model_capacity": model_capacity,
                "mode": mode,
                "plan": asdict(plan),
                "instruction": instruction,
                "result": result_text,
                "error": None,
            }
        else:
            cause = error_cause or "Unknown sandbox execution failure"
            self._handle_failure(cause, tags)
            self._record_outcome(success=False, context_pool=context_pool, mode=mode)
            return {
                "success": False,
                "model_capacity": model_capacity,
                "mode": mode,
                "plan": asdict(plan),
                "instruction": instruction,
                "result": None,
                "error": cause,
            }

    def _record_outcome(self, success: bool, context_pool: List[Dict[str, Any]], mode: str) -> None:
        """Внутренний метод сбора исходов для эволюционного оптимизатора NocturneCore."""
        if success and mode == "DREAM":
            logger.info("Core: Positive dream exploration")
            print("Core: Positive dream exploration")
        elif not success and mode == "SAFETY":
            logger.info("Core: Critical shield violation detected")
            print("Core: Critical shield violation detected")

    def apply_core_config(self, new_config: Dict[str, Any]) -> None:
        """Обновление параметров конфигурации ядра оптимизации."""
        self.core_config.update(new_config)

    def _determine_mode(self, context_pool: List[Dict[str, Any]], max_weight: float) -> str:
        if self.mode_override:
            return self.mode_override
        has_frozen = any(item["card"].shield_status == "frozen" for item in context_pool)
        if has_frozen or max_weight > 7.0:
            return "SAFETY"
        return "DREAM"

    def _generate_plan_subtasks(self, user_request: str) -> List[SubTask]:
        req_lower = user_request.lower()
        subtasks = []
        if "db" in req_lower or "database" in req_lower or "sql" in req_lower:
            subtasks.append(SubTask(title="Initialize Database Schema", description="Set up clean SQL tables and constraints."))
            subtasks.append(SubTask(title="Verify Database Connections", description="Establish and test connection pools."))
        elif "async" in req_lower or "thread" in req_lower or "loop" in req_lower:
            subtasks.append(SubTask(title="Analyze Event Loop Configuration", description="Determine context safety parameters."))
            subtasks.append(SubTask(title="Implement Asynchronous Execution", description="Write non-blocking calls."))
        else:
            subtasks.append(SubTask(title="Analyze Environment Constraints", description="Parse inputs and active memories."))
            subtasks.append(SubTask(title="Execute Request Core Logic", description="Process the primary instruction."))
        return subtasks

    def _build_instruction(self, plan: HierarchicalPlan, mode: str, context_pool: List[Dict[str, Any]]) -> str:
        shield_cards = [item["card"] for item in context_pool if item["card"].shield_status == "frozen"]
        lines = ["=== TARGET GOAL ===", plan.goal, "", "=== HIERARCHICAL PLAN ==="]
        for i, subtask in enumerate(plan.subtasks):
            lines.append(f"{i+1}. {subtask.title}: {subtask.description}")
        lines.extend(["", f"=== EXECUTION MODE: {mode} ==="])

        if mode == "SAFETY":
            lines.append("CRITICAL DIRECTIVE: Strict safety mode active. No experiments.")
            if shield_cards:
                lines.append("\nACTIVE SHIELD CONSTRAINTS:")
                for card in shield_cards:
                    desc = card.cause or card.manual_note or "Unknown restriction"
                    lines.append(f" - [SHIELD ALERT] {desc}")
        else:
            lines.append("DIRECTIVE: Dream mode active. Creative paths and experimentation are permitted.")
            critical_errors = [c for c in shield_cards if c.card_type == CardType.ERROR]
            if critical_errors:
                lines.append("\nCRITICAL PAST ERRORS TO AVOID:")
                for card in critical_errors:
                    desc = card.cause or card.manual_note or "Critical bug"
                    lines.append(f" - [CRITICAL SHIELD] {desc}")

        # ==========================================
        # Mixture of Experts (MoE) System
        # ==========================================
        unique_tags = set()
        for item in context_pool:
            for tag in item["card"].domain_tags:
                unique_tags.add(tag.strip().lower().lstrip("#"))

        active_experts = []
        if "security" in unique_tags:
            active_experts.append("=== SECURITY VALIDATION ===\n- Verify access control.\n- Do not expose credentials.")
        
        has_incident_trigger = any(c.shield_status == "frozen" or c.card_type == CardType.CONSTRAINT for item in context_pool for c in [item["card"]])
        if has_incident_trigger:
            causes = [c.cause or c.manual_note or "Constraint" for item in context_pool for c in [item["card"]] if c.shield_status == "frozen" or c.card_type == CardType.CONSTRAINT]
            active_experts.append(f"=== CRITICAL INCIDENT RESPONSE ===\n- Shield active (Causes: {', '.join(causes)}).\n- Stop execution if doubtful.")
        
        if "style" in unique_tags:
            active_experts.append("=== STYLE GUIDELINE ===\n- Apply 'quiet mode'.\n- Adhere to clean code aesthetics.")
        if "user_state" in unique_tags:
            active_experts.append("=== USER STATE RECOMMENDATION ===\n- Simplify explanations.\n- Keep descriptions concise.")

        if active_experts:
            lines.extend(["", "=== ACTIVE EXPERT DIRECTIVES ==="])
            lines.append("\n\n".join(active_experts))
        return "\n".join(lines)

    def _execute(self, instruction: str) -> Dict[str, Any]:
        if "simulate_failure:" in instruction.lower():
            match = re.search(r"simulate_failure:\s*([^\n]+)", instruction, re.IGNORECASE)
            return {"success": False, "cause": match.group(1).strip() if match else "Sandbox failure"}
        return {"success": True, "result": "Demo output for: " + instruction.split("\n")[1]}

    def _handle_failure(self, cause: str, tags: List[str]) -> None:
        self.failure_tracker[cause] = self.failure_tracker.get(cause, 0) + 1
        repeat_count = self.failure_tracker[cause]
        found_card = next((c for c in self.memory.registry.values() if c.card_type == CardType.ERROR and c.cause == cause), None)
        
        if found_card:
            self.memory.register_occurrence(found_card.id)
            card_id = found_card.id
        else:
            new_card = self.memory.create_card(card_type=CardType.ERROR, domain_tags=tags, cause=cause, priority_weight=1.0)
            card_id = new_card.id
            self.memory.register_occurrence(card_id)

        if repeat_count == 3:
            self.memory.update_card(card_id=card_id, utility_score=-1.0, shield_status="frozen")
            self.failure_tracker[cause] = 0
            card_ref = self.memory.registry.get(card_id)
            if card_ref:
                card_ref.failure_count = 0

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=== Run Complete Haq AI & MoE Demo ===\n")
    mem = KatibMemory()
    muezzin = MuezzinIntuition(memory=mem)
    orchestrator = HaqAI(memory=mem, muezzin=muezzin)
    
    # Регистрация MoE карточек для проверки
    mem.create_card(CardType.KNOWLEDGE, ["security"], "Audit rule", 1.0)
    mem.create_card(CardType.KNOWLEDGE, ["style"], "Clean rule", 1.0)
    
    res = orchestrator.process_task("Build async db interface", ["security", "style"])
    print(res["instruction"]) 
