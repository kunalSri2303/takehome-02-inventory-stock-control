import json
import secrets
from pathlib import Path
from typing import List, Literal, Union
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    APP_ENV: Literal["development", "production"] = Field(
        default="development",
        description="Runtime environment; production enables strict deployment validation.",
    )
    PROJECT_NAME: str = "BUSY Inventory & Stock Control"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL_RAW: str = Field(
        ...,
        validation_alias="DATABASE_URL",
        description="SQLAlchemy PostgreSQL connection URL supplied by the deployment environment",
        repr=False,
    )

    @property
    def DATABASE_URL(self) -> str:
        # Tolerate whitespace or quotes copied in with the value from a host dashboard.
        url = self.DATABASE_URL_RAW.strip().strip("'\"").strip()
        # Convert postgres:// or postgresql:// to postgresql+psycopg2:// for SQLAlchemy
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    CORS_ORIGINS_RAW: Union[str, List[str]] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ],
        validation_alias="CORS_ORIGINS",
    )

    @property
    def CORS_ORIGINS(self) -> List[str]:
        raw = self.CORS_ORIGINS_RAW
        if isinstance(raw, list):
            return raw
        if isinstance(raw, str):
            raw = raw.strip()
            if raw.startswith("[") and raw.endswith("]"):
                try:
                    return json.loads(raw)
                except Exception:
                    pass
            return [x.strip() for x in raw.split(",") if x.strip()]
        return []

    SECRET_KEY: str = Field(
        default="",
        description="JWT signing key; production requires at least 32 bytes and a diverse random value.",
        repr=False,
    )
    ALGORITHM: Literal["HS256"] = Field(default="HS256", description="JWT algorithm")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, description="Access token expiry minutes")

    @model_validator(mode="after")
    def validate_runtime_configuration(self) -> "Settings":
        if self.APP_ENV == "development":
            # Keep a missing development key out of source control and make it
            # process-local; restarting invalidates local sessions as expected.
            if not self.SECRET_KEY:
                self.SECRET_KEY = secrets.token_urlsafe(48)
            return self

        key_bytes = self.SECRET_KEY.encode("utf-8")
        if len(key_bytes) < 32:
            raise ValueError("Production SECRET_KEY must be configured with at least 32 bytes")
        if len(set(self.SECRET_KEY)) < 16:
            raise ValueError("Production SECRET_KEY must be a high-entropy random value")

        database = urlsplit(self.DATABASE_URL)
        if database.scheme not in {"postgres", "postgresql", "postgresql+psycopg2"}:
            raise ValueError("Production DATABASE_URL must use PostgreSQL")
        if not database.hostname or database.hostname.lower() in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ValueError("Production DATABASE_URL must point to a remote PostgreSQL host")

        origins = self.CORS_ORIGINS
        if not origins:
            raise ValueError("Production CORS_ORIGINS must list the frontend HTTPS origin")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):
                raise ValueError("Production CORS_ORIGINS must contain exact HTTPS origins")
        return self


settings = Settings()
