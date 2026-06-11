import datetime
import time
import numpy as np
from datetime import timezone
from core.datamodels import ContextCard, CardType
from services.katib import KatibMemoryManager
from services.muezzin import MuezzinEngine
from optimizer.nocturne_core import EvolutionaryOptimizer

# Цвета для красивого терминала
RED = "\033[91m"
GREEN = "\033[92m"
BLUE = "\033[94m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
RESET = "\033[0m"
BOLD = "\033[1m"

def run_diagnostics():
    print(f"{BOLD}{CYAN}=== ЗАПУСК ДИАГНОСТИКИ NOCTURNE CORE ==={RESET}\n")

    # 1. Инициализация компонентов
    katib = KatibMemoryManager()
    muezzin = MuezzinEngine(k_base=10, csa_multiplier=2.0, hca_multiplier=1.0)
    optimizer = EvolutionaryOptimizer()
    
    # Инициализируем матрицу ковариации единичной матрицей (нормальное состояние)
    optimizer.C = np.eye(4)
    optimizer.sigma = 0.5

    print(f"[{GREEN}OK{RESET}] Все модули системы успешно инициализированы.")

    # 2. Наполнение памяти Katib тестовыми шрамами
    now = datetime.datetime.now(timezone.utc)
    
    # Карта жесткого ограничения (должна автоматически заморозиться)
    constraint_card = ContextCard(
        card_type=CardType.CONSTRAINT,
        tags=["#1с", "#fifo"],
        content="КРИТИЧЕСКОЕ ТАБУ: При парсинге регистров 1С всегда проверять выборку на пустые значения перед вызовом FIFO алгоритма!",
        created_at=now,
        last_used_at=now
    )
    
    # Карта недавней ошибки
    error_card = ContextCard(
        card_type=CardType.ERROR,
        tags=["#asyncio", "#python"],
        content="RuntimeError: Task attached to a different loop. Забыл прокинуть loop в асинхронный клиент Playwright.",
        priority_weight=1.0,
        created_at=now,
        last_used_at=now
    )

    # Добавляем в менеджер
    katib.add_card(constraint_card)
    katib.add_card(error_card)
    
    print(f"[{GREEN}OK{RESET}] В память Katib загружены тестовые инциденты.")
    
    # Проверяем инвариант заморозки
    active_cards = katib.get_active_cards()
    print(f"\n{BOLD}Проверка реестра Катиба (Всего карт: {len(active_cards)}):{RESET}")
    for card in active_cards:
        status = f"{BLUE}[FROZEN]{RESET}" if card.is_frozen else f"{YELLOW}[DECAYABLE]{RESET}"
        print(f"  - Тип: {card.card_type.name} {status} | Вес: {card.priority_weight:.2f} | Теги: {card.tags}")

    # 3. Тестируем фильтрацию Муэдзина
    print(f"\n{BOLD}Сценарий: Махораге прилетел таск с тегами ['#1с', '#v8']{RESET}")
    current_task_tags = ["#1с", "#v8"]
    
    # Прогоняем через контекстный движок (лимит буфера памяти - 2000 токенов)
    context_pool = muezzin.filter_context(active_cards, current_tags=current_task_tags, max_tokens=2000)
    
    print(f"[{GREEN}OK{RESET}] Muezzin отфильтровал пул памяти для промпта:")
    for i, card in enumerate(context_pool, 1):
        print(f"    {i}. {CYAN}{card.tags}{RESET} -> {card.content[:60]}...")

    # 4. Симуляция паники и проверка предохранителя Manifold Hyperconnection
    print(f"\n{BOLD}Сценарий: Симуляция критического сбоя. Раздуваем матрицу ковариации...{RESET}")
    
    # Симулируем "спокойное" состояние
    pulse = optimizer.check_manifold_trigger(tau=1.0, T=0.1)
    print(f"  [Спокойствие] P_Shield: {pulse['p_shield']:.4f} | Статус Shield: {pulse['shield_active']}")
    
    # Раздуваем дисперсию (матрицу ковариации) — имитируем панику алгоритма
    optimizer.C = np.eye(4) * 8.5  # Увеличиваем диагональные элементы
    optimizer.sigma = 1.2          # Растет глобальный шаг поиска
    
    pulse_panic = optimizer.check_manifold_trigger(tau=1.0, T=0.1)
    print(f"  [ПАНИКА]      Tr(C): {np.trace(optimizer.C):.2f} | P_Shield: {pulse_panic['p_shield']:.4f}")
    
    if pulse_panic['shield_active']:
        print(f"  {BOLD}{RED}[!] АВАРИЙНЫЙ ПРОТОКОЛ АКТИВИРОВАН: MANIFOLD SHIELD TRIGGERED]{RESET}")
    else:
        print(f"  {YELLOW}[ALERT] Предохранитель не сработал. Проверь формулу!{RESET}")

    # 5. Тестируем временное линейное угасание памяти (Decay)
    print(f"\n{BOLD}Сценарий: Применяем линейный износ памяти (decay_rate = 0.5){RESET}")
    katib.apply_decay(current_time=now, decay_rate=0.5)
    
    after_decay_cards = katib.get_active_cards()
    print(f"После износа осталось карт в реестре: {len(after_decay_cards)}")
    for card in after_decay_cards:
        print(f"  - Тип: {card.card_type.name} | Текущий вес: {card.priority_weight:.2f}")
        
    print(f"\n{BOLD}{GREEN}=== ДИАГНОСТИКА УСПЕШНО ЗАВЕРШЕНА ==={RESET}")

if __name__ == "__main__":
    run_diagnostics()
