"""Application settings, read from environment variables.

Every deployment-specific value (allowed origins, database, model directory...) comes from
the environment so the same image runs locally and in production.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LOCAL_DATABASE_URL = "postgresql+psycopg://iva:local-dev-only@localhost:5433/iva"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
        hide_input_in_errors=True,  # the input holds the secrets, and errors go to the logs
    )

    app_name: str = "Industrial Vision AI"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Comma-separated list in the environment, e.g. "http://localhost:5173,https://app.example.com"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    database_url: str = LOCAL_DATABASE_URL
    # Images go to this folder, or to a private Vercel Blob store when its token is given.
    storage_dir: Path = Path("/data/images")
    blob_read_write_token: SecretStr | None = None
    model_dir: Path = Path("/models/current")

    max_upload_mb: int = Field(default=10, ge=1)
    max_image_megapixels: int = Field(default=20, ge=1)
    # One analysis runs at a time; others wait this long before being told to retry.
    analysis_queue_seconds: float = Field(default=30, ge=0)
    # Limits of a public demonstration, 0 for none.
    analyses_per_client_hourly: int = Field(default=0, ge=0)
    analyses_total_daily: int = Field(default=0, ge=0)
    # Header where the host's proxy writes the visitor's address. Only name one that visitors
    # cannot forge; without it, the limit applies to the address that opened the connection.
    client_ip_header: str = ""
    # Inspections and their images are deleted after this delay. 0 keeps them forever.
    retention_days: int = Field(default=30, ge=0)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        """Hosting providers give postgres:// or postgresql:// URLs."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @model_validator(mode="after")
    def require_production_database(self) -> Self:
        if self.app_env == "production" and self.database_url == LOCAL_DATABASE_URL:
            raise ValueError("DATABASE_URL must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
