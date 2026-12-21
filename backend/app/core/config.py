"""Application settings, loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PASSWORD = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), extra="ignore", case_sensitive=False
    )

    app_name: str = "FeedForm Malawi"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: str = (
        f"postgresql+psycopg://feedform:{_PLACEHOLDER_PASSWORD}@localhost:5432/feedform"
    )
    cors_origins: str = "http://localhost:5173"
    default_currency: str = "MWK"
    reports_dir: str = "./reports_output"
    # Largest request body the API reads. The CSV import allows 1,000,000 bytes of file; this
    # leaves room above it so that the import can still explain its own limit.
    max_request_bytes: int = Field(default=1_500_000, ge=10_000, le=50_000_000)

    # Login (Phase 10B2b). The session cookie is marked Secure (HTTPS only) in production unless
    # this is set to false for a server that is reached over plain HTTP.
    session_cookie_secure: bool | None = None
    # Behind a reverse proxy every request seems to come from the proxy. Name the header the
    # proxy sets with the real address (Caddy: X-Forwarded-For); the last value in it is used,
    # because that is the one the trusted proxy added. Leave empty when not behind a proxy.
    client_ip_header: str = ""

    # Ask FeedForm (docs/ASK_FEEDFORM_PLAN.md). Off unless switched on; the app never needs it.
    assistant_enabled: bool = False
    # An OpenAI-compatible base address ending in /v1. HTTPS, or HTTP to this machine only.
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_timeout_seconds: float = Field(default=30, ge=1, le=120)

    @field_validator("assistant_enabled", "llm_timeout_seconds", mode="before")
    @classmethod
    def _blank_assistant_setting(cls, value: object, info: ValidationInfo) -> object:
        """docker-compose passes unset settings as empty text."""
        if isinstance(value, str) and not value.strip():
            return cls.model_fields[str(info.field_name)].default
        return value

    @field_validator("session_cookie_secure", mode="before")
    @classmethod
    def _blank_means_default(cls, value: object) -> object:
        """docker-compose passes ``SESSION_COOKIE_SECURE=`` (empty) when nobody set it; that means
        "use the default for this environment", not a value that cannot be read as true or false."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        """Accept provider-style URLs (postgres://, postgresql://) and use the psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        return value

    @field_validator("cors_origins")
    @classmethod
    def _refuse_any_origin(cls, value: str) -> str:
        """The API sends cookies to a development server on another origin (10B2c), which is only
        safe with an explicit list. A wildcard would let any website use a signed-in person."""
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list origins explicitly; '*' is not allowed")
        return value

    @model_validator(mode="after")
    def _reject_placeholder_secrets_in_production(self) -> "Settings":
        if self.app_env == "production" and _PLACEHOLDER_PASSWORD in self.database_url:
            raise ValueError("DATABASE_URL still contains the placeholder password")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cookie_secure(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.app_env == "production"

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
