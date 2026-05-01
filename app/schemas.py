from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthResponse(BaseModel):
    status: str
    database: str
    redis: str
    celery: str


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: Optional[str] = Field(default=None, max_length=255)


class UserRead(ORMModel):
    id: str
    name: str
    email: Optional[str]
    created_at: datetime


class DeviceCreate(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    name: Optional[str] = Field(default=None, max_length=120)
    user_id: Optional[str] = Field(default=None, max_length=36)


class DeviceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    user_id: Optional[str] = Field(default=None, max_length=36)


class DeviceRead(ORMModel):
    id: str
    name: Optional[str]
    user_id: Optional[str]
    created_at: datetime


class MetricCreate(BaseModel):
    x: float
    y: float
    z: float
    recorded_at: Optional[datetime] = None


class MetricRead(ORMModel):
    id: str
    device_id: str
    recorded_at: datetime
    x: float
    y: float
    z: float


class AxisStatistics(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    count: int = 0
    sum: float = 0.0
    median: Optional[float] = None


class MetricsStatistics(BaseModel):
    x: AxisStatistics
    y: AxisStatistics
    z: AxisStatistics


class AnalysisWindow(BaseModel):
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class DeviceAnalysisResponse(BaseModel):
    device_id: str
    window: AnalysisWindow
    metrics: MetricsStatistics


class UserAnalysisResponse(BaseModel):
    user_id: str
    window: AnalysisWindow
    aggregated: MetricsStatistics
    devices: Dict[str, MetricsStatistics]


class AnalysisTaskResponse(BaseModel):
    task_id: str
    state: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
