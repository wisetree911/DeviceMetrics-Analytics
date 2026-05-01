from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from statistics import median
from typing import DefaultDict, Dict, List, Optional, Tuple, Union

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db.models import Device, MetricRecord, User


AxisValue = Union[float, int, None]
AxisStatistics = Dict[str, AxisValue]
MetricTriple = Tuple[float, float, float]


def normalize_datetime(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def validate_window(
    start_at: Optional[datetime],
    end_at: Optional[datetime],
) -> Tuple[Optional[datetime], Optional[datetime]]:
    start = normalize_datetime(start_at)
    end = normalize_datetime(end_at)
    if start and end and start > end:
        raise ValueError("start_at must be less than or equal to end_at")
    return start, end


def _apply_window(
    stmt: Select,
    start_at: Optional[datetime],
    end_at: Optional[datetime],
) -> Select:
    if start_at is not None:
        stmt = stmt.where(MetricRecord.recorded_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(MetricRecord.recorded_at <= end_at)
    return stmt


def _empty_axis() -> AxisStatistics:
    return {
        "min": None,
        "max": None,
        "count": 0,
        "sum": 0.0,
        "median": None,
    }


def _build_axis(values: List[float]) -> AxisStatistics:
    if not values:
        return _empty_axis()

    return {
        "min": min(values),
        "max": max(values),
        "count": len(values),
        "sum": float(sum(values)),
        "median": float(median(values)),
    }


def build_statistics(rows: List[MetricTriple]) -> Dict[str, AxisStatistics]:
    axes = {"x": [], "y": [], "z": []}
    for x_value, y_value, z_value in rows:
        axes["x"].append(x_value)
        axes["y"].append(y_value)
        axes["z"].append(z_value)

    return {axis: _build_axis(values) for axis, values in axes.items()}


def ensure_user_exists(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise LookupError(f"user '{user_id}' not found")
    return user


def ensure_device_exists(db: Session, device_id: str) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise LookupError(f"device '{device_id}' not found")
    return device


def analyze_device(
    db: Session,
    device_id: str,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
) -> dict:
    start, end = validate_window(start_at, end_at)
    ensure_device_exists(db, device_id)

    stmt = select(MetricRecord.x, MetricRecord.y, MetricRecord.z).where(
        MetricRecord.device_id == device_id
    )
    rows = db.execute(_apply_window(stmt, start, end)).all()

    return {
        "device_id": device_id,
        "window": {
            "start_at": start,
            "end_at": end,
        },
        "metrics": build_statistics(rows),
    }


def analyze_user(
    db: Session,
    user_id: str,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
) -> dict:
    start, end = validate_window(start_at, end_at)
    ensure_user_exists(db, user_id)

    device_ids = db.scalars(select(Device.id).where(Device.user_id == user_id)).all()

    if not device_ids:
        empty_stats = build_statistics([])
        return {
            "user_id": user_id,
            "window": {
                "start_at": start,
                "end_at": end,
            },
            "aggregated": empty_stats,
            "devices": {},
        }

    stmt = select(
        MetricRecord.device_id,
        MetricRecord.x,
        MetricRecord.y,
        MetricRecord.z,
    ).where(MetricRecord.device_id.in_(device_ids))
    rows = db.execute(_apply_window(stmt, start, end)).all()

    per_device_rows: DefaultDict[str, List[MetricTriple]] = defaultdict(list)
    aggregated_rows: List[MetricTriple] = []

    for device_id, x_value, y_value, z_value in rows:
        triple = (x_value, y_value, z_value)
        per_device_rows[device_id].append(triple)
        aggregated_rows.append(triple)

    device_stats = {
        device_id: build_statistics(per_device_rows.get(device_id, []))
        for device_id in device_ids
    }

    return {
        "user_id": user_id,
        "window": {
            "start_at": start,
            "end_at": end,
        },
        "aggregated": build_statistics(aggregated_rows),
        "devices": device_stats,
    }
