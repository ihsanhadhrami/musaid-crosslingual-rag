"""Runtime settings, read from environment variables (and `.env` in local dev)."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App database (Postgres + pgvector)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "musaid"
    postgres_user: str = "musaid"
    postgres_password: SecretStr = SecretStr("musaid")

    # Langfuse (self-hosted)
    langfuse_host: str = "http://localhost:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    # Query translation (Phase 4): DeepSeek, OpenAI-compatible API
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_base_url: str = "https://api.deepseek.com"

    # Service (Phase 6)
    musaid_root: str = ""  # folder that holds data/; default: the repository
    musaid_store: Literal["memory", "pgvector"] = "memory"
    musaid_generator: str = "deepseek-flash"
    musaid_translation_prompt: str = "v2-glossary"
    musaid_metadata_filter: bool = True
    musaid_rate_per_minute: int = 10
    musaid_daily_usd: float = 1.0
    musaid_behind_proxy: bool = False
    musaid_feedback_path: str = "data/feedback/feedback.jsonl"
    musaid_frontend_dist: str = "frontend/dist"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
