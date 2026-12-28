import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cors_origins_are_split_on_commas(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://app.example.com ,")

    settings = Settings()

    assert settings.cors_origins == ["http://localhost:5173", "https://app.example.com"]


def test_unknown_environment_is_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging-typo")

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_hosting_database_urls_use_the_installed_driver(monkeypatch, prefix):
    monkeypatch.setenv("DATABASE_URL", f"{prefix}user:pw@host/db")

    assert Settings().database_url == "postgresql+psycopg://user:pw@host/db"


def test_production_needs_an_explicit_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings()


def test_an_invalid_setting_does_not_reveal_the_secrets(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:s3cret@host/db")
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "vercel_blob_rw_store_s3cret")
    monkeypatch.setenv("RETENTION_DAYS", "-1")

    with pytest.raises(ValidationError) as error:
        Settings()

    assert "retention_days" in str(error.value)
    assert "s3cret" not in str(error.value)


def test_allowed_origin_receives_cors_headers(make_client):
    client = make_client(CORS_ORIGINS="https://app.example.com")

    response = client.options(
        "/health",
        headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://app.example.com"


def test_unknown_origin_gets_no_cors_headers(make_client):
    client = make_client(CORS_ORIGINS="https://app.example.com")

    response = client.get("/health", headers={"Origin": "https://evil.example.com"})

    assert "access-control-allow-origin" not in response.headers
