import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-minimum-32-chars-long-xxx")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("CELERY_BROKER_URL", "redis://localhost:6379/0")
os.environ.setdefault("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
os.environ.setdefault("S3_ACCESS_KEY_ID", "minioadmin")
os.environ.setdefault("S3_SECRET_ACCESS_KEY", "minioadmin")

import pytest

from rate_limiter import limiter


@pytest.fixture(autouse=True)
def disable_rate_limiting():
    """Disable slowapi rate limiting during test executions."""
    limiter.enabled = False
    yield
    limiter.enabled = True
