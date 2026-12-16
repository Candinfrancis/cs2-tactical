import asyncio
import json
from typing import Any, Callable
import uuid

from app.db import get_db
from app.logging_config import logger
from app.models import WsEvent
from app.ws import ws_manager

_ACTIVE_TASKS: set[asyncio.Task[Any]] = set()
_JOB_SEMAPHORE = asyncio.Semaphore(2)


def cleanup_stale_jobs() -> int:
    """Marks any jobs left in RUNNING/PENDING after a server restart as FAILED."""
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE background_jobs
            SET status = 'FAILED',
                error = 'Servidor reiniciado durante a execução',
                finished_at = datetime('now')
            WHERE status IN ('PENDING', 'RUNNING')
            """
        )
        return cur.rowcount


def create_job_record(job_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:16]
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO background_jobs (id, job_type, status, payload)
            VALUES (?, ?, 'PENDING', ?)
            """,
            (job_id, job_type, json.dumps(payload, ensure_ascii=False)),
        )
        row = conn.execute("SELECT * FROM background_jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row)


def _row_to_job(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "job_type": row["job_type"],
        "status": row["status"],
        "payload": json.loads(row["payload"] or "{}"),
        "result": json.loads(row["result"] or "{}"),
        "error": row["error"] or "",
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


def get_job(job_id: str) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM background_jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row) if row else None


def list_jobs(limit: int = 20) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM background_jobs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_job(r) for r in rows]


async def _execute_job(job_id: str, fn: Callable[[], dict[str, Any]]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE background_jobs SET status = 'RUNNING', started_at = datetime('now') WHERE id = ?",
            (job_id,),
        )
    try:
        async with _JOB_SEMAPHORE:
            result = await asyncio.to_thread(fn)
        with get_db() as conn:
            conn.execute(
                """
                UPDATE background_jobs
                SET status = 'COMPLETED', result = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (json.dumps(result, ensure_ascii=False), job_id),
            )
        job = get_job(job_id)
        if job:
            await ws_manager.broadcast(WsEvent(type="JOB_UPDATED", payload=job))
    except Exception as exc:
        logger.exception("background_job_failed", extra={"request_id": job_id})
        with get_db() as conn:
            conn.execute(
                """
                UPDATE background_jobs
                SET status = 'FAILED', error = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (str(exc), job_id),
            )
        job = get_job(job_id)
        if job:
            await ws_manager.broadcast(WsEvent(type="JOB_UPDATED", payload=job))


def enqueue_background_job(
    job_type: str,
    payload: dict[str, Any],
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Persists a PENDING job and schedules off-thread execution with strong task reference."""
    job = create_job_record(job_type, payload)
    task = asyncio.create_task(_execute_job(job["id"], fn))
    _ACTIVE_TASKS.add(task)
    task.add_done_callback(_ACTIVE_TASKS.discard)
    return job
