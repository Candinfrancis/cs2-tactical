import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from app.config import settings
from app.db import get_db
from app.models import SideType
from app.services.ai_provider import (
    ai_status,
    catalog_screenshot_with_vision,
    list_available_ai_models,
    set_active_ai_model,
)
from app.services.demo_parser import DEMOS_DIR, list_local_demos, parse_demo_file
from app.services.demo_storage import get_demos_storage_summary, optimize_demos_storage
from app.services.demo_watcher import _strip_compressed_ext, get_parsed_demo_names
from app.services.jobs import enqueue_background_job, get_job, list_jobs
from app.services.post_match import build_coaching_report


router = APIRouter(prefix="/api/intel", tags=["Local Demo Intel & AI"])


@router.get("/ai/status")
def get_ai_and_faceit_status() -> dict[str, Any]:
    return ai_status()


@router.get("/ai/models")
async def get_ai_models() -> dict[str, Any]:
    return await list_available_ai_models()


@router.post("/ai/model")
def change_ai_model(payload: dict[str, Any]) -> dict[str, Any]:
    model_id = str(payload.get("model") or "").strip()
    if not model_id:
        raise HTTPException(status_code=400, detail="Missing 'model' field")
    return set_active_ai_model(model_id)


@router.get("/pro-meta/{map_slug}")
def get_pro_meta_for_map(
    map_slug: str,
    side: SideType | None = Query(default=None),
) -> list[dict[str, Any]]:
    slug = map_slug.lower()
    with get_db() as conn:
        if side:
            rows = conn.execute(
                """
                SELECT * FROM pro_meta_benchmarks
                WHERE map_slug = ? AND side = ?
                ORDER BY buy_tier DESC
                """,
                (slug, side),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM pro_meta_benchmarks
                WHERE map_slug = ?
                ORDER BY side ASC, buy_tier DESC
                """,
                (slug,),
            ).fetchall()

    return [
        {
            "id": r["id"],
            "map_slug": r["map_slug"],
            "side": r["side"],
            "buy_tier": r["buy_tier"],
            "top_weapons": json.loads(r["top_weapons"]),
            "priority_smokes": json.loads(r["priority_smokes"]),
            "key_positions": json.loads(r["key_positions"]),
            "avg_utility_dmg": r["avg_utility_dmg"],
            "avg_flash_assists": r["avg_flash_assists"],
            "win_rate_pct": r["win_rate_pct"],
            "sample_matches": r["sample_matches"],
            "source": r["source"],
            "notes_pt": r["notes_pt"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


@router.get("/demos")
def get_available_demos() -> list[dict[str, Any]]:
    demos = list_local_demos()
    with get_db() as conn:
        parsed_names = get_parsed_demo_names(conn)
    for d in demos:
        fname = str(d["filename"]).lower()
        d["is_parsed"] = fname in parsed_names or _strip_compressed_ext(fname) in parsed_names
    return demos


@router.get("/demos/storage")
def get_demos_storage() -> dict[str, Any]:
    return get_demos_storage_summary()


@router.post("/demos/optimize")
def optimize_demos_disk_space(
    action: str = Query(default="compress_zst"),
) -> dict[str, Any]:
    with get_db() as conn:
        return optimize_demos_storage(conn, action=action)


@router.post("/demos/parse")
def parse_local_demo(
    filename: str = Query(..., description="Filename inside data/demos/"),
    player_name: str | None = Query(default=None),
    mode: str = Query(default="player_profile"),
) -> dict[str, Any]:
    with get_db() as conn:
        return parse_demo_file(conn, filename=filename, target_player_name=player_name, mode=mode)


@router.post("/demos/parse-async", status_code=202)
async def parse_local_demo_async(
    filename: str = Query(..., description="Filename inside data/demos/"),
    player_name: str | None = Query(default=None),
    mode: str = Query(default="player_profile"),
) -> dict[str, Any]:
    """Queues demo parsing in a background worker thread and returns a tracked job record."""
    def _runner() -> dict[str, Any]:
        with get_db() as conn:
            return parse_demo_file(
                conn,
                filename=filename,
                target_player_name=player_name,
                mode=mode,
            )

    return enqueue_background_job(
        job_type="demo_parse",
        payload={"filename": filename, "player_name": player_name, "mode": mode},
        fn=_runner,
    )


@router.post("/demos/parse-pending", status_code=202)
async def parse_pending_local_demos(
    scope: str = Query(default="all", pattern="^(all|mine|pro)$"),
    player_name: str | None = Query(default=None),
    auto_coach: bool = Query(default=False),
) -> dict[str, Any]:
    """Queues all local demos in data/demos/ and/or data/demos/pro/ that are not yet in the DB."""
    demos = list_local_demos()
    with get_db() as conn:
        parsed_names = get_parsed_demo_names(conn)
        active_rows = conn.execute(
            "SELECT payload FROM background_jobs WHERE status IN ('PENDING', 'RUNNING')"
        ).fetchall()

    active_filenames: set[str] = set()
    for row in active_rows:
        try:
            payload = json.loads(row["payload"] or "{}")
            fn = str(payload.get("filename") or "").strip().lower()
            if fn:
                active_filenames.add(fn)
        except Exception:
            continue

    queued_files: list[str] = []
    job_ids: list[str] = []
    skipped_count = 0

    for d in demos:
        demo_type = str(d.get("demo_type") or "mine")
        if scope != "all" and demo_type != scope:
            continue

        fname = str(d["filename"])
        lower_fname = fname.lower()
        already_parsed = (
            lower_fname in parsed_names or _strip_compressed_ext(lower_fname) in parsed_names
        )
        if already_parsed or lower_fname in active_filenames:
            skipped_count += 1
            continue

        mode = "pro_benchmark" if demo_type == "pro" else "player_profile"
        target_player = None if mode == "pro_benchmark" else (player_name or settings.player_nickname or None)

        def _make_runner(fn_name: str, fn_mode: str, fn_player: str | None):
            def _runner() -> dict[str, Any]:
                with get_db() as conn:
                    res = parse_demo_file(
                        conn,
                        filename=fn_name,
                        target_player_name=fn_player,
                        mode=fn_mode,
                    )
                    if auto_coach and fn_mode == "player_profile" and res.get("match_id"):
                        try:
                            import asyncio
                            from app.coaching.match_coach import analyze_match_with_ai

                            asyncio.run(
                                analyze_match_with_ai(
                                    conn,
                                    int(res["match_id"]),
                                    player_name=fn_player or settings.player_nickname,
                                )
                            )
                        except Exception:
                            pass
                    return res

            return _runner

        job = enqueue_background_job(
            job_type="demo_parse",
            payload={"filename": fname, "player_name": target_player, "mode": mode},
            fn=_make_runner(fname, mode, target_player),
        )
        active_filenames.add(lower_fname)
        queued_files.append(fname)
        job_ids.append(str(job["id"]))

    queued_count = len(queued_files)
    if queued_count == 0:
        message_pt = f"Nenhuma demo pendente encontrada ({skipped_count} já analisadas ou em fila)."
    else:
        message_pt = (
            f"{queued_count} demo(s) pendente(s) colocada(s) em fila de análise "
            f"({skipped_count} já analisadas)."
        )

    return {
        "queued_count": queued_count,
        "skipped_count": skipped_count,
        "queued_files": queued_files,
        "job_ids": job_ids,
        "message_pt": message_pt,
    }


@router.get("/jobs")
def get_background_jobs(limit: int = Query(default=20, ge=1, le=100)) -> list[dict[str, Any]]:
    return list_jobs(limit=limit)


@router.get("/watcher/status")
def get_demo_watcher_status() -> dict[str, Any]:
    from app.services.demo_watcher import get_watcher_status

    return get_watcher_status()


@router.get("/jobs/{job_id}")
def get_background_job(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


@router.post("/demos/upload", status_code=202)
async def upload_and_parse_demo(
    file: UploadFile = File(...),
    mode: str = Form(default="player_profile"),
    player_name: str | None = Form(default=None),
) -> dict[str, Any]:
    """Saves an uploaded `.dem`/`.dem.gz`/`.dem.zst` via 1 MB streaming chunks and queues async parsing."""
    raw_name = Path((file.filename or "match.dem").replace("\\", "/")).name
    if not raw_name or raw_name in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid demo filename")
    lower_name = raw_name.lower()
    if not lower_name.endswith((".dem", ".dem.gz", ".dem.zst", ".zst")):
        raise HTTPException(status_code=400, detail="Unsupported file extension. Expected .dem, .dem.gz, or .dem.zst")

    target_dir = (DEMOS_DIR / "pro") if mode == "pro_benchmark" else DEMOS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = raw_name
    dest = target_dir / safe_name

    total_bytes = 0
    with dest.open("wb") as out_fp:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            out_fp.write(chunk)
            total_bytes += len(chunk)

    if total_bytes == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Empty demo file")

    def _runner() -> dict[str, Any]:
        with get_db() as conn:
            res = parse_demo_file(
                conn,
                filename=safe_name,
                target_player_name=player_name,
                mode=mode,
            )
            if mode == "player_profile" and res.get("match_id"):
                try:
                    import asyncio
                    from app.coaching.match_coach import analyze_match_with_ai

                    coach_report = asyncio.run(
                        analyze_match_with_ai(
                            conn,
                            int(res["match_id"]),
                            player_name=player_name or settings.player_nickname,
                        )
                    )
                    if coach_report:
                        res["auto_coach"] = {
                            "match_id": coach_report["match_id"],
                            "map_slug": coach_report["map_slug"],
                            "player_name": coach_report["player_name"],
                            "overall_gap_score": coach_report["overall_gap_score"],
                            "summary_pt": coach_report["summary_pt"],
                            "categories": coach_report.get("categories", []),
                        }
                except Exception:
                    pass
            return res

    job = enqueue_background_job(
        job_type="demo_upload_parse",
        payload={"filename": safe_name, "mode": mode, "player_name": player_name},
        fn=_runner,
    )
    return {
        **job,
        "filename": safe_name,
        "mode": mode,
        "message_pt": f"Demo '{safe_name}' guardada e colocada em fila de análise ({job['id']}).",
    }


@router.post("/ai/catalog-screenshot")
async def catalog_screenshot(
    file: UploadFile = File(...),
    map_hint: str | None = Form(default=None),
) -> dict[str, Any]:
    content = await file.read()
    mime = file.content_type or "image/png"
    return await catalog_screenshot_with_vision(content, mime_type=mime, map_hint=map_hint)


@router.get("/coaching/report")
async def get_coaching_report(
    map_slug: str | None = Query(default=None),
    use_ai: bool = Query(default=False),
) -> dict[str, Any]:
    """Generates a post-match coaching report (what went well, what went wrong, where to improve)."""
    with get_db() as conn:
        return await build_coaching_report(conn, map_slug=map_slug, use_ai=use_ai)
