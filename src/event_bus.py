"""
EventBus — асинхронная шина событий для коммуникации между слоями AAF.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine

logger = logging.getLogger(__name__)


@dataclass
class Event:
    """Базовое событие EventBus."""

    event_type: str
    source: str
    payload: dict[str, Any]
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=lambda: datetime.now(timezone.utc).timestamp())
    priority: int = 5  # 0 (critical) — 9 (low)
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    reply_to: str | None = None

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "source": self.source,
            "priority": self.priority,
            "payload": self.payload,
            "correlation_id": self.correlation_id,
            "reply_to": self.reply_to,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        return cls(**data)


class EventBus:
    """Асинхронная шина событий с приоритетами."""

    def __init__(self, max_queue_size: int = 1000):
        self._subscribers: dict[str, list[tuple[int, str, Callable]]] = {}
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue(maxsize=max_queue_size)
        self._running = False
        self._task: asyncio.Task | None = None
        logger.info("EventBus initialized (max_queue_size=%d)", max_queue_size)

    async def start(self) -> None:
        """Запустить обработку очереди событий."""
        self._running = True
        self._task = asyncio.create_task(self._process_queue())
        logger.info("EventBus started")

    async def stop(self) -> None:
        """Остановить обработку."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("EventBus stopped")

    async def publish(self, event: Event) -> None:
        """Опубликовать событие в шину."""
        try:
            # priority_queue использует (priority, timestamp, event) для сортировки
            await self._queue.put((event.priority, event.timestamp, event))
            logger.debug("Published event: %s (id=%s)", event.event_type, event.event_id)
        except asyncio.QueueFull:
            logger.error("EventBus queue full! Dropping event: %s", event.event_type)

    async def subscribe(
        self, event_type: str, handler: Callable[[Event], Coroutine], priority: int = 5
    ) -> str:
        """Подписаться на тип событий. Возвращает subscription_id."""
        subscription_id = str(uuid.uuid4())
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append((priority, subscription_id, handler))
        # Сортируем по приоритету
        self._subscribers[event_type].sort(key=lambda x: x[0])
        logger.info("Subscribed to %s (subscription_id=%s)", event_type, subscription_id)
        return subscription_id

    async def unsubscribe(self, subscription_id: str) -> None:
        """Отписаться от событий."""
        for event_type in list(self._subscribers.keys()):
            self._subscribers[event_type] = [
                s for s in self._subscribers[event_type] if s[1] != subscription_id
            ]
            if not self._subscribers[event_type]:
                del self._subscribers[event_type]

    async def _process_queue(self) -> None:
        """Основной цикл обработки очереди."""
        while self._running:
            try:
                priority, timestamp, event = await asyncio.wait_for(
                    self._queue.get(), timeout=1.0
                )
                await self._dispatch(event)
                self._queue.task_done()
            except asyncio.TimeoutError:
                continue
            except Exception:
                logger.exception("Error processing event queue")

    async def _dispatch(self, event: Event) -> None:
        """Отправить событие подписчикам."""
        subscribers = self._subscribers.get(event.event_type, [])
        # Также отправляем на wildcard подписчиков
        wildcard_subscribers = self._subscribers.get("*", [])
        all_subscribers = subscribers + wildcard_subscribers

        for _, sub_id, handler in all_subscribers:
            try:
                await handler(event)
            except Exception:
                logger.exception(
                    "Error in subscriber handler (subscription_id=%s, event_type=%s)",
                    sub_id,
                    event.event_type,
                )
