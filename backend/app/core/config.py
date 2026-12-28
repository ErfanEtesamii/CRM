"""Application settings, read from environment variables (see .env.example)."""
from functools import lru_cache
import uuid

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Faraz CRM"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://crm:crm@localhost:5432/crm"
    redis_url: str = "redis://localhost:6379/0"
    # Run background jobs inside the request (tests, single-process dev).
    jobs_inline: bool = False
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    default_tenant_id: uuid.UUID = uuid.UUID("018f0000-0000-7000-8000-000000000001")
    timezone: str = "Asia/Tehran"
    cors_origins: str = "http://localhost:3000"
    # Used in SMS text (proforma links); set to the public address in production.
    public_base_url: str = "http://localhost:3000"
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "crm"
    # Generated/uploaded files (imports, exports). Local volume for now, see DECISIONS D-026.
    storage_dir: str = "/tmp/faraz-crm-files"
    # embedded Order Sync engine (app/modules/ordersync): where it reaches this API, and its state folder
    ordersync_api_url: str = "http://backend:8000/api/v1/ordersync/didar"
    ordersync_data_dir: str = ""
    ordersync_python: str = ""      # interpreter with backend/ordersync/requirements.txt (empty = this one)
    telegram_bot_token: str = ""
    bale_bot_token: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    bale_api_base: str = "https://tapi.bale.ai"
    # Webhook path secret for /bots/{transport}/webhook/{secret}; empty = webhook disabled.
    bot_webhook_secret: str = ""
    seed_owner_email: str = "owner@farazhonar.com"
    seed_owner_password: str = "ChangeMe!2026"


@lru_cache
def get_settings() -> Settings:
    return Settings()
