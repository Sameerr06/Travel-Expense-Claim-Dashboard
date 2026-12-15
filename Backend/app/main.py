"""FastAPI application entrypoint — Travel & Expense Review System."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .config import get_settings
from .errors import AppError
from .routers.claims import router as claims_router
from .routers.meta import router as meta_router

settings = get_settings()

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
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    """Render domain errors in the uniform API error envelope."""
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert Pydantic/FastAPI validation errors into the standard 400 envelope."""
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
async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    """Normalize HTTP errors, including Starlette's own 404/405, to the envelope."""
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
async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    """Return a safe 500 response without leaking internal details."""
    return JSONResponse(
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
    """Liveness probe."""
    return {"status": "ok"}


app.include_router(claims_router)
app.include_router(meta_router)
