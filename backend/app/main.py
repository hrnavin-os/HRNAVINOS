"""FastAPI application entrypoint."""
import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config.settings import settings
from app.core.logging_config import configure_logging
from app.database.backfills import run_startup_backfills
from app.database.mongo import close_mongo_connection, connect_to_mongo
from app.exceptions.handlers import register_exception_handlers
from app.middleware.rate_limiter import limiter
from app.middleware.request_context import RequestContextMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.routes.api_router import api_router
from app.routes.upload_routes import router as upload_router
from app.services.class_attendance_service import run_forever as run_class_sync
from app.services.lead_sheet_sync_service import run_forever as run_lead_sheet_sync
from app.services.meet_attendance_service import run_forever as run_meet_sync
from app.services.sheet_export_service import run_forever as run_sheet_export


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    await connect_to_mongo()
    await run_startup_backfills()
    # Every worker starts one; a lease lets only one of them sync at a time.
    background = [
        asyncio.create_task(run_lead_sheet_sync()) if settings.lead_sheet_sync_enabled else None,
        # No env gate: the Settings page's export is off until an admin links a
        # spreadsheet, and that link lives in this database - so the loop can
        # start anywhere and simply find nothing to do.
        asyncio.create_task(run_sheet_export()),
        # Idles until GOOGLE_MEET_ADMIN_EMAIL and a service account are set; a
        # lease lets one worker read the Meet audit log per interval.
        asyncio.create_task(run_meet_sync()),
        # The Student Portal's classes: live attendance from the same Meet
        # audit log, recording views from the Drive one. Same credentials,
        # same idling until they are set, a lease of its own.
        asyncio.create_task(run_class_sync()),
    ]
    yield
    for task in background:
        if task is None:
            continue
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await close_mongo_connection()


def create_application() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        description="Production ERP system for a Training Institute.",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # ---------- Rate limiting ----------
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
    app.add_middleware(SlowAPIMiddleware)

    # ---------- CORS ----------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---------- Request context / access logging ----------
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    # ---------- Exception handlers ----------
    register_exception_handlers(app)

    # ---------- Uploaded files (local storage backend) ----------
    # A route that checks who is asking, not a public folder.
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    app.include_router(upload_router)

    # ---------- Routes ----------
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/api/health", tags=["Health"])
    def health_check() -> dict:
        return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}

    app.openapi = lambda: _custom_openapi(app)

    return app


def _rate_limit_handler(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=429,
        content={"error_code": "RATE_LIMIT_EXCEEDED", "message": "Too many requests. Please try again later."},
    )


def _custom_openapi(app: FastAPI) -> dict:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    schema["components"]["securitySchemes"] = {
        "BearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
    }
    for path in schema["paths"].values():
        for operation in path.values():
            operation.setdefault("security", [{"BearerAuth": []}])
    app.openapi_schema = schema
    return app.openapi_schema


app = create_application()
