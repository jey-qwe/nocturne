from __future__ import annotations

import logging
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from katib import KatibMemory, ContextCard, CardType
from muezzin import MuezzinIntuition, HyperKey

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
        """
        Инициализация оркестратора.

        Args:
            memory: Экземпляр KatibMemory (иммунная память).
            muezzin: Экземпляр MuezzinIntuition (интуитивный поиск).
            mode_override: Принудительный выбор режима ("SAFETY" или "DREAM").
        """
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

        Args:
            user_request: Текст запроса от пользователя.
            tags: Текущие CSA теги задачи.
            history_tags: Исторические HCA теги.
            context_window_total: Максимальный размер контекстного окна в токенах.

        Returns:
            Dict со статусом выполнения, выбранным режимом, моделью, планом и результатом.
        """
        # ==========================================
        # 1. Thinker (Стратег)
        # ==========================================
        # Генерация плана из 1-2 подзадач на основе запроса
        subtasks = self._generate_plan_subtasks(user_request)
        plan = HierarchicalPlan(goal=user_request, subtasks=subtasks)

        # Поиск контекстных карточек через Muezzin
        hyper_key = HyperKey.from_task(
            current_tags=tags,
            history_tags=history_tags,
        )
        context_pool = self.muezzin.perceive(
            hyper_key=hyper_key,
            context_window_total=context_window_total,
        )

        # Вычисление максимального приоритета
        max_weight = 0.0
        if context_pool:
            max_weight = max(item["card"].priority_weight for item in context_pool)

        # Выбор мощности модели
        model_capacity = "20B" if max_weight < 7.0 else "70B+"

        # ==========================================
        # 2. Delegator (Тактик)
        # ==========================================
        # Определение режима выполнения (SAFETY или DREAM)
        mode = self._determine_mode(context_pool, max_weight)

        # Формирование обогащенной инструкции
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
        """Внутренний метод для определения режима SAFETY/DREAM."""
        if self.mode_override:
            return self.mode_override

        # Правило: frozen карточка или вес > 7 переводят в SAFETY
        has_frozen = any(item["card"].shield_status == "frozen" for item in context_pool)
        if has_frozen or max_weight > 7.0:
            return "SAFETY"
        return "DREAM"

    def _generate_plan_subtasks(self, user_request: str) -> List[SubTask]:
        """Внутренний метод генерации подзадач ( Thinker )."""
        req_lower = user_request.lower()
        subtasks = []

        if "db" in req_lower or "database" in req_lower or "sql" in req_lower:
            subtasks.append(SubTask(
                title="Initialize Database Schema",
                description="Set up clean SQL tables and constraints based on the domain logic."
            ))
            subtasks.append(SubTask(
                title="Verify Database Connections",
                description="Establish and test connection pools under load."
            ))
        elif "async" in req_lower or "thread" in req_lower or "loop" in req_lower:
            subtasks.append(SubTask(
                title="Analyze Event Loop Configuration",
                description="Determine context safety parameters for non-blocking operation."
            ))
            subtasks.append(SubTask(
                title="Implement Asynchronous Execution",
                description="Write non-blocking calls avoiding synchronous thread blocks."
            ))
        else:
            subtasks.append(SubTask(
                title="Analyze Environment Constraints",
                description="Parse inputs, active memories, and context tags."
            ))
            subtasks.append(SubTask(
                title="Execute Request Core Logic",
                description="Process the primary instruction in the isolated sandbox."
            ))
        return subtasks

    def _build_instruction(self, plan: HierarchicalPlan, mode: str, context_pool: List[Dict[str, Any]]) -> str:
        """Внутренний метод сборки инструкции с вшиванием запретов из карточек ( Delegator )."""
        # Извлекаем "Shield"-карточки (те, у которых shield_status == "frozen")
        shield_cards = [item["card"] for item in context_pool if item["card"].shield_status == "frozen"]

        lines = [
            f"=== TARGET GOAL ===",
            plan.goal,
            "",
            "=== HIERARCHICAL PLAN ===",
        ]
        for i, subtask in enumerate(plan.subtasks):
            lines.append(f"{i+1}. {subtask.title}: {subtask.description}")

        lines.extend([
            "",
            f"=== EXECUTION MODE: {mode} ===",
        ])

        if mode == "SAFETY":
            lines.append("CRITICAL DIRECTIVE: Strict safety mode active. No experiments. Strictly avoid warnings below.")
            if shield_cards:
                lines.append("\nACTIVE SHIELD CONSTRAINTS:")
                for card in shield_cards:
                    desc = card.cause or card.manual_note or "Unknown restriction"
                    lines.append(f" - [SHIELD ALERT] {desc}")
            else:
                lines.append("\nNo frozen shield constraints in memory, but high priority requires strict policy.")
        else:
            lines.append("DIRECTIVE: Dream mode active. Creative paths and experimentation are permitted.")
            # Блокируем только критические ошибки
            critical_errors = [c for c in shield_cards if c.card_type == CardType.ERROR]
            if critical_errors:
                lines.append("\nCRITICAL PAST ERRORS TO AVOID:")
                for card in critical_errors:
                    desc = card.cause or card.manual_note or "Critical bug"
                    lines.append(f" - [CRITICAL SHIELD] {desc}")

        # ==========================================
        # Mixture of Experts (MoE) System
        # ==========================================
        # Извлекаем уникальные теги
        unique_tags = set()
        for item in context_pool:
            card = item["card"]
            for tag in card.domain_tags:
                unique_tags.add(tag.strip().lower().lstrip("#"))

        # Определяем активацию экспертов
        active_experts = []

        # 1. Эксперт по безопасности (security_expert)
        if "security" in unique_tags:
            active_experts.append(
                "=== SECURITY VALIDATION ===\n"
                "- Verify access control boundaries and authentication tokens.\n"
                "- Do not print, log, or expose secret keys, API keys, or credentials.\n"
                "- Ensure all inputs and data payloads are properly sanitized and validated."
            )

        # 2. Эксперт по критическим инцидентам (incident_expert)
        has_incident_trigger = any(
            c.shield_status == "frozen" or c.card_type == CardType.CONSTRAINT
            for item in context_pool for c in [item["card"]]
        )
        if has_incident_trigger:
            causes = []
            for item in context_pool:
                c = item["card"]
                if c.shield_status == "frozen" or c.card_type == CardType.CONSTRAINT:
                    if c.cause:
                        causes.append(c.cause)
                    elif c.manual_note:
                        causes.append(c.manual_note)
            causes_str = ", ".join(causes) if causes else "Unknown constraint"
            active_experts.append(
                "=== CRITICAL INCIDENT RESPONSE ===\n"
                f"- A critical restriction or frozen shield state is active (Trigger causes: {causes_str}).\n"
                "- REQUIREMENT: Stop execution immediately and raise an exception if any step is doubtful or fails checks."
            )

        # 3. Эксперт по стилю (style_expert)
        if "style" in unique_tags:
            active_experts.append(
                "=== STYLE GUIDELINE ===\n"
                "- Apply 'quiet mode' - suppress verbose debugging logs and clean up terminal outputs.\n"
                "- Adhere to strict clean code aesthetics, consistent formatting, and PEP 8 guidelines."
            )

        # 4. Эксперт по состоянию пользователя (user_state_expert)
        if "user_state" in unique_tags:
            active_experts.append(
                "=== USER STATE RECOMMENDATION ===\n"
                "- Adapt response details and instruction complexity to match the user's workload state.\n"
                "- Simplify explanations, keep descriptions concise, and avoid unnecessary technical jargon."
            )

        # Добавляем блок экспертов в промпт, если хотя бы один активен
        if active_experts:
            lines.extend([
                "",
                "=== ACTIVE EXPERT DIRECTIVES ===",
            ])
            lines.append("\n\n".join(active_experts))

        return "\n".join(lines)

    def _execute(self, instruction: str) -> Dict[str, Any]:
        """
        Заглушка Mahoraga: имитирует выполнение задачи в песочнице.
        Если в инструкции встречается строка "simulate_failure",
        имитируется ошибка с извлечением причины.
        """
        if "simulate_failure:" in instruction.lower():
            # Извлекаем причину сбоя из текста инструкции
            # Ожидается формат "simulate_failure: <причина ошибки>"
            import re
            match = re.search(r"simulate_failure:\s*([^\n]+)", instruction, re.IGNORECASE)
            cause = match.group(1).strip() if match else "Simulated sandbox execution failure"
            return {
                "success": False,
                "cause": cause,
            }
        return {
            "success": True,
            "result": "Demo output for: " + instruction.split("\n")[1],
        }

    def _execute_instruction(self, instruction: str) -> Dict[str, Any]:
        """Совместимый псевдоним для _execute."""
        return self._execute(instruction)

    def _handle_failure(self, cause: str, tags: List[str]) -> None:
        """Внутренний метод Verifier для обработки ошибок и схлопывания путей."""
        # Увеличение счетчика повторов
        self.failure_tracker[cause] = self.failure_tracker.get(cause, 0) + 1
        repeat_count = self.failure_tracker[cause]

        # Поиск существующей карточки ошибки
        found_card = None
        for card in self.memory.registry.values():
            if card.card_type == CardType.ERROR and card.cause == cause:
                found_card = card
                break

        if found_card:
            # Увеличение failure_count в памяти
            self.memory.register_occurrence(found_card.id)
            card_id = found_card.id
        else:
            # Создание новой карточки ошибки в KatibMemory
            new_card = self.memory.create_card(
                card_type=CardType.ERROR,
                domain_tags=tags,
                cause=cause,
                priority_weight=1.0,
                storage_tier="hot",
            )
            card_id = new_card.id
            self.memory.register_occurrence(card_id)

        # Схлопывание пути на 3-й повтор ошибки
        if repeat_count == 3:
            self.memory.update_card(
                card_id=card_id,
                utility_score=-1.0,
                shield_status="frozen",
            )
            # Сброс счетчика повторений
            self.failure_tracker[cause] = 0

            # Также сбросим счетчик инцидентов внутри самой карточки, как требует «чистит счётчик»
            # Получаем прямую ссылку на карточку в реестре памяти
            card_ref = self.memory.registry.get(card_id)
            if card_ref:
                card_ref.failure_count = 0


if __name__ == "__main__":
    # Настройка логгирования
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("=== Nocturne HaqAI Orchestrator Demo ===\n")

    # Инициализация памяти и интуиции
    mem = KatibMemory()
    muezzin = MuezzinIntuition(memory=mem)

    # 1. Демонстрация DREAM режима (чистая память)
    print("--- 1. DREAM Mode (Empty Memory) ---")
    orchestrator = HaqAI(memory=mem, muezzin=muezzin)
    res_dream = orchestrator.process_task(
        user_request="Initialize database connectivity module",
        tags=["database", "postgres"]
    )
    print(f"Chosen Mode: {res_dream['mode']}")
    print(f"Capacity: {res_dream['model_capacity']}")
    print(f"Success: {res_dream['success']}")
    print(f"Result Preview: {res_dream['result'][:60]}...\n")

    # 2. Демонстрация перехода в SAFETY режим
    print("--- 2. Transition to SAFETY Mode ---")
    # Добавляем в память карточку-ограничение (Constraint), которая заморожена
    mem.create_card(
        card_type=CardType.CONSTRAINT,
        domain_tags=["asyncio", "loop"],
        cause="Do not block asyncio event loop with synchronous operations!",
        priority_weight=8.0, # Больше 7.0 и frozen
        shield_status="frozen"
    )

    res_safety = orchestrator.process_task(
        user_request="Run complex sync processing within async loop",
        tags=["asyncio", "loop"]
    )
    print(f"Chosen Mode: {res_safety['mode']}")
    print(f"Capacity: {res_safety['model_capacity']} (Priority weight > 7.0)")
    print(f"Success: {res_safety['success']}\n")

    # 3. Демонстрация симуляции ошибки и верификатора
    print("--- 3. Verifier: Error Card Creation ---")
    res_fail_1 = orchestrator.process_task(
        user_request="Run process with simulate_failure: ConnectionTimeoutError",
        tags=["database"]
    )
    print(f"Execution Success: {res_fail_1['success']}")
    print(f"Error caught: {res_fail_1['error']}")
    
    # Проверяем, появилась ли карточка ошибки в KatibMemory
    err_cards = mem.filter_by_card_type(CardType.ERROR)
    print(f"Error cards count in memory: {len(err_cards)}")
    if err_cards:
        card = err_cards[0]
        print(f" -> Card ID: {card.id}")
        print(f" -> Cause: {card.cause}")
        print(f" -> Failure count: {card.failure_count}")
        print(f" -> Shield status: {card.shield_status}")
        print(f" -> Utility score: {card.utility_score}\n")

    # 4. Демонстрация схлопывания пути (3-й повтор ошибки)
    print("--- 4. Verifier: Path Collapse (3rd repeat of the same error) ---")
    
    # 2-я попытка с той же ошибкой
    print("Attempt 2:")
    orchestrator.process_task(
        user_request="Run process with simulate_failure: ConnectionTimeoutError",
        tags=["database"]
    )
    card = mem.get_card(err_cards[0].id)
    print(f" -> Card failure count: {card.failure_count}, shield status: {card.shield_status}")

    # 3-я попытка с той же ошибкой (должно сработать схлопывание)
    print("Attempt 3 (Should trigger Path Collapse):")
    orchestrator.process_task(
        user_request="Run process with simulate_failure: ConnectionTimeoutError",
        tags=["database"]
    )
    # Загружаем карту непосредственно из реестра, так как get_card делает deepcopy, но мы хотим актуальное состояние
    final_card = mem.get_card(err_cards[0].id)
    print(f" -> Card failure count (reset): {final_card.failure_count}")
    print(f" -> Shield status: {final_card.shield_status}")
    print(f" -> Utility score: {final_card.utility_score}")
    print(f" -> Tracker count: {orchestrator.failure_tracker.get('ConnectionTimeoutError', 0)}\n")

    # 5. Демонстрация Mixture of Experts (MoE)
    print("--- 5. Mixture of Experts (MoE) Activation ---")
    
    # Создаем карточки с соответствующими тегами
    mem.create_card(
        card_type=CardType.KNOWLEDGE,
        domain_tags=["security"],
        priority_weight=1.0,
        storage_tier="hot"
    )
    mem.create_card(
        card_type=CardType.KNOWLEDGE,
        domain_tags=["style"],
        priority_weight=1.0,
        storage_tier="hot"
    )
    mem.create_card(
        card_type=CardType.KNOWLEDGE,
        domain_tags=["user_state"],
        priority_weight=1.0,
        storage_tier="hot"
    )

    res_moe = orchestrator.process_task(
        user_request="Refactor system configuration module",
        tags=["security", "style", "user_state"]
    )
    print(f"Active experts output:")
    print("--------------------------------------------------")
    print(res_moe["instruction"])
    print("--------------------------------------------------\n")

    # 6. Демонстрация интеграции с NocturneCore
    print("--- 6. Integration with NocturneCore ---")
    print(f"Initial core config: {orchestrator.core_config}")
    
    # Обновление параметров
    orchestrator.apply_core_config({"k_base": 12, "decay_speed_FACT": 0.1})
    print(f"Updated core config: {orchestrator.core_config}\n")
    
    # Провоцируем исход "Core: Positive dream exploration" (success=True, mode=DREAM)
    print("Triggering Dream Exploration outcome:")
    orchestrator.process_task(
        user_request="Normal task",
        tags=["general"]
    )
    
    # Провоцируем исход "Core: Critical shield violation detected" (success=False, mode=SAFETY)
    # Нам нужен режим SAFETY, поэтому временно переопределим режим через override
    print("\nTriggering Critical Shield Violation outcome:")
    orch_safety = HaqAI(memory=mem, muezzin=muezzin, mode_override="SAFETY")
    orch_safety.process_task(
        user_request="Run process with simulate_failure: DatabaseAccessDenied",
        tags=["database"]
    )

    # 7. Демонстрация эволюционной оптимизации параметров (EvolutionaryOptimizer)
    print("\n--- 7. Evolutionary Optimization (CMA-ES Mock Evolve) ---")
    from nocturne_core import EvolutionaryOptimizer
    optimizer = EvolutionaryOptimizer(memory=mem, haq_ai=orchestrator)
    
    # Сценарий A: Ошибок мало (< 3). Оптимизатор должен уменьшить decay_speed_FACT
    print("Scenario A: Small number of errors.")
    optimizer.evolve()
    
    # Сценарий B: Добавляем высокоимпактные ошибки с отрицательным utility_score
    print("Scenario B: High-impact errors with negative utility score.")
    mem.create_card(
        card_type=CardType.ERROR,
        domain_tags=["security"],
        cause="CriticalSecurityLeak",
        impact=0.9,
        utility_score=-3.0,
        storage_tier="hot"
    )
    mem.create_card(
        card_type=CardType.ERROR,
        domain_tags=["database"],
        cause="DatabaseCorruption",
        impact=0.7,
        utility_score=-2.5,
        storage_tier="hot"
    )
    # Запускаем эволюцию. Должны вырасти csa_multiplier и r_min
    optimizer.evolve()
