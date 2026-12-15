from typing import Any
from fastapi import APIRouter, HTTPException, Query

from app.analytics.clutches import get_clutch_summary
from app.analytics.comparison import compare_match_to_pro
from app.analytics.dashboard import get_performance_dashboard
from app.analytics.duel_focus import get_duel_focus
from app.analytics.history import compute_session_fatigue_stats, get_historical_performance
from app.tactical.radar_validator import validate_radars_from_db
from app.analytics.map_side_stats import compute_map_and_side_stats
from app.analytics.openings import get_opening_duels_summary
from app.analytics.persistence import get_match_detail, list_match_history
from app.analytics.player_stats import compute_player_summary, list_tracked_players
from app.analytics.pro_benchmarks import list_pro_benchmarks
from app.analytics.round_analysis import get_match_rounds_analysis
from app.analytics.round_replay import get_round_replay_data
from app.analytics.trades import get_trade_summary
from app.analytics.trends import compute_player_trends
from app.analytics.utility import get_utility_summary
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


@router.get("/matches/{match_id}/rounds/{round_num}/replay")
def get_match_round_replay(match_id: int, round_num: int) -> dict[str, Any]:
    with get_db() as conn:
        replay = get_round_replay_data(conn, match_id, round_num)
    if not replay:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return replay


@router.get("/matches/{match_id}/mistakes")
def get_match_mistakes(
    match_id: int,
    severity: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        if severity:
            rows = conn.execute(
                """
                SELECT * FROM demo_mistakes
                WHERE match_id = ? AND severity = ?
                ORDER BY round_num ASC, tick ASC
                """,
                (match_id, severity.upper()),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM demo_mistakes
                WHERE match_id = ?
                ORDER BY round_num ASC, tick ASC
                """,
                (match_id,),
            ).fetchall()
    return [dict(r) for r in rows]


@router.get("/matches/{match_id}/heatmap")
def get_match_heatmap_points(
    match_id: int,
    event_type: str | None = Query(default=None),
    budget_tier: str | None = Query(default=None),
    time_window: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    clauses = ["e.match_id = ?"]
    params: list[Any] = [match_id]

    if event_type:
        clauses.append("e.event_type = ?")
        params.append(event_type.upper())

    if budget_tier and budget_tier.upper() != "ALL":
        clauses.append("rpe.budget_tier = ?")
        params.append(budget_tier.upper())

    if time_window:
        tw = time_window.upper()
        if tw == "EARLY_20S":
            clauses.append("e.round_t_sec IS NOT NULL AND e.round_t_sec <= 20.0")
        elif tw == "MID_ROUND":
            clauses.append("e.round_t_sec IS NOT NULL AND e.round_t_sec > 20.0 AND e.round_t_sec <= 60.0")
        elif tw == "LATE_ROUND":
            clauses.append("e.round_t_sec IS NOT NULL AND e.round_t_sec > 60.0")

    where_sql = " AND ".join(clauses)
    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT e.*, rpe.budget_tier
            FROM demo_events_xy e
            LEFT JOIN round_player_economy rpe
                ON rpe.match_id = e.match_id
               AND rpe.round_num = e.round_num
               AND LOWER(rpe.player_name) = LOWER(e.player_name)
            WHERE {where_sql}
            ORDER BY e.round_num ASC, e.tick ASC
            """,
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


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


@router.get("/trades")
def get_trades_analytics(map_slug: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return get_trade_summary(conn, map_slug=map_slug)


@router.get("/clutches")
def get_clutches_analytics(map_slug: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return get_clutch_summary(conn, map_slug=map_slug)


@router.get("/utility")
def get_utility_analytics(map_slug: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db() as conn:
        return get_utility_summary(conn, map_slug=map_slug)


@router.get("/trends")
def get_player_trends_analytics(
    player_name: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    with get_db() as conn:
        return compute_player_trends(conn, player_name=player_name, limit=limit)


@router.get("/history")
def get_history_analytics(
    player_name: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    with get_db() as conn:
        return get_historical_performance(conn, player_name=player_name, limit=limit)


@router.get("/sessions")
def get_sessions_fatigue_analytics(
    player_name: str | None = Query(default=None),
    days_limit: int = Query(default=14, ge=1, le=60),
) -> dict[str, Any]:
    with get_db() as conn:
        return compute_session_fatigue_stats(conn, player_name=player_name, days_limit=days_limit)


@router.get("/validate-radars")
def get_radar_validation_report() -> dict[str, Any]:
    with get_db() as conn:
        return validate_radars_from_db(conn)


@router.get("/dashboard")
def get_dashboard_analytics(
    player_name: str | None = Query(default=None),
    map_slug: str | None = Query(default=None),
) -> dict[str, Any]:
    with get_db() as conn:
        return get_performance_dashboard(conn, player_name=player_name, map_slug=map_slug)


@router.get("/pro-benchmarks")
def get_pro_benchmarks(
    map_slug: str | None = Query(default=None),
    side: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        return list_pro_benchmarks(conn, map_slug=map_slug, side=side)


@router.get("/matches/{match_id}/compare")
def get_match_pro_comparison(
    match_id: int,
    player_name: str | None = Query(default=None),
) -> dict[str, Any]:
    with get_db() as conn:
        result = compare_match_to_pro(conn, match_id, player_name=player_name)
    if not result:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return result


@router.get("/matches/{match_id}/duel-focus")
def get_match_duel_focus(
    match_id: int,
    event_id: int = Query(...),
    window_sec: float = Query(default=8.0, ge=5.0, le=10.0),
) -> dict[str, Any]:
    with get_db() as conn:
        result = get_duel_focus(conn, match_id, event_id=event_id, window_sec=window_sec)
    if not result:
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found for match {match_id}")
    return result
