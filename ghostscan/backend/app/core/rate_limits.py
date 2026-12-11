"""Shared SlowAPI limiter.

Production uses the already-validated TLS Redis endpoint so limits are shared
between API workers. Development/tests default to process-local memory unless
a storage URI is explicitly configured.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

storage_uri = (
    settings.REDIS_URL
    if settings.ENVIRONMENT == "production"
    else settings.RATE_LIMIT_STORAGE_URI
)

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=storage_uri,
    headers_enabled=True,
    default_limits=[],
    swallow_errors=False,
)
