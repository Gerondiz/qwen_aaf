# qwen_aaf — Autonomous Agent Framework

## Цель
Изучение и реализация AAF архитектуры на базе Qwen CLI с созданием полноценной мульти-агентной системы.

## Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 04: Swarm (Мульти-агентная оркестрация)              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Sub-Agent 1  │  │ Sub-Agent 2  │  │ Sub-Agent N  │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
└─────────┼─────────────────┼─────────────────┼──────────────┘
          │                 │                 │
┌─────────┼─────────────────┼─────────────────┼──────────────┐
│  Layer 03: Brain (Оркестратор + ReAct Loop) │              │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐     │
│  │ Orchestrator│  │ ReAct Engine │  │ Reflection    │     │
│  └──────┬──────┘  └──────┬───────┘  └───────┬───────┘     │
└─────────┼────────────────┼──────────────────┼─────────────┘
          │                │                  │
┌─────────┼────────────────┼──────────────────┼─────────────┐
│  Layer 02: Sensors (Ввод/Вывод)                            │
│  ┌──────────┐  ┌──────────┐  ┌─────────┐  ┌────────────┐  │
│  │ Telegram │  │ Alice    │  │ CLI     │  │ Mic/Speak  │  │
│  └────┬─────┘  └────┬─────┘  └────┬────┘  └─────┬──────┘  │
└───────┼─────────────┼─────────────┼─────────────┼─────────┘
        │             │             │             │
┌───────┼─────────────┼─────────────┼─────────────┼─────────┐
│  Layer 01: DataState (Память + Состояние)                │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐    │
│  │ SQL      │  │ Vector   │  │ GraphRAG             │    │
│  │ (SQLite) │  │(ChromaDB)│  │ (NetworkX + Embed)   │    │
│  └────┬─────┘  └────┬─────┘  └──────────┬───────────┘    │
└───────┼─────────────┼───────────────────┼────────────────┘
        │             │                   │
┌───────┼─────────────┼───────────────────┼────────────────┐
│  Layer 00: Utils (Инфраструктура)                        │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐    │
│  │ Logger   │  │ WatchDog │  │ FS Tools / Config    │    │
│  └──────────┘  └──────────┘  └──────────────────────┘    │
└──────────────────────────────────────────────────────────┘
```

Все слои общаются через **EventBus** (асинхронная шина событий).

---

## EventBus

### Протокол сообщений

Каждое событие — это JSON-объект:

```python
class Event:
    event_id: str           # UUID v4
    timestamp: float        # Unix timestamp
    source: str             # "layer02.telegram", "layer03.brain", etc.
    event_type: str         # "message.received", "command.execute", "memory.store"
    priority: int           # 0 (critical) — 9 (low)
    payload: dict           # Данные события
    correlation_id: str     # UUID для отслеживания цепочек событий
    reply_to: str | None    # event_id на который отвечаем
```

### Шина событий

```python
class EventBus:
    async def publish(self, event: Event) -> None
    async def subscribe(self, event_type: str, handler: Callable, priority: int = 5) -> str
    async def unsubscribe(self, subscription_id: str) -> None
    async def request_response(self, event: Event, timeout: float = 30.0) -> Event
```

### Типы событий

| Префикс | Описание | Примеры |
|---------|----------|---------|
| `sensor.*` | События от Sensors | `sensor.message.received`, `sensor.voice.recorded` |
| `brain.*` | Команды от Brain | `brain.command.execute`, `brain.query.ask` |
| `memory.*` | Операции с памятью | `memory.store`, `memory.retrieve`, `memory.search` |
| `agent.*` | События субагентов | `agent.spawn`, `agent.result`, `agent.error` |
| `system.*` | Системные события | `system.start`, `system.shutdown`, `system.error` |

---

## Слои — Детальные спецификации

### Layer 00: Utils

**Компоненты:**
- `Logger` — структурированное логирование с уровнями (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- `WatchDog` — мониторинг здоровья системы (heartbeat, метрики, алерты)
- `ConfigManager` — загрузка конфигурации из YAML/ENV
- `FSManager` — безопасная работа с файловой системой (sandbox, whitelist)

**Интерфейс:**
```python
class Logger:
    def log(self, level: str, message: str, context: dict = None) -> None

