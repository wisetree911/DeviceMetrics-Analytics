from __future__ import annotations

import os
import random
from uuid import uuid4

from locust import HttpUser, between, task


class DeviceMetricsUser(HttpUser):
    wait_time = between(0.1, 0.5)

    def on_start(self):
        user_seed = os.getenv("TARGET_USER_ID") or uuid4().hex[:8]
        device_seed = os.getenv("TARGET_DEVICE_ID") or uuid4().hex[:8]
        self.device_id = f"{device_seed}-{uuid4().hex[:6]}"

        user_response = self.client.post(
            "/api/v1/users",
            json={"name": "Load User", "email": f"{user_seed}-{uuid4().hex[:6]}@example.com"},
            name="/api/v1/users",
        )
        user_response.raise_for_status()
        self.user_id = user_response.json()["id"]

        device_response = self.client.post(
            "/api/v1/devices",
            json={"id": self.device_id, "name": "Load Device", "user_id": self.user_id},
            name="/api/v1/devices",
        )
        device_response.raise_for_status()

    @task(6)
    def ingest_metrics(self):
        payload = {
            "x": round(random.uniform(-100.0, 100.0), 4),
            "y": round(random.uniform(-100.0, 100.0), 4),
            "z": round(random.uniform(-100.0, 100.0), 4),
        }
        self.client.post(
            f"/api/v1/devices/{self.device_id}/metrics",
            json=payload,
            name="/api/v1/devices/[id]/metrics",
        )

    @task(2)
    def device_analysis(self):
        self.client.get(
            f"/api/v1/devices/{self.device_id}/analysis",
            name="/api/v1/devices/[id]/analysis",
        )

    @task(1)
    def user_analysis(self):
        self.client.get(
            f"/api/v1/users/{self.user_id}/analysis",
            name="/api/v1/users/[id]/analysis",
        )
