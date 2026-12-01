import logging

from app.celery_app import app

logger = logging.getLogger(__name__)


@app.task(bind=True, max_retries=5, default_retry_delay=10)
def publish_event(self, topic: str, payload: dict):
    from app.pub_sub import PubSubClient

    try:
        with PubSubClient() as client:
            client.publish(topic, payload)
        logger.info("Published %s: %s", topic, payload)
    except Exception as exc:
        logger.error("Failed to publish %s, retrying: %s", topic, exc)
        raise self.retry(exc=exc, countdown=2**self.request.retries)
