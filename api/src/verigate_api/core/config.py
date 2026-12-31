"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    verigate_env: str = "development"
    verigate_api_host: str = "0.0.0.0"
    verigate_api_port: int = 8000
    verigate_admin_token: str = "dev-admin-token"
    database_url: str = (
        "postgresql+asyncpg://verigate:verigate_dev_password@localhost:5432/verigate"
    )
    redis_url: str = "redis://localhost:6379/0"
    redis_analyze_queue: str = "verigate:queue:analyze_run"
    max_ingest_bytes: int = 25 * 1024 * 1024
    max_stacktrace_bytes: int = 16 * 1024
    github_token: str | None = None
    github_api_base_url: str = "https://api.github.com"
    verigate_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
