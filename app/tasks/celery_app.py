from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.db.session import create_db_and_tables

settings = get_settings()

celery_app = Celery(
    "device_metrics_analytics",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    imports=("app.tasks.analysis_tasks",),
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    timezone="UTC",
)

create_db_and_tables()
