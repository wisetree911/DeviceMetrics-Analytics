from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Device Metrics Analytics")
    api_prefix: str = os.getenv("API_PREFIX", "/api/v1")
    database_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./device_metrics.db",
    )
    celery_broker_url: str = os.getenv(
        "CELERY_BROKER_URL",
        "redis://127.0.0.1:6379/0",
    )
    celery_result_backend: str = os.getenv(
        "CELERY_RESULT_BACKEND",
        "redis://127.0.0.1:6379/1",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
