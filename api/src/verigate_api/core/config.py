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
    database_url: str = "postgresql+asyncpg://verigate:verigate_dev_password@localhost:5432/verigate"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()
