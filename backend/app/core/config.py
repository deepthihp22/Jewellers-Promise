"""Application configuration loaded strictly from server-side environment variables."""

from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server-side configuration for Jewelers Promise backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Jewelers Promise API"
    app_version: str = Field(default="0.1.0")
    app_env: str = Field(default="development")
    demo_mode: bool = Field(default=True)
    api_v1_prefix: str = Field(default="/api/v1")
    allowed_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")
    allowed_origin_regex: str = Field(default="")

    # Configurable GST & Fairness Policy (versioned, pending accountant/CBIC review)
    gst_policy_version: str = Field(default="policy v1: pending accountant/CBIC review")
    gst_rate_total: Decimal = Field(default=Decimal("0.03"))
    cgst_rate: Decimal = Field(default=Decimal("0.015"))
    sgst_rate: Decimal = Field(default=Decimal("0.015"))
    fairness_deduction_threshold_pct: Decimal = Field(default=Decimal("5.0"))
    fairness_gst_tolerance_inr: Decimal = Field(default=Decimal("1.00"))

    # Supabase / PostgreSQL (optional in local SQLite mode; mandatory for production cloud persistence)
    database_url: str = Field(default="")
    pg_pool_min_size: int = Field(default=1, ge=1, le=20)
    pg_pool_max_size: int = Field(default=10, ge=1, le=100)
    pg_pool_timeout_seconds: float = Field(default=5.0, gt=0.0)
    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    supabase_service_role_key: str = Field(default="")
    supabase_jwt_secret: str = Field(default="")
    supabase_storage_bucket: str = Field(default="jewelers-evidence")

    # Cryptographic signing (server-side only)
    ed25519_private_key_b64: str = Field(default="")
    signing_key_id: str = Field(default="jp-ed25519-v1")
    auth_token_secret: str = Field(default="")

    # Gold Rate Provider
    gold_rate_api_url: str = Field(default="")
    gold_rate_api_key: str = Field(default="")
    gold_rate_stale_minutes: int = Field(default=60)

    # QR & Upload Security
    qr_session_ttl_minutes: int = Field(default=30)
    max_upload_bytes: int = Field(default=8 * 1024 * 1024)  # 8 MB
    rate_limit_per_minute: int = Field(default=120)

    # Paths
    data_dir: Path = Field(default=Path(__file__).resolve().parents[2] / "data")
    uploads_dir: Path = Field(default=Path(__file__).resolve().parents[2] / "uploads")

    @model_validator(mode="after")
    def _enforce_production_demo_default(self):
        if (
            self.app_env.strip().lower() == "production"
            and "DEMO_MODE" not in os.environ
        ):
            self.demo_mode = False
        return self

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def postgres_configured(self) -> bool:
        return bool(self.database_url.strip())

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def db_mode(self) -> str:
        if self.postgres_configured:
            return "postgres"
        return "supabase" if self.supabase_configured else "sqlite"

    @property
    def gold_rate_api_configured(self) -> bool:
        return bool(self.gold_rate_api_url)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    return settings
