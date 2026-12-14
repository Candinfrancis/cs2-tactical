from typing import Any
from fastapi import APIRouter, HTTPException, Query

from app.analytics.map_side_stats import compute_map_and_side_stats
from app.analytics.openings import get_opening_duels_summary
from app.analytics.persistence import get_match_detail, list_match_history
from app.analytics.player_stats import compute_player_summary, list_tracked_players
from app.analytics.round_analysis import get_match_rounds_analysis
from app.analytics.weapon_stats import get_weapon_analytics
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


@router.get("/matches/{match_id}/rounds")
def get_match_rounds_timeline(match_id: int) -> dict[str, Any]:
    with get_db() as conn:
        analysis = get_match_rounds_analysis(conn, match_id)
    if not analysis:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return analysis


@router.get("/players")
def get_tracked_players(limit: int = Query(default=30, ge=1, le=100)) -> list[dict[str, Any]]:
    with get_db() as conn:
        return list_tracked_players(conn, limit=limit)


@router.get("/players/{player_name}")
def get_player_analytics(player_name: str) -> dict[str, Any]:
    with get_db() as conn:
        summary = compute_player_summary(conn, player_name)
    if not summary:
        raise HTTPException(status_code=404, detail=f"No match stats found for player '{player_name}'")
    return summary


@router.get("/weapons")
def get_weapons_analytics(category: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return get_weapon_analytics(conn, category=category)


@router.get("/maps")
def get_maps_and_sides_analytics(map_slug: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return compute_map_and_side_stats(conn, map_slug=map_slug)


@router.get("/openings")
def get_openings_analytics(map_slug: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return get_opening_duels_summary(conn, map_slug=map_slug)
