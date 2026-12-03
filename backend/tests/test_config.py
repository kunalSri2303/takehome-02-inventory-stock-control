import secrets

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def production_settings(**overrides):
    values = {
        "_env_file": None,
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql://inventory.internal:5432/inventory",
        "SECRET_KEY": secrets.token_urlsafe(48),
        "CORS_ORIGINS": "https://inventory.example.com",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_requires_a_strong_signing_key():
    for key in ("", "short-key"):
        with pytest.raises(ValidationError, match="at least 32 bytes") as exc:
            production_settings(SECRET_KEY=key)
        assert "short-key" not in str(exc.value)
    with pytest.raises(ValidationError, match="high-entropy"):
        production_settings(SECRET_KEY="x" * 48)


def test_production_requires_postgresql_on_a_non_loopback_host():
    with pytest.raises(ValidationError, match="must use PostgreSQL"):
        production_settings(DATABASE_URL="sqlite:///inventory.db")
    with pytest.raises(ValidationError, match="remote PostgreSQL host"):
        production_settings(DATABASE_URL="postgresql://localhost:5432/inventory")


def test_database_url_ignores_pasted_whitespace_and_quotes():
    url = "postgresql://user:pw@db.example.com:5432/postgres?sslmode=require"
    for raw in (f" {url} ", f"'{url}'", f'"{url}"\n'):
        settings = production_settings(DATABASE_URL=raw)
        assert settings.DATABASE_URL == url.replace("postgresql://", "postgresql+psycopg2://", 1)


@pytest.mark.parametrize(
    "origins",
    ["", "*", "http://inventory.example.com", "https://inventory.example.com/path"],
)
def test_production_requires_exact_https_cors_origins(origins):
    with pytest.raises(ValidationError, match="exact HTTPS origins|must list"):
        production_settings(CORS_ORIGINS=origins)


def test_production_accepts_secure_runtime_configuration():
    config = production_settings()
    assert config.APP_ENV == "production"
    assert len(config.SECRET_KEY.encode("utf-8")) >= 32
    assert config.CORS_ORIGINS == ["https://inventory.example.com"]


def test_development_generates_an_ephemeral_key_when_missing():
    first = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://localhost/inventory",
        SECRET_KEY="",
    )
    second = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://localhost/inventory",
        SECRET_KEY="",
    )
    assert len(first.SECRET_KEY.encode("utf-8")) >= 32
    assert first.SECRET_KEY != second.SECRET_KEY
