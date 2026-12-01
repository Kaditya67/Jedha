import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.core.config import get_app_settings

MODEL_KEYS = {"model", "event_type", "data"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_payload_data(payload: Any) -> Any:
    if isinstance(payload, dict) and MODEL_KEYS.issubset(payload.keys()):
        return payload.get("data")
    return payload


def _build_schema(payload: Any, payload_data: Any) -> dict[str, Any]:
    settings = get_app_settings()
    schema_type = "json" if isinstance(payload_data, (dict, list)) else "text"
    schema: dict[str, Any] = {"type": schema_type}
    if isinstance(payload, dict) and MODEL_KEYS.issubset(payload.keys()):
        schema["name"] = str(payload.get("model")).lower()
        schema["version"] = int(
            payload.get("event_version", settings.pub_sub_event_version)
        )
    return schema


def build_event_envelope(
    topic: str,
    payload: Any,
    exchange: str,
    routing_key: str,
    queue: str,
    size_bytes: int,
) -> dict[str, Any]:
    settings = get_app_settings()
    payload_data = _extract_payload_data(payload)
    event_name = topic
    event_version = settings.pub_sub_event_version
    producer = settings.pub_sub_producer
    occurred_at = None
    correlation_id = None

    if isinstance(payload, dict):
        producer = payload.get("producer", producer)
        correlation_id = payload.get("correlation_id")
        occurred_at = payload.get("occurred_at")

        if MODEL_KEYS.issubset(payload.keys()):
            event_name = f"{payload.get('model')}.{payload.get('event_type')}"
            event_version = int(payload.get("event_version", event_version))

    return {
        "event_id": str(uuid4()),
        "event_name": event_name,
        "event_version": event_version,
        "occurred_at": occurred_at or _now_iso(),
        "received_at": _now_iso(),
        "producer": producer,
        "correlation_id": correlation_id,
        "exchange": exchange,
        "routing_key": routing_key,
        "queue": queue,
        "payload": payload_data,
        "schema": _build_schema(payload, payload_data),
        "size_bytes": size_bytes,
    }


def normalize_incoming_event(
    raw_payload: Any,
    routing_key: str,
    exchange: str,
    queue: str,
    size_bytes: int,
) -> dict[str, Any]:
    if (
        isinstance(raw_payload, dict)
        and "event_id" in raw_payload
        and "event_name" in raw_payload
        and "payload" in raw_payload
        and "schema" in raw_payload
    ):
        event = dict(raw_payload)
        event.setdefault("received_at", _now_iso())
        event.setdefault("exchange", exchange)
        event.setdefault("routing_key", routing_key)
        event.setdefault("queue", queue)
        event.setdefault("size_bytes", size_bytes)
        return event

    return build_event_envelope(
        topic=routing_key,
        payload=raw_payload,
        exchange=exchange,
        routing_key=routing_key,
        queue=queue,
        size_bytes=size_bytes,
    )


def decode_message(body: bytes) -> tuple[Any, int]:
    size_bytes = len(body)
    text = body.decode("utf-8", errors="replace")
    try:
        return json.loads(text), size_bytes
    except json.JSONDecodeError:
        return text, size_bytes
