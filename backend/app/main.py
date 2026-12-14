import asyncio
from contextlib import asynccontextmanager
import time
from typing import AsyncIterator
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, settings
from app.db import get_db, init_db
from app.logging_config import logger
from app.routers import analytics, coaching, faceit, intel, lineups, live, maps, stats, tactical
from app.seed import seed_database
from app.services.demo_watcher import demo_watcher_loop


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM maps").fetchone()[0]
    if count == 0:
        seed_database()

    watcher_task = None
    if settings.demos_auto_watch_enabled and settings.app_env != "test":
        watcher_task = asyncio.create_task(demo_watcher_loop(interval_seconds=15))
    try:
        yield
    finally:
        if watcher_task:
            watcher_task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(
        title="CS2 Tactical Copilot API",
        description="External CS2 Tactical, Lineup, Callout & Economy Copilot for 2nd Monitor (FACEIT-safe).",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "error": {
                    "code": exc.status_code,
                    "message": str(exc.detail),
                    "request_id": req_id,
                },
            },
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=422,
            content={
                "detail": exc.errors(),
                "error": {
                    "code": 422,
                    "message": "Request validation failed",
                    "request_id": req_id,
                },
            },
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", "unknown")
        logger.exception("unhandled_exception", extra={"request_id": req_id, "path": request.url.path})
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "error": {
                    "code": 500,
                    "message": "Internal server error",
                    "request_id": req_id,
                },
            },
            headers={"X-Request-ID": req_id},
        )

    lineups_media_dir = BASE_DIR / "data" / "lineups"
    lineups_media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media/lineups", StaticFiles(directory=str(lineups_media_dir)), name="lineup_media")

    app.include_router(maps.router)
    app.include_router(lineups.router)
    app.include_router(stats.router)
    app.include_router(live.router)
    app.include_router(intel.router)
    app.include_router(analytics.router)
    app.include_router(tactical.router)
    app.include_router(faceit.router)
    app.include_router(coaching.router)

    @app.get("/api/health", tags=["System"])
    def health_check() -> dict[str, object]:
        from app.migrations import check_db_integrity

        with get_db() as conn:
            db_info = check_db_integrity(conn)
        return {
            "status": "ok" if db_info["ok"] else "degraded",
            "service": "cs2-tactical-copilot",
            "db": db_info,
        }

    return app


app = create_app()
