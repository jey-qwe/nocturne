from __future__ import annotations

import logging
from typing import Any, Dict, List

from katib import KatibMemory, CardType
from haq_ai import HaqAI

logger = logging.getLogger("Nocturne.Optimizer")


class EvolutionaryOptimizer:
    """
    Эволюционный оптимизатор для Nocturne Core (MVP-заглушка на базе умного подбора).
    Анализирует состояние памяти KatibMemory и корректирует параметры HaqAI.
    """

    def __init__(self, memory: KatibMemory, haq_ai: HaqAI) -> None:
        """
        Инициализация оптимизатора.

        Args:
            memory: Экземпляр KatibMemory.
            haq_ai: Экземпляр HaqAI.
        """
        self.memory = memory
        self.haq_ai = haq_ai

    def evolve(self) -> None:
        """
        Основной шаг оптимизации. Анализирует ошибки в памяти и подбирает
        оптимальные коэффициенты для оптимизатора параметров.
        """
        # Фильтруем только карточки ошибок (ERROR)
        error_cards = [
            c for c in self.memory.registry.values()
            if c.card_type == CardType.ERROR
        ]

        # Разделяем карточки на высокоимпактные и низкоимпактные
        high_impact_cards = [c for c in error_cards if c.impact > 0.5]
        low_impact_cards = [c for c in error_cards if c.impact <= 0.5]

        # Вычисляем средний utility_score
        avg_high_utility = (
            sum(c.utility_score for c in high_impact_cards) / len(high_impact_cards)
            if high_impact_cards else 0.0
        )
        avg_low_utility = (
            sum(c.utility_score for c in low_impact_cards) / len(low_impact_cards)
            if low_impact_cards else 0.0
        )

        # Вычисляем количество отрицательных utility_score среди высокоимпактных
        neg_utility_count = sum(1 for c in high_impact_cards if c.utility_score < 0)
        pos_utility_count = sum(1 for c in high_impact_cards if c.utility_score >= 0)

        # Копируем текущую конфигурацию
        old_config = dict(self.haq_ai.core_config)
        new_config = dict(old_config)

        reason = "No changes needed."

        # Правило 1: Если высокоимпактные ошибки чаще имеют отрицательный utility_score
        if high_impact_cards and neg_utility_count > pos_utility_count:
            # Повышаем csa_multiplier и r_min, чтобы быть чувствительнее к опасным тегам
            new_config["csa_multiplier"] = round(old_config.get("csa_multiplier", 1.5) + 0.2, 3)
            new_config["r_min"] = round(min(0.5, old_config.get("r_min", 0.2) + 0.05), 3)
            reason = "High impact errors with negative utility detected. Increasing CSA sensitivity."

        # Правило 2: Если ошибок мало (успешно обходятся), уменьшаем decay_speed_FACT,
        # чтобы ценные уроки (факты) жили дольше
        elif len(error_cards) < 3:
            new_config["decay_speed_FACT"] = round(max(0.05, old_config.get("decay_speed_FACT", 0.2) - 0.05), 3)
            reason = "Low error count. Extending lifetime of FACT cards."

        # Применяем конфигурацию
        self.haq_ai.apply_core_config(new_config)

        # Выводим логи в консоль
        print(f"\n[Nocturne Core Optimizer] Evolution Step Completed.")
        print(f" -> Reason: {reason}")
        print(f" -> High-impact cards analyzed: {len(high_impact_cards)} (Avg Utility: {avg_high_utility:.2f})")
        print(f" -> Low-impact cards analyzed: {len(low_impact_cards)} (Avg Utility: {avg_low_utility:.2f})")
        
        # Вывод изменившихся параметров
        changed = False
        for k in old_config:
            old_val = old_config[k]
            new_val = new_config[k]
            if old_val != new_val:
                print(f"   * Param '{k}': {old_val} -> {new_val}")
                changed = True
        if not changed:
            print("   * No parameter changes applied.")
        print()
