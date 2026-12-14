from typing import Any
from fastapi import APIRouter, Query

from app.faceit.engine import (
    analyze_opponent_roster,
    compare_against_benchmarks,
    compute_elo_progress,
    fetch_faceit_player_profile,
    recommend_map_veto,
)


router = APIRouter(prefix="/api/faceit", tags=["FACEIT Intelligence"])


@router.get("/player/{nickname}")
def faceit_player(nickname: str) -> dict[str, Any]:
    return fetch_faceit_player_profile(nickname)


@router.post("/progress")
def faceit_progress(payload: dict[str, Any]) -> dict[str, Any]:
    return compute_elo_progress([int(x) for x in payload.get("elo_history", [1400, 1425, 1450])])


@router.post("/opponent")
def faceit_opponent(payload: dict[str, Any]) -> dict[str, Any]:
    return analyze_opponent_roster(payload.get("players", []))


@router.post("/veto")
def faceit_veto(payload: dict[str, Any]) -> dict[str, Any]:
    return recommend_map_veto(
        our_winrates=payload.get("our_winrates", {}),
        enemy_winrates=payload.get("enemy_winrates", {}),
        map_pool=payload.get("map_pool"),
    )


@router.get("/benchmarks")
def faceit_benchmarks(
    kd: float = Query(default=1.1),
    adr: float = Query(default=78.0),
    hs_pct: float = Query(default=46.0),
    target: str = Query(default="level_10"),
) -> dict[str, Any]:
    return compare_against_benchmarks(kd, adr, hs_pct, target)
