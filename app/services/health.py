from __future__ import annotations

from typing import List, Optional
from urllib.parse import urlparse

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.tasks.celery_app import celery_app


def _backend_name(url: str) -> str:
    scheme = urlparse(url).scheme
    if scheme in {"redis", "rediss"}:
        return "redis"
    if scheme in {"memory", "cache+memory"}:
        return "memory"
    return scheme or "unknown"


def _redis_roles(settings) -> List[str]:
    roles: List[str] = []
    if _backend_name(settings.celery_broker_url) == "redis":
        roles.append("broker")
    if _backend_name(settings.celery_result_backend) == "redis":
        roles.append("result_backend")
    return roles


def _redis_url(settings) -> Optional[str]:
    for candidate in (settings.celery_broker_url, settings.celery_result_backend):
        if _backend_name(candidate) == "redis":
            return candidate
    return None


def _celery_worker_available() -> bool:
    inspect = celery_app.control.inspect(timeout=1)
    response = inspect.ping()
    return bool(response)


def build_health_response(db: Session) -> dict:
    settings = get_settings()

    database_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database_status = "unavailable"

    redis_roles = _redis_roles(settings)
    if not redis_roles:
        redis_status = "not_configured"
    else:
        try:
            redis_url = _redis_url(settings)
            if redis_url is None:
                raise RedisError("redis url is not configured")
            client = Redis.from_url(
                redis_url,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            client.ping()
            redis_status = "ok"
        except RedisError:
            redis_status = "unavailable"

    broker_name = _backend_name(settings.celery_broker_url)
    backend_name = _backend_name(settings.celery_result_backend)
    if broker_name == "redis" and backend_name == "redis" and redis_status == "ok":
        try:
            celery_status = "ok" if _celery_worker_available() else "unavailable"
        except Exception:
            celery_status = "unavailable"
    elif broker_name == "redis" and backend_name == "redis":
        celery_status = "unavailable"
    else:
        celery_status = "misconfigured"

    status = "ok"
    if (
        database_status != "ok"
        or redis_status == "unavailable"
        or celery_status != "ok"
    ):
        status = "degraded"

    return {
        "status": status,
        "database": database_status,
        "redis": redis_status,
        "celery": celery_status,
    }
