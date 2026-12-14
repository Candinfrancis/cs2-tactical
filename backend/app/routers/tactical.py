from typing import Any
from fastapi import APIRouter, Query

from app.db import get_db
from app.tactical.economy import (
    recommend_individual_buy,
    simulate_future_economy,
    simulate_team_economy,
)
from app.tactical.match_center import build_gsi_match_center_snapshot
from app.tactical.radar import build_heatmap, get_map_control_routes, get_radar_config
from app.tactical.setups import (
    create_tactical_setup,
    get_combined_grenade_lineups,
    list_tactical_setups,
)
from app.ws import ws_manager


router = APIRouter(prefix="/api/tactical", tags=["Tactical Engine"])


@router.get("/radar/{map_slug}")
def tactical_radar(map_slug: str) -> dict[str, Any]:
    return get_radar_config(map_slug)


@router.post("/heatmaps/{map_slug}")
def tactical_heatmap(map_slug: str, payload: dict[str, Any]) -> dict[str, Any]:
    return build_heatmap(map_slug, payload.get("points", []), int(payload.get("bucket_size", 32)))


@router.get("/setups")
def tactical_list_setups(
    map_slug: str | None = Query(default=None),
    side: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        return list_tactical_setups(conn, map_slug=map_slug, side=side)


@router.post("/setups")
def tactical_create_setup(payload: dict[str, Any]) -> dict[str, Any]:
    with get_db() as conn:
        return create_tactical_setup(conn, payload)


@router.get("/combos/{map_slug}")
def tactical_combos(map_slug: str, site: str = Query(default="A")) -> dict[str, Any]:
    return get_combined_grenade_lineups(map_slug, site=site)


@router.get("/routes/{map_slug}")
def tactical_routes(map_slug: str, side: str = Query(default="TR")) -> dict[str, Any]:
    return get_map_control_routes(map_slug, side=side)


@router.post("/economy/team")
def tactical_team_economy(payload: dict[str, Any]) -> dict[str, Any]:
    return simulate_team_economy(
        balances=[int(x) for x in payload.get("balances", [4000] * 5)],
        side=str(payload.get("side", "TR")),
        loss_streak=int(payload.get("loss_streak", 0)),
    )


@router.get("/economy/future")
def tactical_future_economy(
    current_avg_money: int = Query(default=2500),
    loss_streak: int = Query(default=1),
    rounds_ahead: int = Query(default=3, ge=1, le=5),
    side: str = Query(default="TR"),
) -> dict[str, Any]:
    return simulate_future_economy(current_avg_money, loss_streak, rounds_ahead, side)


@router.get("/economy/buy")
def tactical_individual_buy(
    money: int = Query(default=4700),
    side: str = Query(default="TR"),
    team_call: str = Query(default="FULL_BUY"),
) -> dict[str, Any]:
    return recommend_individual_buy(money, side, team_call)


@router.get("/match-center")
def tactical_match_center() -> dict[str, Any]:
    return build_gsi_match_center_snapshot(ws_manager.last_gsi_payload)
