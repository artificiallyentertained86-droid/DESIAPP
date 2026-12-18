"""Application settings, read only from environment variables (spec section 11, item 3)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-insecure-secret-change-before-deploying"

# Repository root: backend/app/core/config.py -> parents[3]
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    # Real environment variables win over the repository-root .env file.
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://desiplate:desiplate@localhost:5432/desiplate"

    # Sign-in (DECISIONS D2.1 to D2.4)
    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    otp_delivery: Literal["console", "smtp"] = "console"
    otp_ttl_minutes: int = 10
    otp_max_attempts: int = 5
    otp_cooldown_seconds: int = 60
    otp_max_per_hour: int = 5

    # Email delivery of sign-in codes when OTP_DELIVERY=smtp
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    # Day boundary for the diary when the app does not send a date (D3.13)
    app_timezone: str = "Asia/Karachi"

    # Vision model (D4.1). The model name is never hard-coded.
    vision_provider: Literal["fake", "anthropic"] = "fake"
    vision_model: str = ""
    anthropic_api_key: str = ""
    vision_timeout_seconds: float = 60
    scan_sync_wait_seconds: float = 12  # answer 202 after this (section 8: within 15 s)
    scans_per_day: int = 30

    # Meal photos (D4.6, D4.7)
    image_dir: Path = REPO_ROOT / "var" / "images"
    max_upload_mb: int = 10

    # Folders holding clinical config, prompts and schemas (spec section 1, rule 3)
    config_dir: Path = REPO_ROOT / "config"
    prompts_dir: Path = REPO_ROOT / "prompts"
    schemas_dir: Path = REPO_ROOT / "schemas"

    @model_validator(mode="after")
    def _refuse_unsafe_production(self) -> "Settings":
        if self.app_env == "production":
            if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET must be a strong secret (32+ characters) in production"
                )
            if self.otp_delivery == "console":
                raise ValueError("OTP_DELIVERY=console would print sign-in codes to the log")
            if self.vision_provider == "fake":
                raise ValueError("VISION_PROVIDER=fake gives the same answer for every photo")
        if self.vision_provider == "anthropic" and not (
            self.vision_model and self.anthropic_api_key
        ):
            raise ValueError("VISION_PROVIDER=anthropic needs VISION_MODEL and ANTHROPIC_API_KEY")
        if self.otp_delivery == "smtp" and not (self.smtp_host and self.smtp_from):
            raise ValueError("OTP_DELIVERY=smtp needs SMTP_HOST and SMTP_FROM")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
