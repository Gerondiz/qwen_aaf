# qwen_aaf — Autonomous Agent Framework

Experimental framework для изучения и реализации AAF архитектуры на базе Qwen.

## Архитектура

```
bot_manager (Vercel)  ──webhook──>  qwen_aaf (webhook server)
                                          │
                                       EventBus
                                          │
                                    Layer 03 Brain
```

qwen_aaf **не подключается к Telegram напрямую** — все события приходят через webhook от bot_manager.

## Структура

```
src/
├── main.py              # Webhook server (aiohttp)
├── event_bus.py         # Async event bus
├── layer00_utils/       # Logger, WatchDog, Config, FS Tools
├── layer01_datastate/   # SQL + Vector + GraphRAG память
├── layer02_sensors/     # Webhook handler (получает события от bot_manager)
├── layer03_brain/       # Orchestrator + ReAct + Reflection
└── layer04_swarm/       # Sub-agents + Docker Sandbox
```

## Быстрый старт

```bash
pip install -r requirements.txt
cp .env.example .env
# Настройте WEBHOOK_SECRET (должен совпадать с bot_manager)
python -m src.main
```

## Webhook endpoints

| Endpoint | Method | Описание |
|----------|--------|----------|
| `/webhook/v1/event` | POST | Приём событий от bot_manager |
| `/health` | GET | Health check |
| `/metrics` | GET | Метрики системы |

## Документация

- [Спецификация архитектуры](project-specs/qwen_aaf__specs.md)
- [Контракт интеграции с bot_manager](project-specs/integration_contract.md)
