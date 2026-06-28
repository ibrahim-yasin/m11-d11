"""YOUR self-tests for the toy-service instrumentation."""

import re

from fastapi.testclient import TestClient

from app import app


client = TestClient(app)


def test_metrics_endpoint_returns_200_after_traffic():
    """GET /metrics returns 200 after 3 calls to /echo and 2 calls to /sum."""
    for i in range(3):
        resp = client.post("/echo", json={"message": f"hello {i}"})
        assert resp.status_code == 200

    for i in range(2):
        resp = client.get("/sum", params={"a": i, "b": i})
        assert resp.status_code == 200

    metrics_resp = client.get("/metrics")

    assert metrics_resp.status_code == 200


def test_metrics_body_contains_three_metric_families():
    """The /metrics body contains requests_total, request_latency_seconds, inflight_requests."""
    resp = client.get("/metrics")
    body = resp.text

    assert "requests_total" in body
    assert "request_latency_seconds" in body
    assert "inflight_requests" in body


def test_echo_counter_has_expected_value():
    """After 3 calls to /echo, requests_total{path="/echo",status="200"} >= 3."""
    for i in range(3):
        resp = client.post("/echo", json={"message": f"echo {i}"})
        assert resp.status_code == 200

    metrics_resp = client.get("/metrics")
    body = metrics_resp.text

    match = re.search(
        r'^requests_total\{path="/echo",status="200"\}\s+([0-9.]+)$',
        body,
        re.MULTILINE,
    )

    assert match is not None
    assert float(match.group(1)) >= 3


def test_x_request_id_header_set_on_every_non_metrics_response():
    """Every non-/metrics response carries a non-empty X-Request-ID header."""
    echo_resp = client.post("/echo", json={"message": "test"})
    sum_resp = client.get("/sum", params={"a": 2, "b": 3})

    assert echo_resp.status_code == 200
    assert sum_resp.status_code == 200
    assert echo_resp.headers.get("X-Request-ID")
    assert sum_resp.headers.get("X-Request-ID")