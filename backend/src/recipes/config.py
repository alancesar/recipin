"""Runtime settings, read from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

from pydantic import BeforeValidator, Field
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_commas(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_commas)]


class Settings(BaseSettings):
    """``RECIPES_DB``, ``RECIPES_CORS_ORIGINS`` (comma-separated), ``HOST`` and ``PORT``."""

    model_config = SettingsConfigDict(env_prefix="RECIPES_")

    db: str = "recipes.db"
    cors_origins: CommaSeparated = Field(default_factory=lambda: ["*"])
    host: str = Field(default="127.0.0.1", validation_alias="HOST")
    port: int = Field(default=8000, validation_alias="PORT")


@lru_cache
def get_settings() -> Settings:
    return Settings()
