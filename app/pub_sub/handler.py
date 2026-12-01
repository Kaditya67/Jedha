import logging

logger = logging.getLogger(__name__)

TOPIC_HANDLERS = {}


def topic_handler(topic_pattern):
    def wrapper(func):
        if topic_pattern not in TOPIC_HANDLERS:
            TOPIC_HANDLERS[topic_pattern] = func
        return func

    return wrapper


def handle_message(topic, payload, envelope):
    logger.info("[PUBSUB] Received Topic: %s, Payload: %s", topic, payload)
    logger.info("[PUBSUB] Event Envelope: %s", envelope)

    topic_root = topic.split(".")[0]

    for pattern, handler in TOPIC_HANDLERS.items():
        pattern_root = pattern.split(".")[0]
        if topic_root == pattern_root:
            handler(payload, topic, envelope)
            return

    logger.warning("No handler found for topic %s, payload=%s", topic, payload)
