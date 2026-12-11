"""
Application configuration.

Settings are loaded from environment variables (see .env.example). Using
pydantic-settings gives us validation and typed access everywhere else in
the codebase instead of scattering os.environ calls around.
"""
from typing import List
from urllib.parse import parse_qs, urlsplit

from pydantic import model_validator
from sqlalchemy.engine import make_url

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- General ---
    PROJECT_NAME: str = "GhostScan"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    # --- Security ---
    SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # fixed maximum session lifetime
    ALGORITHM: str = "HS256"
    # Opt-in for trusted preview proxies that consume the standard Authorization header.
    PREVIEW_AUTH_HEADER: bool = False

    # --- Database ---
    DATABASE_URL: str = (
        "postgresql+psycopg2://ghostscan:ghostscan@db:5432/ghostscan"
    )

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/2"

    # --- CORS ---
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # --- Rate limiting ---
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_STORAGE_URI: str = "memory://"

    # --- File storage ---
    UPLOAD_DIR: str = "/app/uploads"
    REPORT_DIR: str = "/app/reports"

    @model_validator(mode="after")
    def validate_environment(self):
        if self.ENVIRONMENT not in {"development", "testing", "production"}:
            raise ValueError("ENVIRONMENT must be development, testing, or production")
        if self.ENVIRONMENT != "production":
            return self
        errors = []
        if (len(self.SECRET_KEY) < 32 or len(set(self.SECRET_KEY)) < 12
                or self.SECRET_KEY == "CHANGE_ME_IN_PRODUCTION"):
            errors.append("SECRET_KEY must be a strong, unique secret of at least 32 characters")
        if self.PREVIEW_AUTH_HEADER:
            errors.append("PREVIEW_AUTH_HEADER is not permitted in production")
        if self.ALGORITHM != "HS256":
            errors.append("ALGORITHM must be HS256")
        try:
            db = make_url(self.DATABASE_URL)
            if (db.get_backend_name() != "postgresql" or not db.host or not db.username
                    or not db.password or db.password.lower() in {"ghostscan", "password", "postgres"}
                    or db.query.get("sslmode") != "verify-full"):
                errors.append("DATABASE_URL must use PostgreSQL with non-default credentials and sslmode=verify-full")
        except Exception:
            errors.append("DATABASE_URL is invalid")
        for field in ("REDIS_URL", "CELERY_BROKER_URL", "CELERY_RESULT_BACKEND"):
            try:
                parsed = urlsplit(getattr(self, field))
                options = parse_qs(parsed.query, keep_blank_values=True)
                if (parsed.scheme != "rediss" or not parsed.hostname or not parsed.password
                        or options.get("ssl_cert_reqs") != ["required"]
                        or options.get("ssl_check_hostname") != ["true"]):
                    errors.append(f"{field} must use authenticated TLS with certificate and hostname verification")
            except ValueError:
                errors.append(f"{field} is invalid")
        if not self.CORS_ORIGINS:
            errors.append("CORS_ORIGINS must contain at least one HTTPS origin")
        for origin in self.CORS_ORIGINS:
            try:
                parsed = urlsplit(origin)
                if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                        or parsed.path or parsed.query or parsed.fragment or parsed.hostname == "localhost"
                        or "*" in origin):
                    errors.append("CORS_ORIGINS must contain explicit HTTPS origins")
            except ValueError:
                errors.append("CORS_ORIGINS contains an invalid origin")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)


settings = Settings()
