"""Application settings loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration.

    Every field can be overridden with a ``CV_MATCH_`` prefixed environment
    variable, for example ``CV_MATCH_DATABASE_URL=sqlite:///tmp/test.db``.
    """

    model_config = SettingsConfigDict(
        env_prefix="CV_MATCH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CV-Offer Match"
    version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False

    database_url: str = "sqlite:///data/app.db"
    upload_dir: Path = Path("data/uploads")
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    auto_seed: bool = True

    embedding_enabled: bool = True
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    skill_fuzzy_threshold: float = Field(default=0.88, ge=0.0, le=1.0)

    cors_origins: list[str] = ["*"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            if value.strip() == "*":
                return ["*"]
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("upload_dir", mode="before")
    @classmethod
    def resolve_upload_dir(cls, value: object) -> object:
        if isinstance(value, str):
            path = Path(value)
            if not path.is_absolute():
                path = PROJECT_ROOT / path
            return path
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def resolve_database_url(cls, value: object) -> object:
        if not isinstance(value, str) or not value.startswith("sqlite:///"):
            return value
        raw = value[len("sqlite:///") :]
        if not raw or raw == ":memory:" or raw.startswith("/"):
            return value
        return f"sqlite:///{PROJECT_ROOT / raw}"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


def get_settings() -> Settings:
    return Settings()
