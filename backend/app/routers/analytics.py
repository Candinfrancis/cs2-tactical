from typing import Any
from fastapi import APIRouter, HTTPException, Query

from app.analytics.persistence import get_match_detail, list_match_history
from app.db import get_db


router = APIRouter(prefix="/api/analytics", tags=["Analytics Engine"])


@router.get("/matches")
def get_matches_history(
    map_slug: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        return list_match_history(conn, map_slug=map_slug, limit=limit)


@router.get("/matches/{match_id}")
def get_single_match_detail(match_id: int) -> dict[str, Any]:
    with get_db() as conn:
        detail = get_match_detail(conn, match_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return detail
