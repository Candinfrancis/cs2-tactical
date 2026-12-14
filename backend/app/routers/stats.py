from fastapi import APIRouter

from app.db import get_db
from app.models import (
    EconomyRecommendationOut,
    EconomyRequest,
    UtilityEfficiencyOut,
    WeaponStatsIn,
    WeaponStatsOut,
    WsEvent,
    ZoneStatsIn,
    ZoneStatsOut,
)
from app.services.economy import build_economy_recommendation
from app.ws import ws_manager


router = APIRouter(prefix="/api", tags=["Stats & Economy"])


@router.get("/stats/weapons", response_model=list[WeaponStatsOut])
def list_weapon_stats() -> list[WeaponStatsOut]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM player_weapon_stats ORDER BY buys_count DESC, kills DESC"
        ).fetchall()
    return [
        WeaponStatsOut(
            id=r["id"],
            weapon_name=r["weapon_name"],
            category=r["category"],
            matches_played=r["matches_played"],
            buys_count=r["buys_count"],
            kills=r["kills"],
            deaths=r["deaths"],
            adr=r["adr"],
            hs_pct=r["hs_pct"],
            win_rate_pct=r["win_rate_pct"],
            kd_ratio=round(r["kills"] / max(r["deaths"], 1), 2),
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.put("/stats/weapons", response_model=WeaponStatsOut)
def upsert_weapon_stats(payload: WeaponStatsIn) -> WeaponStatsOut:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO player_weapon_stats (
                weapon_name, category, matches_played, buys_count,
                kills, deaths, adr, hs_pct, win_rate_pct, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(weapon_name) DO UPDATE SET
                category = excluded.category,
                matches_played = excluded.matches_played,
                buys_count = excluded.buys_count,
                kills = excluded.kills,
                deaths = excluded.deaths,
                adr = excluded.adr,
                hs_pct = excluded.hs_pct,
                win_rate_pct = excluded.win_rate_pct,
                updated_at = datetime('now')
            """,
            (
                payload.weapon_name,
                payload.category,
                payload.matches_played,
                payload.buys_count,
                payload.kills,
                payload.deaths,
                payload.adr,
                payload.hs_pct,
                payload.win_rate_pct,
            ),
        )
        r = conn.execute(
            "SELECT * FROM player_weapon_stats WHERE weapon_name = ?",
            (payload.weapon_name,),
        ).fetchone()
    return WeaponStatsOut(
        id=r["id"],
        weapon_name=r["weapon_name"],
        category=r["category"],
        matches_played=r["matches_played"],
        buys_count=r["buys_count"],
        kills=r["kills"],
        deaths=r["deaths"],
        adr=r["adr"],
        hs_pct=r["hs_pct"],
        win_rate_pct=r["win_rate_pct"],
        kd_ratio=round(r["kills"] / max(r["deaths"], 1), 2),
        updated_at=r["updated_at"],
    )


@router.get("/stats/zones/{map_slug}", response_model=list[ZoneStatsOut])
def list_zone_stats(map_slug: str) -> list[ZoneStatsOut]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM player_zone_stats
            WHERE map_slug = ?
            ORDER BY engagements DESC
            """,
            (map_slug.lower(),),
        ).fetchall()
    return [
        ZoneStatsOut(
            id=r["id"],
            map_slug=r["map_slug"],
            callout_name=r["callout_name"],
            side=r["side"],
            engagements=r["engagements"],
            kills=r["kills"],
            deaths=r["deaths"],
            opening_kills=r["opening_kills"],
            opening_deaths=r["opening_deaths"],
            success_rate_pct=round((r["kills"] / max(r["engagements"], 1)) * 100.0, 1),
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.put("/stats/zones", response_model=ZoneStatsOut)
def upsert_zone_stats(payload: ZoneStatsIn) -> ZoneStatsOut:
    slug = payload.map_slug.lower()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO player_zone_stats (
                map_slug, callout_name, side, engagements, kills, deaths,
                opening_kills, opening_deaths, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(map_slug, callout_name, side) DO UPDATE SET
                engagements = excluded.engagements,
                kills = excluded.kills,
                deaths = excluded.deaths,
                opening_kills = excluded.opening_kills,
                opening_deaths = excluded.opening_deaths,
                updated_at = datetime('now')
            """,
            (
                slug,
                payload.callout_name,
                payload.side,
                payload.engagements,
                payload.kills,
                payload.deaths,
                payload.opening_kills,
                payload.opening_deaths,
            ),
        )
        r = conn.execute(
            """
            SELECT * FROM player_zone_stats
            WHERE map_slug = ? AND callout_name = ? AND side = ?
            """,
            (slug, payload.callout_name, payload.side),
        ).fetchone()
    return ZoneStatsOut(
        id=r["id"],
        map_slug=r["map_slug"],
        callout_name=r["callout_name"],
        side=r["side"],
        engagements=r["engagements"],
        kills=r["kills"],
        deaths=r["deaths"],
        opening_kills=r["opening_kills"],
        opening_deaths=r["opening_deaths"],
        success_rate_pct=round((r["kills"] / max(r["engagements"], 1)) * 100.0, 1),
        updated_at=r["updated_at"],
    )


@router.get("/stats/utility", response_model=list[UtilityEfficiencyOut])
def list_utility_efficiency() -> list[UtilityEfficiencyOut]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM utility_efficiency ORDER BY map_slug ASC").fetchall()
    return [
        UtilityEfficiencyOut(
            id=r["id"],
            map_slug=r["map_slug"],
            bought_count=r["bought_count"],
            thrown_count=r["thrown_count"],
            wasted_on_death_count=r["wasted_on_death_count"],
            flash_assists=r["flash_assists"],
            usage_rate_pct=round((r["thrown_count"] / max(r["bought_count"], 1)) * 100.0, 1),
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.post("/economy/recommend", response_model=EconomyRecommendationOut)
async def recommend_economy(payload: EconomyRequest) -> EconomyRecommendationOut:
    with get_db() as conn:
        rec = build_economy_recommendation(conn, payload)
    await ws_manager.broadcast(WsEvent(type="ECONOMY_UPDATED", payload=rec.model_dump()))
    return rec
