import pytest
from pydantic import ValidationError

from app.core.config import Settings


def production(**overrides):
    config = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "example-test-only-not-a-real-secret-1234567890",
        "DATABASE_URL": "postgresql+psycopg2://user:verylongtestpassword@db.example.test/ghostscan?sslmode=verify-full",
        "REDIS_URL": "rediss://:temporary-test-password@redis.example.test:6379/0?ssl_cert_reqs=required&ssl_check_hostname=true",
        "CELERY_BROKER_URL": "rediss://:temporary-test-password@redis.example.test:6379/1?ssl_cert_reqs=required&ssl_check_hostname=true",
        "CELERY_RESULT_BACKEND": "rediss://:temporary-test-password@redis.example.test:6379/2?ssl_cert_reqs=required&ssl_check_hostname=true",
        "CORS_ORIGINS": ["https://app.example.test"],
    }
    config.update(overrides)
    return Settings(_env_file=None, **config)


def test_default_production_is_rejected(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, ENVIRONMENT="production")
    assert "SECRET_KEY" in str(exc.value)
    assert "DATABASE_URL" in str(exc.value)


def test_production_accepts_explicit_configuration():
    assert production().ENVIRONMENT == "production"


@pytest.mark.parametrize("overrides", [
    {"SECRET_KEY": "CHANGE_ME_IN_PRODUCTION"},
    {"DATABASE_URL": "postgresql://user:ghostscan@db/test?sslmode=verify-full"},
    {"DATABASE_URL": "postgresql://user:strongpass@db/test"},
    {"CELERY_BROKER_URL": "redis://redis:6379/1"},
    {"CELERY_BROKER_URL": "rediss://:secret@redis.example.test/1?ssl_cert_reqs=none&ssl_check_hostname=true"},
    {"CORS_ORIGINS": ["*"]},
    {"CORS_ORIGINS": ["https://app.example.test/path"]},
    {"CORS_ORIGINS": ["http://app.example.test"]},
    {"CORS_ORIGINS": []},
    {"ALGORITHM": "none"},
    {"PREVIEW_AUTH_HEADER": True},
    {"ENVIRONMENT": "prodution"},
])
def test_invalid_production_settings_fail(overrides):
    with pytest.raises(ValidationError):
        production(**overrides)


def test_validation_error_does_not_echo_secrets():
    secret = "never-print-this-password-value"
    with pytest.raises(ValidationError) as exc:
        production(SECRET_KEY=secret, CORS_ORIGINS=["*"])
    assert secret not in str(exc.value)


def test_production_startup_does_not_create_tables(db_session, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.config import settings
    from app.core.database import Base

    def unexpected_create(*args, **kwargs):
        raise AssertionError("production startup must not create schema")
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(Base.metadata, "create_all", unexpected_create)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
