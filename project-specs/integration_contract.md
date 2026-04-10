# Контракт взаимодействия: qwen_aaf ↔ bot_manager

## Обзор

Два проекта общаются через HTTP webhook. bot_manager — центральный хаб для управления ботами, qwen_aaf — интеллектуальное ядро которое обрабатывает события и принимает решения.

```
┌──────────────┐         webhook         ┌──────────────┐
│  bot_manager │  ──────────────────────> │   qwen_aaf   │
│  (Vercel)    │  <────────────────────── │  (Local/VPS) │
│              │   POST /api/bots/:id     │              │
└──────────────┘        /message          └──────────────┘
```

---

## 1. bot_manager → qwen_aaf (Event Webhook)

Когда бот получает сообщение, bot_manager отправляет событие в qwen_aaf.

### Endpoint

```
POST {AAF_WEBHOOK_URL}/event
```

### Headers

```
Content-Type: application/json
X-Signature: sha256=<hmac_signature>
X-Event-Type: bot.message.received
```

### Payload

```json
{
  "event_id": "uuid-v4",
  "timestamp": "2026-04-09T12:00:00.000Z",
  "event_type": "bot.message.received",
  "source": "bot_manager",
  "bot_id": "bot-uuid-here",
  "payload": {
    "chat_id": "123456789",
    "user_id": "987654321",
    "username": "username",
    "first_name": "Иван",
    "last_name": "Иванов",
    "text": "Какая сегодня погода?",
    "message_type": "text",
    "is_group": false,
    "group_id": null,
    "reply_to_message_id": null
  },
  "signature_input": {
    "event_id": "...",
    "timestamp": "...",
    "bot_id": "...",
    "payload": { ... }
  }
}
```

### Event Types

| Event Type | Описание | Payload поля |
|------------|----------|-------------|
| `bot.message.received` | Бот получил сообщение | `chat_id`, `user_id`, `username`, `text`, `message_type` |
| `bot.command.received` | Бот получил команду | `chat_id`, `user_id`, `command`, `args` |
| `bot.joined_group` | Бот добавлен в группу | `group_id`, `group_name`, `added_by` |
| `bot.left_group` | Бот удалён из группы | `group_id`, `group_name` |
| `bot.error` | Ошибка бота | `error_code`, `error_message`, `chat_id` |

### Верификация подписи

qwen_aaf верифицирует webhook:

```python
import hmac
import hashlib

def verify_signature(payload: str, signature: str, secret: str) -> bool:
    expected = hmac.new(
        secret.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature)
```

### Response

qwen_aaf отвечает сразу `200 OK`:

```json
{
  "status": "accepted",
  "event_id": "uuid-v4",
  "correlation_id": "correlation-uuid"
}
```

Или `400/401/500` при ошибке.

---

## 2. qwen_aaf → bot_manager (Command API)

AAF отправляет команды ботам через bot_manager API.

### Отправить сообщение

```
POST https://bot-manager.vercel.app/api/bots/{bot_id}/message
Authorization: Bearer {aaf_api_key}
Content-Type: application/json
```

**Request:**
```json
{
  "chat_id": "123456789",
  "text": "Сегодня погода будет солнечной, +25°C",
  "reply_to_message_id": null,
  "parse_mode": "markdown"
}
```

**Response:**
```json
{
  "success": true,
  "message_id": 12345,
  "sent_at": "2026-04-09T12:00:01.000Z"
}
```

### Получить историю сообщений

```
GET https://bot-manager.vercel.app/api/bots/{bot_id}/messages?limit=10&chat_id=123456789
Authorization: Bearer {aaf_api_key}
```

**Response:**
```json
{
  "messages": [
    {
      "id": "msg-uuid",
      "chat_id": "123456789",
      "user_id": "987654321",
      "username": "username",
      "direction": "INCOMING",
      "text": "Какая сегодня погода?",
      "timestamp": "2026-04-09T12:00:00.000Z"
    },
    {
      "id": "msg-uuid-2",
      "chat_id": "123456789",
      "direction": "OUTGOING",
      "text": "Сегодня погода будет солнечной, +25°C",
      "timestamp": "2026-04-09T12:00:01.000Z"
    }
  ],
  "total": 2,
  "has_more": false
}
```

### Получить статус бота

```
GET https://bot-manager.vercel.app/api/bots/{bot_id}
Authorization: Bearer {aaf_api_key}
```

**Response:**
```json
{
  "id": "bot-uuid",
  "name": "AAF Assistant",
  "type": "TELEGRAM",
  "enabled": true,
  "messageCount": 1234,
  "lastActivity": "2026-04-09T12:00:01.000Z"
}
```

---

## 3. EventBus → Event Mapping

Как события AAF маппятся на bot_manager API:

