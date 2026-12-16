"""Request IDs, structured request logs and the readiness check.

Each API request gets a request ID (a safe incoming X-Request-ID is kept,
otherwise a new one is made). It is returned in the X-Request-ID response header
and written to one JSON log line per request:

    {"ts": "...", "level": "INFO", "event": "request", "request_id": "...",
     "method": "GET", "route": "/api/claims/{claim_id}", "status": 404,
     "duration_ms": 12.3, "error_code": "not_found"}

What is never logged: headers (Authorization, apikey), query strings (search
text), request or response bodies, path values such as claim IDs (the route
template is logged instead), user emails, Supabase URLs and keys, and exception
messages (only the exception class name).
"""

import json
import logging
import re
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Settings

LOGGER_NAME = "travel_api"
REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
# Probes run every few seconds; log them only when they fail.
_QUIET_ROUTES = {"/health", "/ready"}
READINESS_TIMEOUT_SECONDS = 2.0
# Same envelope as main.handle_unexpected_error.
INTERNAL_ERROR_BODY = json.dumps(
    {"error": {"code": "internal_error", "message": "An unexpected server error occurred", "field": None}},
    separators=(",", ":"),
).encode("utf-8")

logger = logging.getLogger(LOGGER_NAME)


class JsonFormatter(logging.Formatter):
    """One JSON object per line, with only the fields the code chose to pass."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        return json.dumps(entry, separators=(",", ":"))


def configure_logging() -> None:
    """Send the app's structured logs to stdout once."""
    if any(isinstance(h.formatter, JsonFormatter) for h in logger.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def log_event(level: int, event: str, **fields: Any) -> None:
    logger.log(level, event, extra={"fields": {k: v for k, v in fields.items() if v is not None}})


def _incoming_request_id(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"x-request-id":
            candidate = value.decode("latin-1")
            return candidate if _SAFE_REQUEST_ID.match(candidate) else None
    return None


class RequestLogMiddleware:
    """Assigns the request ID and writes one structured line per HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid.uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        started = time.perf_counter()
        status_code = 500
        response_started = False
        error_type = None
        error_at = None

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_started = True
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            status_code = 500
            error_type = type(exc).__name__
            # Where it failed (file:line function), never the exception message,
            # which can carry row values or connection details.
            error_at = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(exc.__traceback__)]
            if response_started:
                raise
            # Answer here instead of re-raising: the server would otherwise print the
            # full traceback, message included, to its own error log.
            await send_with_request_id({
                "type": "http.response.start",
                "status": 500,
                "headers": [(b"content-type", b"application/json")],
            })
            await send({"type": "http.response.body", "body": INTERNAL_ERROR_BODY})
        finally:
            route = scope.get("route")
            route_path = getattr(route, "path", None) or "unmatched"
            if not (route_path in _QUIET_ROUTES and status_code < 400):
                log_event(
                    logging.ERROR if status_code >= 500 else logging.WARNING if status_code >= 400 else logging.INFO,
                    "request",
                    request_id=request_id,
                    method=scope.get("method"),
                    route=route_path,
                    status=status_code,
                    duration_ms=round((time.perf_counter() - started) * 1000, 1),
                    error_code=state.get("error_code"),
                    error_type=error_type,
                    error_at=error_at[-3:] if error_at else None,
                    replayed=state.get("idempotent_replay"),
                )


def check_readiness(settings: Settings) -> tuple[bool, dict[str, str]]:
    """Check the dependencies every API request needs: settings, Supabase Auth and the database.

    Only "ok", "missing" or "unavailable" is returned per check; URLs, keys and
    error text stay out of the response and the logs.
    """
    checks: dict[str, str] = {}
    if not settings.supabase_url or not settings.supabase_anon_key:
        checks["configuration"] = "missing"
        return False, checks
    checks["configuration"] = "ok"

    base = settings.supabase_url.rstrip("/")
    # The public anon key, the same one the browser uses.
    headers = {"apikey": settings.supabase_anon_key}
    probes = {
        # Auth answers 200 when it is up.
        "auth": (f"{base}/auth/v1/health", lambda status: status == 200),
        # The anon role has no table grants, so PostgREST must ask the database and
        # answers 401/403 (permission denied). A 5xx means the database is not answering.
        "database": (f"{base}/rest/v1/expense_policies?select=category&limit=1", lambda status: status < 500),
    }
    with httpx.Client(timeout=READINESS_TIMEOUT_SECONDS) as client:
        for name, (url, healthy) in probes.items():
            try:
                status = client.get(url, headers=headers).status_code
                checks[name] = "ok" if healthy(status) else "unavailable"
                if checks[name] != "ok":
                    log_event(logging.WARNING, "readiness_check_failed", check=name, upstream_status=status)
            except httpx.HTTPError as exc:
                checks[name] = "unavailable"
                log_event(logging.WARNING, "readiness_check_failed", check=name, error_type=type(exc).__name__)
    return all(value == "ok" for value in checks.values()), checks
