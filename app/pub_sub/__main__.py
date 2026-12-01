import os

os.environ.setdefault("APP_ENV", "prod")

from app.core.config import get_app_settings
from app.pub_sub import PubSubClient, handle_message


def _start_consumer():
    settings = get_app_settings()
    client = PubSubClient()
    client.consume(settings.pub_sub_topics, handle_message)


if __name__ == "__main__":
    _start_consumer()
