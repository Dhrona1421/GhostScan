"""
Application configuration.

Settings are loaded from environment variables (see .env.example). Using
pydantic-settings gives us validation and typed access everywhere else in
the codebase instead of scattering os.environ calls around.
"""
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- General ---
    PROJECT_NAME: str = "GhostScan"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    # --- Security ---
    SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 8  # 8 hours
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    ALGORITHM: str = "HS256"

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

    # --- File storage ---
    UPLOAD_DIR: str = "/app/uploads"
    REPORT_DIR: str = "/app/reports"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
