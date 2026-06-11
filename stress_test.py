import datetime
from datetime import timezone
from core.datamodels import ContextCard, CardType
from services.katib import KatibMemoryManager
from services.muezzin import MuezzinEngine

def run_stress_test():
    print("====== 🚨 ЗАПУСК СТРЕСС-ТЕСТА KATIB & MUEZZIN 🚨 ======\n")
    
    katib = KatibMemoryManager()
    muezzin = MuezzinEngine(k_base=10, csa_multiplier=2.0, hca_multiplier=1.0)
    now = datetime.datetime.now(timezone.utc)

    # ----------------------------------------------------
    # ТЕСТ 1: Пустые данные и деление на ноль
    # ----------------------------------------------------
    print("Тест 1: Проверка пустых строк и пустых тегов...")
    try:
        empty_card = ContextCard(
            card_type=CardType.ERROR,
            tags=[],
            content="",  # Длина 0! Проверяем логарифм math.log(math.e + 0)
            created_at=now
        )
        katib.add_card(empty_card)
        # Проверяем скоринг пустой карты
        muezzin.filter_context([empty_card], current_tags=[], max_tokens=1000)
        print("  -> [УСПЕХ] Пустая карта не вызвала ZeroDivisionError или ValueError.")
    except Exception as e:
        print(f"  -> [КРАШ] Тест 1 упал: {e}")

    # ----------------------------------------------------
    # ТЕСТ 2: Экстремальный Token Overflow (Микро-контекст)
    # ----------------------------------------------------
    print("\nТест 2: Забивание микро-контекста огромными картами...")
    katib.cards.clear() # Чистим память перед тестом (исправлено с storage.clear())
    
    # Создаем 5 очень жирных карт
    for i in range(5):
        huge_card = ContextCard(
            card_type=CardType.ERROR,
            tags=["#leak"],
            content="ДАННЫЕ " * 1000, # Очень длинный текст
            created_at=now
        )
        katib.add_card(huge_card)
        
    try:
        # Заставляем Муэдзина втиснуть этот гигабайт в микроскопический лимит токенов (50 токенов)
        # Напоминаю: бюджет памяти — 20% от max_tokens (то есть всего 10 токенов!)
        pool = muezzin.filter_context(katib.get_active_cards(), current_tags=["#leak"], max_tokens=50)
        print(f"  -> [УСПЕХ] Муэдзин отфильтровал пул. Взято карт: {len(pool)}.")
        # Проверяем, что размер взятых карт не превысил лимит в 10 токенов
        for card in pool:
            estimated_tokens = max(1, len(card.content) // 4)
            print(f"     Размер выбранной карты: {estimated_tokens} токенов (Лимит буфера: 10)")
    except Exception as e:
        print(f"  -> [КРАШ] Тест 2 упал: {e}")

    # ----------------------------------------------------
    # ТЕСТ 3: Ядерный износ (Hyper-Decay)
    # ----------------------------------------------------
    print("\nТест 3: Проверка выживаемости под жестким Decay...")
    katib.cards.clear() # Чистим память перед тестом (исправлено с storage.clear())
    
    frozen_rule = ContextCard(
        card_type=CardType.CONSTRAINT,
        tags=["#secure"],
        content="НЕЛЬЗЯ УДАЛЯТЬ МЕНЯ",
        created_at=now
    )
    mortal_error = ContextCard(
        card_type=CardType.ERROR,
        tags=["#trash"],
        content="Я умру через секунду",
        created_at=now
    )
    
    katib.add_card(frozen_rule)
    katib.add_card(mortal_error)
    
    # Применяем износ, который гарантированно уничтожит всё живое (уменьшаем вес на 10.0)
    katib.apply_decay(now, decay_rate=10.0)
    
    remaining = katib.get_active_cards()
    print(f"  -> Осталось карт в памяти после выжигания: {len(remaining)}")
    for card in remaining:
        print(f"     Выжившая карта: {card.card_type.name} | Вес: {card.priority_weight}")
        
    if len(remaining) == 1 and remaining[0].card_type == CardType.CONSTRAINT:
        print("  -> [УСПЕХ] Обычные карты стерты, замороженное правило выжило.")
    else:
        print("  -> [КРАШ] Замороженная карта была удалена или смертная карта выжила!")

    print("\n====== 🔥 СТРЕСС-ТЕСТ ЗАВЕРШЕН ======")

if __name__ == "__main__":
    run_stress_test()
