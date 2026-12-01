import json
import logging
import ssl

import pika

from app.core.config import get_app_settings
from app.pub_sub.envelope import (
    build_event_envelope,
    decode_message,
    normalize_incoming_event,
)

logger = logging.getLogger(__name__)


class PubSubClient:
    def __init__(self):
        self._connection = None
        self._channel = None

        settings = get_app_settings()

        credentials = pika.PlainCredentials(
            settings.rabbitmq_user,
            settings.rabbitmq_password,
        )

        if settings.rabbitmq_ssl:
            ssl_context = ssl.create_default_context()
            self.connection_params = pika.ConnectionParameters(
                host=settings.rabbitmq_host,
                port=settings.rabbitmq_port or 5671,
                virtual_host=settings.rabbitmq_vhost or "/",
                credentials=credentials,
                ssl_options=pika.SSLOptions(ssl_context),
                heartbeat=60,
                blocked_connection_timeout=300,
            )
        else:
            self.connection_params = pika.ConnectionParameters(
                host=settings.rabbitmq_host,
                port=settings.rabbitmq_port or 5672,
                virtual_host=settings.rabbitmq_vhost or "/",
                credentials=credentials,
                heartbeat=60,
                blocked_connection_timeout=300,
            )

    def _ensure_connection(self):
        if self._connection is None or self._connection.is_closed:
            self._connection = pika.BlockingConnection(self.connection_params)
            self._channel = self._connection.channel()

    def close(self):
        try:
            if self._channel is not None and self._channel.is_open:
                self._channel.close()
        except Exception:
            logger.exception("Error closing channel")
        try:
            if self._connection is not None and self._connection.is_open:
                self._connection.close()
        except Exception:
            logger.exception("Error closing connection")
        self._channel = None
        self._connection = None

    def connect(self):
        self._ensure_connection()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def publish(self, topic, payload):
        settings = get_app_settings()
        self._ensure_connection()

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

        self._channel.basic_publish(
            exchange=settings.pub_sub_exchange,
            routing_key=topic,
            body=message,
            properties=pika.BasicProperties(delivery_mode=1),
        )

    def consume(self, topics, callback):
        settings = get_app_settings()
        connection = pika.BlockingConnection(self.connection_params)
        channel = connection.channel()

        channel.basic_qos(prefetch_count=50)

        queue_name = settings.rabbitmq_queue

        def on_message(ch, method, properties, body):
            try:
                raw_payload, size_bytes = decode_message(body)

                envelope = normalize_incoming_event(
                    raw_payload,
                    routing_key=method.routing_key,
                    exchange=settings.pub_sub_exchange,
                    queue=queue_name,
                    size_bytes=size_bytes,
                )

                callback(
                    envelope["event_name"],
                    envelope["payload"],
                    envelope,
                )

                ch.basic_ack(delivery_tag=method.delivery_tag)

            except Exception:
                logger.exception("Error processing message")
                ch.basic_nack(
                    delivery_tag=method.delivery_tag,
                    requeue=False,
                )

        channel.basic_consume(
            queue=queue_name,
            on_message_callback=on_message,
        )

        logger.info(
            "[*] Listening on queue '%s' for topics %s",
            queue_name,
            topics,
        )

        channel.start_consuming()
