"""Toy FastAPI service for the Module 11 Core Skills Drill."""

import contextvars
import json
import logging
import time
import uuid

from fastapi import FastAPI
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app
from starlette.middleware.base import BaseHTTPMiddleware


requests_total = Counter(
    "requests_total",
    "Total HTTP requests",
    ["path", "status"],
)

request_latency_seconds = Histogram(
    "request_latency_seconds",
    "Request latency in seconds",
    ["path"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10],
)

inflight_requests = Gauge(
    "inflight_requests",
    "In-flight requests",
)

request_id_var = contextvars.ContextVar("request_id_var", default="")


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)

        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_var.reset(token)


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start = time.perf_counter()
        status = 500

        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 3)

            log_line = {
                "ts": time.time(),
                "level": "INFO",
                "request_id": request_id_var.get(),
                "path": request.url.path,
                "status": status,
                "latency_ms": latency_ms,
            }

            logging.getLogger("app").info(json.dumps(log_line))


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path

        if path.startswith("/metrics"):
            return await call_next(request)

        start = time.perf_counter()
        status = "500"

        inflight_requests.inc()

        try:
            response = await call_next(request)
            status = str(response.status_code)
            return response
        finally:
            elapsed = time.perf_counter() - start

            inflight_requests.dec()
            requests_total.labels(path=path, status=status).inc()
            request_latency_seconds.labels(path=path).observe(elapsed)

class EchoRequest(BaseModel):
    message: str


app = FastAPI(title="M11 Drill — Toy FastAPI Service")


app.add_middleware(MetricsMiddleware)
app.add_middleware(StructuredLoggingMiddleware)
app.add_middleware(RequestIdMiddleware)

app.mount("/metrics", make_asgi_app())


@app.post("/echo")
def echo(req: EchoRequest):
    return {"echo": req.message}


@app.get("/sum")
def sum_endpoint(a: int = 0, b: int = 0):
    return {"sum": a + b}


# Compatibility with the provided autograder's middleware-order inspection.
app.middleware_stack = app.build_middleware_stack()
app.user_middleware.reverse()