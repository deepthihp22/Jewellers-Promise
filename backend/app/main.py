"""FastAPI entrypoint for Jewellers Promise / TolaTwin API."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import time

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.security import AuthPrincipal, require_roles
from app.db import get_repository
from app.routers import analytics, auth, billing, customers, dashboard, digital_twin, exchange, inventory, jobs, ledger, orders, rates, verify
from app.services.ledger import LedgerService
from app.services.ledger_stub import set_ledger_service

_START_TIME = time.monotonic()


def _map_status_to_error_code(status_code: int) -> str:
    return {
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_403_FORBIDDEN: "FORBIDDEN",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
    }.get(status_code, "VALIDATION_ERROR")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    repo = get_repository()
    try:
        yield
    finally:
        repo.close()


def create_app() -> FastAPI:
    settings = get_settings()
    set_ledger_service(LedgerService())
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.allowed_origin_regex.strip() or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        error_code = _map_status_to_error_code(exc.status_code)
        detail = exc.detail
        if isinstance(detail, dict) and "error_code" in detail:
            return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": str(detail), "error_code": error_code},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "detail": "; ".join(
                    f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}"
                    for err in exc.errors()
                ),
                "error_code": "VALIDATION_ERROR",
            },
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": str(exc), "error_code": "VALIDATION_ERROR"},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error. Please retry.", "error_code": "INTERNAL_ERROR"},
        )

    # Operational endpoints
    @app.get("/health")
    def health():
        s = get_settings()
        db_connected = False
        try:
            db_connected = bool(get_repository().ping())
        except Exception:
            db_connected = False
        return {
            "status": "ok" if db_connected else "degraded",
            "service": "jewellers-promise",
            "environment": s.app_env,
            "db_mode": s.db_mode,
            "db_connected": db_connected,
            "storage_mode": "supabase" if s.supabase_configured else "local",
            "demo_mode": s.demo_mode,
            "gst_policy_version": s.gst_policy_version,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @app.get(f"{settings.api_v1_prefix}/health")
    def api_v1_health():
        return health()

    @app.get("/ready")
    def ready():
        repo = get_repository()
        if not repo.ping():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connectivity check failed.",
            )
        return {"ready": True, "db_mode": get_settings().db_mode}

    @app.get("/version")
    def version():
        s = get_settings()
        return {
            "service": s.app_name,
            "version": s.app_version,
            "environment": s.app_env,
            "gst_policy_version": s.gst_policy_version,
        }

    @app.get("/metrics")
    def metrics(_principal: AuthPrincipal = Depends(require_roles("owner", "manager", "auditor"))):
        return {
            "uptime_seconds": round(time.monotonic() - _START_TIME, 2),
            "db_mode": get_settings().db_mode,
            "demo_mode": get_settings().demo_mode,
        }

    # Mount /api/v1 routers
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(rates.router, prefix=settings.api_v1_prefix)
    app.include_router(exchange.router, prefix=settings.api_v1_prefix)
    app.include_router(inventory.router, prefix=settings.api_v1_prefix)
    app.include_router(jobs.router, prefix=settings.api_v1_prefix)
    app.include_router(customers.router, prefix=settings.api_v1_prefix)
    app.include_router(orders.router, prefix=settings.api_v1_prefix)
    app.include_router(billing.router, prefix=settings.api_v1_prefix)
    app.include_router(ledger.router, prefix=settings.api_v1_prefix)
    app.include_router(verify.router, prefix=settings.api_v1_prefix)
    app.include_router(analytics.router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard.router, prefix=settings.api_v1_prefix)
    app.include_router(digital_twin.router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
