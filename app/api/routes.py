from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Device, MetricRecord, User
from app.db.session import get_db
from app.schemas import (
    AnalysisTaskResponse,
    DeviceAnalysisResponse,
    DeviceCreate,
    DeviceRead,
    DeviceUpdate,
    HealthResponse,
    MetricCreate,
    MetricRead,
    UserAnalysisResponse,
    UserCreate,
    UserRead,
)
from app.services.analytics import (
    analyze_device,
    analyze_user,
    ensure_user_exists,
    normalize_datetime,
    validate_window,
)
from app.services.health import build_health_response
from app.tasks.analysis_tasks import analyze_device_task, analyze_user_task
from app.tasks.celery_app import celery_app

router = APIRouter()


def _http_404(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def _http_409(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _http_400(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def _normalize_window(
    start_at: Optional[datetime],
    end_at: Optional[datetime],
) -> Tuple[Optional[datetime], Optional[datetime]]:
    try:
        return validate_window(start_at, end_at)
    except ValueError as error:
        raise _http_400(str(error)) from error


@router.get("/health", response_model=HealthResponse)
def healthcheck(db: Session = Depends(get_db)):
    return build_health_response(db)


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    user = User(name=payload.name, email=payload.email)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise _http_409("user with this email already exists") from error

    db.refresh(user)
    return user


@router.get("/users/{user_id}", response_model=UserRead)
def get_user(user_id: str, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise _http_404(f"user '{user_id}' not found")
    return user


@router.post("/devices", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def create_device(payload: DeviceCreate, db: Session = Depends(get_db)):
    if db.get(Device, payload.id) is not None:
        raise _http_409(f"device '{payload.id}' already exists")

    if payload.user_id is not None:
        ensure_user_exists(db, payload.user_id)

    device = Device(id=payload.id, name=payload.name, user_id=payload.user_id)
    db.add(device)
    db.commit()
    db.refresh(device)
    return device


@router.get("/devices/{device_id}", response_model=DeviceRead)
def get_device(device_id: str, db: Session = Depends(get_db)):
    device = db.get(Device, device_id)
    if device is None:
        raise _http_404(f"device '{device_id}' not found")
    return device


@router.patch("/devices/{device_id}", response_model=DeviceRead)
def update_device(device_id: str, payload: DeviceUpdate, db: Session = Depends(get_db)):
    device = db.get(Device, device_id)
    if device is None:
        raise _http_404(f"device '{device_id}' not found")

    updates = payload.model_dump(exclude_unset=True)

    if "user_id" in updates and updates["user_id"] is not None:
        ensure_user_exists(db, updates["user_id"])

    for field, value in updates.items():
        setattr(device, field, value)

    db.commit()
    db.refresh(device)
    return device


@router.post(
    "/devices/{device_id}/metrics",
    response_model=MetricRead,
    status_code=status.HTTP_201_CREATED,
)
def create_metric(device_id: str, payload: MetricCreate, db: Session = Depends(get_db)):
    device = db.get(Device, device_id)
    if device is None:
        device = Device(id=device_id)
        db.add(device)
        db.flush()

    metric = MetricRecord(
        device_id=device_id,
        recorded_at=normalize_datetime(payload.recorded_at)
        or datetime.now(timezone.utc),
        x=payload.x,
        y=payload.y,
        z=payload.z,
    )
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return metric


@router.get("/devices/{device_id}/analysis", response_model=DeviceAnalysisResponse)
def get_device_analysis(
    device_id: str,
    start_at: Optional[datetime] = Query(default=None),
    end_at: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
):
    start, end = _normalize_window(start_at, end_at)
    try:
        return analyze_device(db, device_id=device_id, start_at=start, end_at=end)
    except LookupError as error:
        raise _http_404(str(error)) from error


@router.get("/users/{user_id}/analysis", response_model=UserAnalysisResponse)
def get_user_analysis(
    user_id: str,
    start_at: Optional[datetime] = Query(default=None),
    end_at: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
):
    start, end = _normalize_window(start_at, end_at)
    try:
        return analyze_user(db, user_id=user_id, start_at=start, end_at=end)
    except LookupError as error:
        raise _http_404(str(error)) from error


@router.post(
    "/analysis/devices/{device_id}",
    response_model=AnalysisTaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_device_analysis(
    device_id: str,
    start_at: Optional[datetime] = Query(default=None),
    end_at: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
):
    start, end = _normalize_window(start_at, end_at)
    if db.get(Device, device_id) is None:
        raise _http_404(f"device '{device_id}' not found")

    task = analyze_device_task.delay(
        device_id,
        start.isoformat() if start else None,
        end.isoformat() if end else None,
    )
    return {
        "task_id": task.id,
        "state": task.status,
    }


@router.post(
    "/analysis/users/{user_id}",
    response_model=AnalysisTaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_user_analysis(
    user_id: str,
    start_at: Optional[datetime] = Query(default=None),
    end_at: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
):
    start, end = _normalize_window(start_at, end_at)
    if db.get(User, user_id) is None:
        raise _http_404(f"user '{user_id}' not found")

    task = analyze_user_task.delay(
        user_id,
        start.isoformat() if start else None,
        end.isoformat() if end else None,
    )
    return {
        "task_id": task.id,
        "state": task.status,
    }


@router.get("/tasks/{task_id}", response_model=AnalysisTaskResponse)
def get_task_status(task_id: str):
    result = AsyncResult(task_id, app=celery_app)
    response = {
        "task_id": task_id,
        "state": result.status,
    }

    if result.successful():
        response["result"] = result.result
    elif result.failed():
        response["error"] = str(result.result)

    return response
