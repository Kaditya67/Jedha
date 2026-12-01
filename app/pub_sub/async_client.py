import json
import logging
from collections.abc import Awaitable, Callable

import aio_pika

from app.core.config import get_app_settings
from app.pub_sub.envelope import (
    build_event_envelope,
    decode_message,
    normalize_incoming_event,
)

logger = logging.getLogger(__name__)


class AsyncPubSubClient:
    def __init__(self):
        self._connection: aio_pika.RobustConnection | None = None
        self._channel: aio_pika.RobustChannel | None = None

    @property
    def _url(self) -> str:
        settings = get_app_settings()
        return (
            f"amqp://{settings.rabbitmq_user}:{settings.rabbitmq_password}"
            f"@{settings.rabbitmq_host}:{settings.rabbitmq_port}"
            f"/{settings.rabbitmq_vhost or '/'}"
        )

    async def _ensure_connection(self):
        if self._connection is None or self._connection.is_closed:
            self._connection = await aio_pika.connect_robust(self._url)
            self._channel = await self._connection.channel()

    async def close(self):
        try:
            if self._channel is not None and not self._channel.is_closed:
                await self._channel.close()
        except Exception:
            logger.exception("Error closing channel")
        try:
            if self._connection is not None and not self._connection.is_closed:
                await self._connection.close()
        except Exception:
            logger.exception("Error closing connection")
        self._channel = None
        self._connection = None

    async def connect(self):
        await self._ensure_connection()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def publish(self, topic: str, payload: dict):
        settings = get_app_settings()
        await self._ensure_connection()

        raw_message = json.dumps(payload)

        envelope = build_event_envelope(
            topic=topic,
            payload=payload,
            exchange=settings.pub_sub_exchange,
            routing_key=topic,
            queue="",
            size_bytes=len(raw_message.encode("utf-8")),
        )

        message = json.dumps(envelope)

        exchange = await self._channel.declare_exchange(
            settings.pub_sub_exchange,
            aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

        await exchange.publish(
            aio_pika.Message(
                body=message.encode("utf-8"),
                delivery_mode=aio_pika.DeliveryMode.NOT_PERSISTENT,
            ),
            routing_key=topic,
        )

    async def consume(
        self,
        topics: list[str],
        callback: Callable[[str, dict, dict], Awaitable[None]],
    ):
        settings = get_app_settings()
        self._connection = await aio_pika.connect_robust(self._url)
        channel = await self._connection.channel()

        await channel.set_qos(prefetch_count=50)

        queue_name = settings.rabbitmq_queue
        queue = await channel.declare_queue(queue_name, durable=True)

        exchange = await channel.declare_exchange(
            settings.pub_sub_exchange,
            aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

        for topic_pattern in topics:
            await queue.bind(exchange, routing_key=topic_pattern)

        logger.info(
            "[*] Listening on queue '%s' for topics %s",
            queue_name,
            topics,
        )

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                async with message.process(requeue=False):
                    try:
                        raw_payload, size_bytes = decode_message(message.body)

                        envelope = normalize_incoming_event(
                            raw_payload,
                            routing_key=message.routing_key,
                            exchange=settings.pub_sub_exchange,
                            queue=queue_name,
                            size_bytes=size_bytes,
                        )

                        await callback(
                            envelope["event_name"],
                            envelope["payload"],
                            envelope,
                        )

                    except Exception:
                        logger.exception("Error processing message")
