"""FastAPI application entrypoint — Travel & Expense Review System.

Run from this folder: uvicorn main:app
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from config import get_settings
from src.exceptions import AppError
from src.routes.auth_routes import router as auth_router
from src.routes.claim_routes import router as claims_router
from src.routes.lookup_routes import router as lookup_router
from src.utils.observability import (
    REQUEST_ID_HEADER,
    RequestLogMiddleware,
    check_readiness,
    configure_logging,
)

settings = get_settings()
configure_logging()

app = FastAPI(title="Travel & Expense Review API", version="0.1.0")

default_origins = ["http://127.0.0.1:5500", "http://localhost:5500"]
# The browser sends the session as a bearer header, never as a cookie, so
# credentialed CORS is not needed. Only the methods and headers the frontend
# uses are allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins or default_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=[REQUEST_ID_HEADER, "Idempotent-Replayed"],
)
# Added last so it wraps CORS too: every response, including refused preflights,
# carries a request ID and is logged.
app.add_middleware(RequestLogMiddleware)


def _note_error(request: Request, code: str) -> None:
    """Record the error code for the request log line (never the message or payload)."""
    request.state.error_code = code


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """Render domain errors in the uniform API error envelope."""
    _note_error(request, exc.code)
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert Pydantic/FastAPI validation errors into the standard 400 envelope."""
    _note_error(request, "validation_error")
    first = exc.errors()[0] if exc.errors() else {}
    loc = first.get("loc", ())
    # Only name a field for a real field name; a malformed JSON body reports a
    # character position (an int) instead, which would mislead the client.
    last = loc[-1] if loc else None
    field = last if isinstance(last, str) and last != "body" else None
    message = first.get("msg", "Invalid request payload")
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "validation_error",
                "message": message,
                "field": field,
            }
        },
    )


@app.exception_handler(HTTPException)
async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    """Normalize HTTP errors, including Starlette's own 404/405, to the envelope."""
    _note_error(request, "http_error")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "http_error",
                "message": str(exc.detail),
                "field": None,
            }
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
    """Return a safe 500 response without leaking internal details.

    Fallback only: RequestLogMiddleware normally answers unexpected errors itself
    (same body), so the server never prints the exception message. This runs
    only for an error raised outside that middleware.
    """
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        headers={REQUEST_ID_HEADER: request_id} if request_id else None,
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "An unexpected server error occurred",
                "field": None,
            }
        },
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe: the process is up and answering. Checks no dependencies."""
    return {"status": "ok"}


@app.get("/ready")
def ready() -> JSONResponse:
    """Readiness probe: settings present and Supabase Auth and database reachable."""
    is_ready, checks = check_readiness(get_settings())
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content={"status": "ready" if is_ready else "not_ready", "checks": checks},
    )


app.include_router(claims_router)
app.include_router(auth_router)
app.include_router(lookup_router)
