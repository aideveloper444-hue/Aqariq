"""Application settings, loaded from environment variables (prefix AQARIQ_)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET = "dev-insecure-secret-change-me-dev-insecure-secret"  # nosec B105  # noqa: S105 - dev default, rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AQARIQ_", env_file=".env", extra="ignore")

    env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "Aqariq EstateAI API"
    api_prefix: str = "/api/v1"
    # Public origin of this API, used to build absolute URLs for files served from /static.
    public_base_url: str = "http://localhost:8000"

    database_url: str = "sqlite:///./aqariq.db"

    secret_key: str = _INSECURE_DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    trusted_hosts: list[str] = Field(default_factory=lambda: ["*"])

    # Auth hardening
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    otp_ttl_minutes: int = 10
    otp_max_attempts: int = 5
    # In development the OTP is logged to the console instead of being emailed/SMSed.
    otp_delivery: Literal["console", "smtp"] = "console"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@aqariq.ai"

    # Rate limiting (slowapi syntax). Use a redis:// URI in multi-instance deployments.
    rate_limit_storage: str = "memory://"
    rate_limit_default: str = "120/minute"
    rate_limit_auth: str = "10/minute"
    rate_limit_ai: str = "20/minute"

    # AI
    anthropic_api_key: str | None = None
    ai_model: str = "claude-opus-5-5"
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_max_tool_rounds: int = 6
    ai_max_tokens: int = 16000

    # Payments: "sandbox" activates plans without charging (dev/test only).
    payment_provider: Literal["sandbox", "disabled"] = "sandbox"

    max_request_bytes: int = 1_000_000

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.env in ("production", "staging"):
            if self.secret_key == _INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
                raise ValueError("AQARIQ_SECRET_KEY must be set to a random value of at least 32 chars")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not supported in production; use PostgreSQL")
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production")
            if self.payment_provider == "sandbox":
                raise ValueError("Sandbox payment provider cannot be used in production")
            if self.otp_delivery == "console":
                raise ValueError("Console OTP delivery cannot be used in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.env in ("production", "staging")


@lru_cache
def get_settings() -> Settings:
    return Settings()
