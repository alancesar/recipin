"""Runtime settings, read from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any, NamedTuple
from urllib.parse import urlsplit

from pydantic import AfterValidator, BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_commas(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


def _blank_to_none(value: Any) -> Any:
    """Docker Compose passes unset variables as empty strings."""
    return (value.strip() or None) if isinstance(value, str) else value


def _strip_slash(value: str | None) -> str | None:
    return value.rstrip("/") if value else value


CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_commas)]
OptionalText = Annotated[str | None, BeforeValidator(_blank_to_none)]
OptionalUrl = Annotated[OptionalText, AfterValidator(_strip_slash)]


def _postgres_url(value: SecretStr | None) -> SecretStr | None:
    if value and urlsplit(value.get_secret_value()).scheme not in ("postgres", "postgresql"):
        raise ValueError("RECIPES_DATABASE_URL must start with postgresql://")
    return value


DatabaseUrl = Annotated[SecretStr | None, BeforeValidator(_blank_to_none), AfterValidator(_postgres_url)]


class OidcConfig(NamedTuple):
    issuer: str
    client_id: str
    client_secret: str | None
    """Empty for a public client, which relies on PKCE alone."""
    public_url: str

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_url}/api/auth/callback"

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")


class Settings(BaseSettings):
    """``RECIPES_DB``, ``RECIPES_CORS_ORIGINS`` (comma-separated, none by default), ``HOST`` and ``PORT``.

    ``RECIPES_DATABASE_URL`` replaces the SQLite file in ``RECIPES_DB`` with a Postgres database.

    Login: ``RECIPES_OIDC_ISSUER``, ``RECIPES_OIDC_CLIENT_ID``, ``RECIPES_OIDC_CLIENT_SECRET``
    and ``RECIPES_PUBLIC_URL`` (the address people open the app at).
    """

    model_config = SettingsConfigDict(env_prefix="RECIPES_", hide_input_in_errors=True)

    db: str = "recipes.db"
    database_url: DatabaseUrl = None
    cors_origins: CommaSeparated = Field(default_factory=list)
    host: str = Field(default="127.0.0.1", validation_alias="HOST")
    port: int = Field(default=8000, validation_alias="PORT")
    oidc_issuer: OptionalUrl = None
    oidc_client_id: OptionalText = None
    oidc_client_secret: OptionalText = Field(default=None, repr=False)
    public_url: OptionalUrl = None

    @model_validator(mode="after")
    def _oidc_is_complete(self) -> Settings:
        """Half a configuration must stop the server, not leave it open without login."""
        if not (self.oidc_issuer or self.oidc_client_id or self.oidc_client_secret):
            return self
        required = ("oidc_issuer", "oidc_client_id", "public_url")
        missing = [f"RECIPES_{name.upper()}" for name in required if not getattr(self, name)]
        if missing:
            raise ValueError(f"login needs {', '.join(missing)}")
        for name in ("oidc_issuer", "public_url"):
            url = urlsplit(getattr(self, name))
            if url.scheme not in ("http", "https") or not url.netloc:
                raise ValueError(f"RECIPES_{name.upper()} must be an http(s) URL")
        return self

    @property
    def oidc(self) -> OidcConfig | None:
        """The login settings, or ``None`` when the app runs for a single local user."""
        if not (self.oidc_issuer and self.oidc_client_id and self.public_url):
            return None
        return OidcConfig(self.oidc_issuer, self.oidc_client_id, self.oidc_client_secret, self.public_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
