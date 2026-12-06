"""Application configuration loaded strictly from server-side environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server-side configuration for Jewelers Promise backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Jewelers Promise API"
    app_env: str = Field(default="development")
    demo_mode: bool = Field(default=True)
    api_v1_prefix: str = Field(default="/api/v1")
    allowed_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    # Supabase (optional in local demo mode; mandatory for production cloud persistence)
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

    # Lyzr Agent Studio (server-side only)
    lyzr_api_key: str = Field(default="")
    lyzr_api_url: str = Field(default="https://agent-prod.studio.lyzr.ai/v3/inference/chat/")
    lyzr_fairness_agent_id: str = Field(default="")
    lyzr_compliance_agent_id: str = Field(default="")
    lyzr_explainer_agent_id: str = Field(default="")

    # Gemini API (server-side only)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    # QR & Upload Security
    qr_session_ttl_minutes: int = Field(default=30)
    max_upload_bytes: int = Field(default=8 * 1024 * 1024)  # 8 MB
    rate_limit_per_minute: int = Field(default=120)

    # Paths
    data_dir: Path = Field(default=Path(__file__).resolve().parents[2] / "data")
    uploads_dir: Path = Field(default=Path(__file__).resolve().parents[2] / "uploads")

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def lyzr_configured(self) -> bool:
        return bool(self.lyzr_api_key)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def gold_rate_api_configured(self) -> bool:
        return bool(self.gold_rate_api_url)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    return settings
