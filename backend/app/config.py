"""Typed application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Lost & Found Detective API.

    Secrets are typed as SecretStr so they are never accidentally serialized
    in logs, error payloads, or API responses.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Lost & Found Detective API"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    cors_origins: str = Field(
        default="http://localhost:5173",
        description="Comma-separated list of allowed CORS origins.",
    )

    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    embed_model: str = "gemini-embedding-2"

    brevo_api_key: SecretStr | None = None
    brevo_sender_email: str = "noreply@campus-lost-found.edu"
    brevo_sender_name: str = "Lost & Found Detective"

    cron_secret: SecretStr | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]
        if self.app_env == "development":
            for dev_origin in (
                "http://localhost:5173",
                "http://localhost:5174",
                "http://127.0.0.1:5173",
                "http://127.0.0.1:5174",
            ):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