class WatchDog:
    def heartbeat(self, component: str) -> None
    def check_health(self) -> dict  # {component: {status, last_heartbeat, metrics}}
    def alert(self, component: str, severity: str, message: str) -> None

class ConfigManager:
    def get(self, key: str, default: Any = None) -> Any
    def load(self, path: str) -> None

class FSManager:
    def read(self, path: str) -> bytes
    def write(self, path: str, data: bytes) -> None
    def is_allowed(self, path: str) -> bool
```

---

### Layer 01: DataState

**Тройная гибридная память:**

#### SQL (SQLite)
- Хранение: конфиги, логи, состояние агентов, история событий
- Схема: `events`, `agents`, `config`, `sessions`
- Интерфейс: async CRUD

#### Vector (ChromaDB)
- Хранение: семантическая память для RAG
- Фичи: семантическое чанкирование, re-ranking
- Интерфейс: `store(text, metadata)`, `search(query, top_k)`, `delete(ids)`

#### GraphRAG (NetworkX + Embeddings)
- Хранение: граф знаний (сущности + связи)
- Фичи: извлечение сущностей из текста, построение связей
- Интерфейс: `add_entity(name, type, props)`, `add_relation(src, tgt, type)`, `query(subgraph_pattern)`

**Глобальное состояние агента:**
```python
class AgentState:
    current_session: str
    context_window: list[dict]  # История диалога
    active_tasks: list[str]
    memory_summary: dict        # Статистика памяти
```

**Интерфейс:**
```python
class DataState:
    async def store(self, data_type: str, data: dict) -> str  # return id
    async def retrieve(self, data_type: str, id: str) -> dict
    async def search(self, query: str, mode: str = "vector") -> list[dict]
    async def graph_query(self, pattern: dict) -> list[dict]
    async def get_state(self) -> AgentState
    async def update_state(self, updates: dict) -> None
```

---

### Layer 02: Sensors

**Органы чувств агента:**

#### Webhook Handler (основной)
- Приём событий от bot_manager через HTTP webhook
- Верификация HMAC-SHA256 подписи
- Публикация событий в EventBus
- Health check и metrics endpoints

#### Telegram Sensor (будущее, через bot_manager)
- Управление ботами через bot_manager API
- Отправка сообщений через REST API
- Не требует прямого подключения к Telegram

#### Alice Sensor (будущее)
- Подключение через bot_manager API
- Обработка навыков через webhook

#### CLI Sensor (будущее)
- Ввод/вывод через терминал
- Поддержка интерактивных команд

**Интерфейс:**
```python
class WebhookHandler:
    async def handle_event(self, request) -> Response
    async def verify_signature(self, payload, signature) -> bool
    async def publish_to_bus(self, event_data) -> None

class Sensor:
    async def send_via_bot_manager(self, bot_id: str, chat_id: str, message: str) -> None
    async def get_messages(self, bot_id: str, limit: int = 50) -> list[dict]
```

---

### Layer 03: Brain

**Оркестратор + ReAct Loop:**

#### Orchestrator
- Приоритизация задач
- Маршрутизация событий между слоями
- Управление жизненным циклом

#### ReAct Engine
- Цикл: **Thought → Action → Observation → Thought...**
- Интеграция с LLM (Qwen API)
- Управление контекстом

#### Reflection
- Анализ качества решений
- Самосовершенствование
- Логирование паттернов

**Интерфейс:**
```python
class Brain:
    async def start(self) -> None
    async def process_event(self, event: Event) -> Event | None
    async def react_loop(self, goal: str) -> str
    async def reflect(self) -> dict

