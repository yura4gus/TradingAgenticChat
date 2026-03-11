"""Load testing for RateXAI Trading Chat.

Run with::

    pip install locust
    locust -f tests/load/locustfile.py --host http://localhost:8000

Dashboard: http://localhost:8089

Targets:
  - REST endpoints: /health, /health/ready, /project/settings
  - Socket.IO: connect → connection_successful → client_message → disconnect
"""

from __future__ import annotations

import json
import uuid

from locust import HttpUser, between, task


class HealthCheckUser(HttpUser):
    """Simulates lightweight health-check traffic."""

    wait_time = between(1, 3)
    weight = 3  # 3x more health checks than chat users

    @task(5)
    def health(self) -> None:
        self.client.get("/health")

    @task(2)
    def health_ready(self) -> None:
        self.client.get("/health/ready")

    @task(1)
    def project_settings(self) -> None:
        self.client.get("/project/settings")


class ChatUser(HttpUser):
    """Simulates a chat user session via REST actions.

    Note: Full Socket.IO load testing requires a dedicated socketio client.
    This covers the REST action endpoint which is the primary bottleneck.
    """

    wait_time = between(2, 8)
    weight = 1

    def on_start(self) -> None:
        self.session_id = f"load-test-{uuid.uuid4().hex[:8]}"

    @task(3)
    def send_dashboard_action(self) -> None:
        self.client.post(
            "/project/action",
            json={
                "action": {
                    "name": "show_dashboard",
                    "payload": {},
                },
                "sessionId": self.session_id,
                "auth": {"token": "load-test"},
            },
            name="/project/action [dashboard]",
        )

    @task(2)
    def send_analyze_action(self) -> None:
        self.client.post(
            "/project/action",
            json={
                "action": {
                    "name": "hot_command",
                    "payload": {"value": "analyze BTC on 4H"},
                },
                "sessionId": self.session_id,
                "auth": {"token": "load-test"},
            },
            name="/project/action [analyze]",
        )

    @task(1)
    def send_sentiment_action(self) -> None:
        self.client.post(
            "/project/action",
            json={
                "action": {
                    "name": "qa_sentiment",
                    "payload": {},
                },
                "sessionId": self.session_id,
                "auth": {"token": "load-test"},
            },
            name="/project/action [sentiment]",
        )
"""

K6 alternative configuration (JavaScript):

Save as tests/load/k6_script.js and run with:
    k6 run tests/load/k6_script.js

---

import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 10 },   // ramp up
    { duration: '1m',  target: 50 },   // hold
    { duration: '30s', target: 0 },    // ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],  // 95% under 500ms
    http_req_failed: ['rate<0.01'],    // <1% errors
  },
};

export default function () {
  const health = http.get(`${__ENV.BASE_URL || 'http://localhost:8000'}/health`);
  check(health, { 'health 200': (r) => r.status === 200 });

  const settings = http.get(`${__ENV.BASE_URL || 'http://localhost:8000'}/project/settings`);
  check(settings, { 'settings 200': (r) => r.status === 200 });

  sleep(1);
}
"""
