from __future__ import annotations

from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _device_id() -> str:
    return f"device-{uuid4().hex[:8]}"


def _email() -> str:
    return f"{uuid4().hex[:8]}@example.com"


def _parse_api_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_device_and_user_analytics_flow(monkeypatch):
    device_id = _device_id()
    email = _email()

    monkeypatch.setattr(
        "app.api.routes.analyze_device_task.delay",
        lambda *args, **kwargs: SimpleNamespace(id="task-device-1", status="PENDING"),
    )
    monkeypatch.setattr(
        "app.api.routes.AsyncResult",
        lambda task_id, app: SimpleNamespace(
            status="PENDING",
            successful=lambda: False,
            failed=lambda: False,
            result=None,
        ),
    )

    with TestClient(app) as client:
        user_response = client.post(
            "/api/v1/users",
            json={"name": "Alice", "email": email},
        )
        assert user_response.status_code == 201
        user_id = user_response.json()["id"]

        device_response = client.post(
            "/api/v1/devices",
            json={"id": device_id, "name": "Tracker #1", "user_id": user_id},
        )
        assert device_response.status_code == 201

        metrics = [
            {"x": 1.0, "y": 2.0, "z": 3.0, "recorded_at": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()},
            {"x": 4.0, "y": 5.0, "z": 6.0, "recorded_at": datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat()},
            {"x": 7.0, "y": 8.0, "z": 9.0, "recorded_at": datetime(2026, 1, 3, tzinfo=timezone.utc).isoformat()},
        ]

        for payload in metrics:
            response = client.post(f"/api/v1/devices/{device_id}/metrics", json=payload)
            assert response.status_code == 201

        device_analysis = client.get(f"/api/v1/devices/{device_id}/analysis")
        assert device_analysis.status_code == 200
        payload = device_analysis.json()
        assert payload["metrics"]["x"]["min"] == 1.0
        assert payload["metrics"]["x"]["max"] == 7.0
        assert payload["metrics"]["x"]["count"] == 3
        assert payload["metrics"]["x"]["sum"] == 12.0
        assert payload["metrics"]["x"]["median"] == 4.0

        user_analysis = client.get(f"/api/v1/users/{user_id}/analysis")
        assert user_analysis.status_code == 200
        user_payload = user_analysis.json()
        assert user_payload["aggregated"]["z"]["median"] == 6.0
        assert device_id in user_payload["devices"]

        async_response = client.post(f"/api/v1/analysis/devices/{device_id}")
        assert async_response.status_code == 202
        task_id = async_response.json()["task_id"]

        task_status = client.get(f"/api/v1/tasks/{task_id}")
        assert task_status.status_code == 200
        task_payload = task_status.json()
        assert task_payload["state"] == "PENDING"
        assert task_payload["result"] is None


def test_invalid_period_returns_400():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/devices/{}/analysis".format(_device_id()),
            params={
                "start_at": "2026-01-03T00:00:00Z",
                "end_at": "2026-01-01T00:00:00Z",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "start_at must be less than or equal to end_at"


def test_user_analysis_for_multiple_devices_and_period(monkeypatch):
    first_device_id = _device_id()
    second_device_id = _device_id()

    monkeypatch.setattr(
        "app.api.routes.analyze_user_task.delay",
        lambda *args, **kwargs: SimpleNamespace(id="task-user-1", status="PENDING"),
    )
    monkeypatch.setattr(
        "app.api.routes.AsyncResult",
        lambda task_id, app: SimpleNamespace(
            status="PENDING",
            successful=lambda: False,
            failed=lambda: False,
            result=None,
        ),
    )

    with TestClient(app) as client:
        user_response = client.post(
            "/api/v1/users",
            json={"name": "Bob", "email": _email()},
        )
        assert user_response.status_code == 201
        user_id = user_response.json()["id"]

        assert client.post(
            "/api/v1/devices",
            json={"id": first_device_id, "user_id": user_id},
        ).status_code == 201
        assert client.post(
            "/api/v1/devices",
            json={"id": second_device_id, "user_id": user_id},
        ).status_code == 201

        assert client.post(
            f"/api/v1/devices/{first_device_id}/metrics",
            json={"x": 1, "y": 1, "z": 1, "recorded_at": "2026-01-01T00:00:00Z"},
        ).status_code == 201
        assert client.post(
            f"/api/v1/devices/{first_device_id}/metrics",
            json={"x": 3, "y": 3, "z": 3, "recorded_at": "2026-01-02T00:00:00Z"},
        ).status_code == 201
        assert client.post(
            f"/api/v1/devices/{second_device_id}/metrics",
            json={"x": 10, "y": 10, "z": 10, "recorded_at": "2026-01-02T00:00:00Z"},
        ).status_code == 201

        response = client.get(
            f"/api/v1/users/{user_id}/analysis",
            params={
                "start_at": "2026-01-02T00:00:00Z",
                "end_at": "2026-01-02T00:00:00Z",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["aggregated"]["x"]["count"] == 2
        assert payload["aggregated"]["x"]["sum"] == 13.0
        assert payload["aggregated"]["x"]["median"] == 6.5
        assert payload["devices"][first_device_id]["x"]["sum"] == 3.0
        assert payload["devices"][second_device_id]["x"]["sum"] == 10.0

        async_response = client.post(f"/api/v1/analysis/users/{user_id}")
        assert async_response.status_code == 202
        task_id = async_response.json()["task_id"]

        task_response = client.get(f"/api/v1/tasks/{task_id}")
        assert task_response.status_code == 200
        task_payload = task_response.json()
        assert task_payload["state"] == "PENDING"
        assert task_payload["result"] is None


def test_recorded_at_is_returned_as_utc_aware_datetime():
    device_id = _device_id()

    with TestClient(app) as client:
        response = client.post(
            f"/api/v1/devices/{device_id}/metrics",
            json={"x": 1.5, "y": 2.5, "z": 3.5},
        )

    assert response.status_code == 201
    recorded_at = _parse_api_datetime(response.json()["recorded_at"])
    assert recorded_at.tzinfo is not None
    assert recorded_at.utcoffset() == timedelta(0)


def test_health_endpoint_reports_async_mode_with_redis(monkeypatch):
    monkeypatch.setattr(
        "app.services.health.get_settings",
        lambda: SimpleNamespace(
            celery_broker_url="redis://127.0.0.1:6379/0",
            celery_result_backend="redis://127.0.0.1:6379/1",
        ),
    )
    monkeypatch.setattr(
        "app.services.health.Redis.from_url",
        lambda *args, **kwargs: SimpleNamespace(ping=lambda: True),
    )
    monkeypatch.setattr(
        "app.services.health._celery_worker_available",
        lambda: True,
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["redis"] == "ok"
    assert payload["celery"] == "ok"