class Orchestrator:
    async def route_event(self, event: Event) -> None
    async def prioritize(self, events: list[Event]) -> list[Event]
    async def dispatch(self, event: Event, target_layer: str) -> None

class ReActEngine:
    def __init__(self, llm: LLMClient, memory: DataState)
    async def solve(self, goal: str, context: dict = None) -> str
    async def step(self) -> ReActStep  # Thought | Action | Observation
```

---

### Layer 04: Swarm

**Мульти-агентная оркестрация:**

#### Sub-Agent Manager
- Создание/удаление субагентов
- Распределение задач
- Мониторинг состояния

#### Docker Sandbox
- Изолированное выполнение кода
- Ограничение ресурсов (CPU, RAM, time)
- Безопасность (no network, read-only FS)

**Интерфейс:**
```python
class SwarmManager:
    async def spawn_agent(self, role: str, capabilities: list[str]) -> str  # return agent_id
    async def assign_task(self, agent_id: str, task: str) -> str  # return task_id
    async def get_result(self, task_id: str) -> dict
    async def kill_agent(self, agent_id: str) -> None
    async def list_agents(self) -> list[dict]

class DockerSandbox:
    async def execute(self, code: str, timeout: float = 30.0) -> ExecutionResult
    async def cleanup(self) -> None
```

---

## Security Model

### Защита токенов
- Токены хранятся в `.env` файле (не в репозитории)
- Шифрование чувствительных данных в БД (AES-256)
- Ротация токенов через bot_manager API

### FS Sandbox
- Whitelist директорий для чтения/записи
- Запрет доступа к системным файлам
- Логирование всех FS операций

### Rate Limiting
- Ограничение запросов к LLM (tokens/min)
- Ограничение отправки сообщений в Telegram
- Защита от бесконечных циклов

### Audit Log
- Все действия логируются с timestamp
- Корреляция событий через `correlation_id`
- Экспорт логов для анализа

---

## Конфигурация

```yaml
# config/default.yaml
aaf:
  layers:
    layer00:
      log_level: INFO
      watchdog_interval: 60
    layer01:
      sql_db: "sqlite:///data/aaf.db"
      vector_db: "data/chroma/"
      graph_enabled: true
    layer02:
      telegram:
        token_file: ".env"
        proxy: "working_proxies.txt"
      alice:
        enabled: false
      cli:
        enabled: true
    layer03:
      llm:
        provider: "qwen"
        model: "qwen-max"
        max_tokens: 4096
      react:
        max_iterations: 10
        timeout: 300
    layer04:
      docker:
        enabled: true
        image: "python:3.11-slim"
        timeout: 30
        memory_limit: "512m"
  event_bus:
    max_queue_size: 1000
    default_timeout: 30
```

---

## Roadmap

### Фаза 1: Core (текущая)
- [x] Спецификация архитектуры
- [ ] EventBus реализация
- [ ] Layer 00 (Logger, WatchDog, Config)
- [ ] Layer 01 (SQL + Vector memory)

### Фаза 2: Sensors + Brain
- [ ] Layer 02 (Telegram sensor)
- [ ] Layer 03 (Orchestrator + ReAct)
- [ ] Интеграция с Qwen LLM

### Фаза 3: Swarm
- [ ] Layer 04 (Sub-agent manager)
- [ ] Docker sandbox
- [ ] Мульти-агентные сценарии

### Фаза 4: Portfolio
- [ ] GitHub репозиторий
- [ ] Документация
- [ ] Демо с Telegram ботом

---

## Интеграция с bot_manager

qwen_aaf подключается к bot_manager через:
1. **Webhook** — bot_manager отправляет события в qwen_aaf
2. **API** — qwen_aaf запрашивает состояние ботов через REST API

```
bot_manager (Vercel)  ──webhook──>  qwen_aaf (Layer 02 Sensors)
                                       │
                                    EventBus
                                       │
                                   Layer 03 Brain
```
