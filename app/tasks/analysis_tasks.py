from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.db.session import get_session_factory
from app.services.analytics import analyze_device, analyze_user
from app.tasks.celery_app import celery_app


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if value is None:
        return None
    return datetime.fromisoformat(value)


@celery_app.task(name="analysis.device")
def analyze_device_task(
    device_id: str,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
):
    session = get_session_factory()()
    try:
        return analyze_device(
            session,
            device_id=device_id,
            start_at=_parse_datetime(start_at),
            end_at=_parse_datetime(end_at),
        )
    finally:
        session.close()


@celery_app.task(name="analysis.user")
def analyze_user_task(
    user_id: str,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
):
    session = get_session_factory()()
    try:
        return analyze_user(
            session,
            user_id=user_id,
            start_at=_parse_datetime(start_at),
            end_at=_parse_datetime(end_at),
        )
    finally:
        session.close()
