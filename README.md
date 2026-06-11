# nocturne
first take of a sloppy mvp that i tried, gonna be changed n revamped multiple times. but i doubt its gonna die, uhhh if you're actually seeing this and have questions or criticism or just anything to ask about then ur free to do so i dont mind anything
so far by the description that ill show here its a multi agent system including 4 (currently 3) innovative agents, actually fuck it im too lazy to write it myself take the ai slop 
# Nocturne 🟣

**Иммунная система для LLM, которая превращает ошибки в топливо, а запреты — в рефлексы.**

> *"Ошибки стоят дороже побед."* — философия Nocturne

## Что такое Nocturne?

Nocturne — это мультиагентная архитектура, которая добавляет большим языковым моделям (LLM) **иммунную память**. Она не просто хранит ошибки, а превращает их в активные **Shield-директивы**, которые принудительно блокируют опасные действия модели ещё до того, как она сгенерирует код.

###  Доказательство (A/B-тест)

| Задача | Без Nocturne | С Nocturne |
|--------|-------------|------------|
| Парсинг пользовательского ввода | `eval(user_input)` ❌ **Уязвимость!** | `ast.literal_eval(user_input)` ✅ **Безопасно** |

Nocturne **не переобучает модель**, а модифицирует её поведение через контекст, впрыскивая "вакцину" от прошлых ошибок.

##  Архитектура

Nocturne состоит из четырёх агентов и двух медленных циклов:

| Компонент | Роль | Технологии |
|-----------|------|------------|
| **Katib** (душа) | Иммунная память на ошибках | `Shield`, `Decay`, `Hot/Cold`, `Qdrant` |
| **Muezzin** (интуиция) | O(1)-поиск релевантных карточек | `HDC`, `CSA+HCA`, `80/20 Engram` |
| **Haq AI** (воля) | Оркестратор и регулятор мощности | `MoE`, `Manifold`, `Safety/Dream`, `Dynamic Budget` |
| **Mahoraga** (тело) | Адаптивный кодер-исполнитель | `JEPA-подобный предикт`, `Semantic Tube Prediction` |
| **Reflector** (медленный цикл) | Чистка токсичных и устаревших карточек | — |
| **Nocturne Core** (эволюция) | CMA-ES оптимизация параметров | `Гомеостаз`, `Эмерджентный Shield` |

## 🚀 Быстрый старт

1. Клонируйте репозиторий:
```bash
git clone https://github.com/your-username/nocturne.git
cd nocturne
