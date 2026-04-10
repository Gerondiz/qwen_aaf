"""
qwen_aaf — Webhook server для приёма событий от bot_manager.
Заменяет прямое подключение к Telegram.
"""

import asyncio
import hashlib
import hmac
import logging
import os
import sys
from datetime import datetime, timezone

from aiohttp import web
from dotenv import load_dotenv

from src.event_bus import EventBus, Event

logger = logging.getLogger(__name__)


class WebhookHandler:
    """Обработчик входящих webhook от bot_manager."""

    def __init__(self, event_bus: EventBus, webhook_secret: str):
        self.event_bus = event_bus
        self.webhook_secret = webhook_secret

    def verify_signature(self, payload: str, signature: str) -> bool:
        """Верификация HMAC-SHA256 подписи webhook."""
        if not signature.startswith("sha256="):
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(f"sha256={expected}", signature)

    async def handle_event(self, request: web.Request) -> web.Response:
        """POST /webhook/v1/event"""
        try:
            body = await request.text()
            signature = request.headers.get("X-Signature", "")

            # Верификация подписи
            if self.webhook_secret and not self.verify_signature(body, signature):
                logger.warning("Invalid webhook signature from %s", request.remote)
                return web.json_response(
                    {"error": "Invalid signature"},
                    status=401,
                )

            import json

            data = json.loads(body)
            event_type = data.get("event_type", "unknown")
            bot_id = data.get("bot_id", "unknown")
            payload = data.get("payload", {})

            logger.info(
                "Webhook received: %s (bot=%s, user=%s)",
                event_type,
                bot_id,
                payload.get("username", "unknown"),
            )

            # Публикуем событие в EventBus
            event = Event(
                event_type=f"sensor.{event_type}",
                source="layer02.webhook",
                payload={
                    "bot_id": bot_id,
                    **payload,
                },
            )
            await self.event_bus.publish(event)

            return web.json_response(
                {
                    "status": "accepted",
                    "event_id": event.event_id,
                    "correlation_id": event.correlation_id,
                }
            )

        except json.JSONDecodeError:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        except Exception:
            logger.exception("Error processing webhook")
            return web.json_response({"error": "Internal error"}, status=500)

    async def handle_health(self, request: web.Request) -> web.Response:
        """GET /health"""
        return web.json_response(
            {
                "status": "healthy",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "uptime": "N/A",  # TODO: Track startup time
            }
        )

    async def handle_metrics(self, request: web.Request) -> web.Response:
        """GET /metrics"""
        return web.json_response(
            {
                "events_processed": 0,  # TODO: Track metrics
                "events_failed": 0,
                "active_subscribers": len(self.event_bus._subscribers),
            }
        )


async def create_app(event_bus: EventBus) -> web.Application:
    """Создать aiohttp приложение с webhook обработчиками."""
    webhook_secret = os.getenv("WEBHOOK_SECRET", "")
    handler = WebhookHandler(event_bus, webhook_secret)

    app = web.Application()
    app.router.add_post("/webhook/v1/event", handler.handle_event)
    app.router.add_get("/health", handler.handle_health)
    app.router.add_get("/metrics", handler.handle_metrics)

    logger.info("Webhook routes registered")
    return app


async def main():
    load_dotenv()

    logging.basicConfig(
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        level=logging.INFO,
    )

    logger.info("Starting qwen_aaf webhook server...")

    # Initialize EventBus
    event_bus = EventBus(max_queue_size=1000)
    await event_bus.start()

    # Subscribe to sensor events (для будущего Brain integration)
    async def on_sensor_message(event: Event):
        logger.info(
            "Sensor event: %s from bot=%s, user=%s",
            event.event_type,
            event.payload.get("bot_id"),
            event.payload.get("username"),
        )
        # TODO: Forward to Layer 03 (Brain) for processing

    await event_bus.subscribe("sensor.bot.message.received", on_sensor_message)

    # Create and run webhook server
    app = await create_app(event_bus)

    host = os.getenv("WEBHOOK_HOST", "0.0.0.0")
    port = int(os.getenv("WEBHOOK_PORT", "8000"))

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()

    logger.info("Webhook server listening on %s:%d", host, port)
    logger.info("Webhook URL: http://%s:%d/webhook/v1/event", host, port)

    try:
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        await runner.cleanup()
        await event_bus.stop()


if __name__ == "__main__":
    asyncio.run(main())
