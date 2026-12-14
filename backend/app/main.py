import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, settings
from app.db import get_db, init_db
from app.routers import intel, lineups, live, maps, stats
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
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    lineups_media_dir = BASE_DIR / "data" / "lineups"
    lineups_media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media/lineups", StaticFiles(directory=str(lineups_media_dir)), name="lineup_media")

    app.include_router(maps.router)
    app.include_router(lineups.router)
    app.include_router(stats.router)
    app.include_router(live.router)
    app.include_router(intel.router)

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
