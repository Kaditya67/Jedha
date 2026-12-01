import logging
import sys
from typing import Any

from loguru import logger
from pydantic import Field, PostgresDsn, SecretStr

from app.core.logging import InterceptHandler
from app.core.settings.base import BaseAppSettings


class AppSettings(BaseAppSettings):
    debug: bool = False
    docs_url: str = "/docs"
    openapi_prefix: str = ""
    openapi_url: str = "/openapi.json"
    redoc_url: str = "/redoc"
    title: str = "FastAPI example application"
    version: str = "0.0.0"

    database_url: PostgresDsn
    max_connection_count: int = 10
    min_connection_count: int = 10

    secret_key: SecretStr

    api_prefix: str = "/api"

    jwt_token_prefix: str = "JWT"

    allowed_hosts: list[str] = Field(default_factory=lambda: ["*"])
    allowed_cors_credentials: bool = False

    logging_level: int = logging.INFO
    loggers: tuple[str, str] = ("uvicorn.asgi", "uvicorn.access")

    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    rabbitmq_user: str = "dev"
    rabbitmq_password: str = "dev"
    rabbitmq_vhost: str = "dev_vhost"
    rabbitmq_queue: str = "app_events"
    rabbitmq_ssl: bool = False

    celery_broker_url: str = ""
    celery_result_backend: str = ""
    celery_result_expires: int = 86400
    celery_task_track_started: bool = False
    celery_enable_utc: bool = True
    celery_timezone: str = "Asia/Kolkata"
    celery_task_always_eager: bool = False

    pub_sub_exchange: str = "pub_sub_exchange"
    pub_sub_producer: str = "fastapi-template"
    pub_sub_event_version: int = 1
    pub_sub_topics: list[str] = Field(
        default_factory=lambda: ["#", "billing.#", "business.#"]
    )

    coruscant_url: str = Field(
        default="https://coruscant.myinfinitekart.xyz", alias="CORUSCANT_URL"
    )
    dantooine_url: str = Field(
        default="https://dantooine.myinfinitekart.xyz", alias="DANTOOINE_URL"
    )
    cache_backend: str = Field(default="memory", alias="CACHE_BACKEND")
    redis_url: str = Field(default="", alias="REDIS_URL")
    rate_limit_anon: str = "100/minute"
    rate_limit_user: str = "1000/minute"
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_api_keys_raw: str = Field(default="", alias="GEMINI_API_KEYS")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    gemini_models_pool: list[str] = Field(
        default=[
            "gemini-3.5-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.1-flash-lite",
        ],
        alias="GEMINI_MODELS_POOL",
    )

    @property
    def gemini_api_keys(self) -> list[str]:
        """
        Returns list of all configured Gemini API keys across multiple accounts.
        Supports comma-separated GEMINI_API_KEYS as well as legacy single GEMINI_API_KEY.
        """
        keys: list[str] = []
        if self.gemini_api_keys_raw:
            keys.extend(
                [k.strip() for k in self.gemini_api_keys_raw.split(",") if k.strip()]
            )
        if (
            self.gemini_api_key
            and self.gemini_api_key.strip()
            and self.gemini_api_key.strip() not in keys
        ):
            keys.append(self.gemini_api_key.strip())
        return keys

    @property
    def fastapi_kwargs(self) -> dict[str, Any]:
        return {
            "debug": self.debug,
            "docs_url": self.docs_url,
            "openapi_prefix": self.openapi_prefix,
            "openapi_url": self.openapi_url,
            "redoc_url": self.redoc_url,
            "title": self.title,
            "version": self.version,
        }

    def configure_logging(self) -> None:
        logging.getLogger().handlers = [InterceptHandler()]
        for logger_name in self.loggers:
            logging_logger = logging.getLogger(logger_name)
            logging_logger.handlers = [InterceptHandler(level=self.logging_level)]

        logger.configure(handlers=[{"sink": sys.stderr, "level": self.logging_level}])
