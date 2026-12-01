import json
from pathlib import Path
from typing import List, Union
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "BUSY Inventory & Stock Control"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL_RAW: str = Field(
        default="postgresql://postgres:postgres@localhost:5434/inventory_db",
        validation_alias="DATABASE_URL",
    )

    @property
    def DATABASE_URL(self) -> str:
        url = self.DATABASE_URL_RAW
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

    SECRET_KEY: str = Field(..., description="Secret key for JWT (must be set in environment)")
    ALGORITHM: str = Field(default="HS256", description="JWT algorithm")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, description="Access token expiry minutes")


settings = Settings()