### AAF Event → bot_manager Command

```
Event: sensor.message.received (Layer 02)
  ↓ EventBus
Event: brain.command.execute (Layer 03)
  ↓ ReAct Engine
Event: brain.response.ready
  ↓ Layer 02
POST /api/bots/{bot_id}/message  →  bot_manager
```

### Пример полного цикла

```
1. Telegram User ──> bot_manager (webhook)
2. bot_manager ──POST /event──> qwen_aaf
3. qwen_aaf Layer 02 ──EventBus──> Layer 03 Brain
4. Brain (ReAct) ──> Обработка ──> Response
5. qwen_aaf ──POST /api/bots/:id/message──> bot_manager
6. bot_manager ──> Telegram API ──> Telegram User
```

---

## 4. Безопасность

### Аутентификация

| Направление | Метод |
|-------------|-------|
| bot_manager → qwen_aaf | HMAC-SHA256 подпись (shared secret) |
| qwen_aaf → bot_manager | Bearer token (API key) |

### Секреты

```
# qwen_aaf .env
BOT_MANAGER_API_KEY="sk_live_abc123..."
WEBHOOK_SECRET="shared-webhook-secret"

# bot_manager Vercel ENV
AAF_WEBHOOK_URL="https://my-aaf.local/webhook"
AAF_WEBHOOK_SECRET="shared-webhook-secret"
```

### Rate Limiting

- qwen_aaf → bot_manager: 60 req/min на бота
- bot_manager → qwen_aaf: 100 req/min (общий)

---

## 5. Error Handling

### HTTP Status Codes

| Код | Описание | Действие |
|-----|----------|----------|
| 200 | Успех | Ничего |
| 400 | Bad request | Логировать, не повторять |
| 401 | Unauthorized | Проверить секреты |
| 429 | Rate limited | Retry after `Retry-After` header |
| 500 | Server error | Retry с exponential backoff |
| 503 | Service unavailable | Retry с exponential backoff |

### Retry Policy

```python
# Exponential backoff
max_retries = 3
base_delay = 1  # секунды

for attempt in range(max_retries):
    try:
        response = await send_webhook(event)
        if response.status == 429:
            delay = int(response.headers.get("Retry-After", base_delay * 2**attempt))
            await asyncio.sleep(delay)
            continue
        break
    except ConnectionError:
        delay = base_delay * 2**attempt
        await asyncio.sleep(delay)
```

---

## 6. Monitoring

### Health Check

bot_manager может проверить здоровье qwen_aaf:

```
GET {AAF_WEBHOOK_URL}/health
```

**Response:**
```json
{
  "status": "healthy",
  "layers": {
    "layer00": "healthy",
    "layer01": "healthy",
    "layer02": "healthy",
    "layer03": "healthy",
    "layer04": "healthy"
  },
  "uptime": 86400,
  "timestamp": "2026-04-09T12:00:00.000Z"
}
```

### Metrics

qwen_aaf экспортирует метрики:

```
GET {AAF_WEBHOOK_URL}/metrics
```

**Response:**
```json
{
  "events_processed": 1234,
  "events_failed": 5,
  "avg_response_time_ms": 1500,
  "active_agents": 3,
  "memory_usage": {
    "sql_rows": 50000,
    "vector_embeddings": 10000,
    "graph_entities": 2000
  }
}
```

---

## 7. Версионирование

Все API endpoints поддерживают версионирование:

```
# bot_manager API
/api/v1/bots/:id/message

# qwen_aaf webhook
/webhook/v1/event
```

Текущая версия: **v1**

---

## 8. Тестовый сценарий

### Setup

1. Создать бота в bot_manager → `POST /api/bots`
2. Настроить webhook URL → `PATCH /api/bots/:id`
3. Запустить qwen_aaf с `WEBHOOK_SECRET`

### Test Flow

```bash
# 1. Пользователь пишет боту в Telegram
# 2. Telegram отправляет webhook в bot_manager
# 3. bot_manager отправляет событие в qwen_aaf
curl -X POST http://localhost:8000/webhook/v1/event \
  -H "Content-Type: application/json" \
  -H "X-Signature: sha256=test-signature" \
  -d '{
    "event_type": "bot.message.received",
    "bot_id": "test-bot-uuid",
    "payload": {
      "chat_id": "123456789",
      "user_id": "987654321",
      "username": "testuser",
      "text": "Привет!"
    }
  }'

# 4. qwen_aaf обрабатывает и отправляет ответ
curl -X POST http://bot-manager.local/api/v1/bots/test-bot-uuid/message \
  -H "Authorization: Bearer sk_test_abc123" \
  -H "Content-Type: application/json" \
  -d '{
    "chat_id": "123456789",
    "text": "Привет! Чем могу помочь?"
  }'
```
