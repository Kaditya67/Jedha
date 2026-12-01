from pydantic_settings import SettingsConfigDict

from app.core.settings.app import AppSettings


class ProdAppSettings(AppSettings):
    docs_url: str | None = None
    redoc_url: str | None = None
    openapi_url: str | None = None

    model_config = SettingsConfigDict(
        env_file="prod.env",
        env_file_encoding="utf-8",
        extra="forbid",
        validate_assignment=True,
    )
