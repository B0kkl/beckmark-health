from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Beckmark Health API"
    environment: str = "development"
    database_url: str = "sqlite:///./beckmark_health.db"
    secret_key: str = (
        "development-only-change-this-secret-key-"
        "0123456789abcdef"
    )
    access_token_expire_minutes: int = 60
    cors_origins: str = (
        "http://localhost:5500,"
        "http://127.0.0.1:5500"
    )
    api_v1_prefix: str = "/api/v1"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> object:
        """Use psycopg 3 for Render PostgreSQL connection URLs."""
        if not isinstance(value, str):
            return value

        if value.startswith("postgres://"):
            return value.replace(
                "postgres://",
                "postgresql+psycopg://",
                1,
            )

        if value.startswith("postgresql://"):
            return value.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )

        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()