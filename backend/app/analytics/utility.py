import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


UTILITY_WEAPONS = {"HEGRENADE", "INFERNO", "MOLOTOV", "INCGRENADE", "FLASHBANG", "SMOKEGRENADE"}


def analyze_utility_from_demo(demo: NormalizedDemo) -> dict[str, Any]:
    """Aggregates grenade counts, flash-assisted kills, and utility damage per player."""
    rounds_count = max(len(demo.rounds), 1)
    by_type: dict[str, int] = {}
    per_player: dict[str, dict[str, Any]] = {}

    for g in demo.grenades:
        by_type[g.grenade_type] = by_type.get(g.grenade_type, 0) + 1
        if g.thrower_name:
            st = per_player.setdefault(
                g.thrower_name,
                {"thrown": 0, "flash_assists": 0, "utility_damage": 0, "by_type": {}},
            )
            st["thrown"] += 1
            st["by_type"][g.grenade_type] = st["by_type"].get(g.grenade_type, 0) + 1

    for k in demo.kills:
        if k.assisted_flash and k.attacker_name:
            st = per_player.setdefault(
                k.attacker_name,
                {"thrown": 0, "flash_assists": 0, "utility_damage": 0, "by_type": {}},
            )
            st["flash_assists"] += 1

    for d in demo.damages:
        w = d.weapon.upper().replace("-", "").replace(" ", "")
        if any(u in w for u in ("HE", "MOLOTOV", "INC", "INFERNO")) and d.attacker_name:
            st = per_player.setdefault(
                d.attacker_name,
                {"thrown": 0, "flash_assists": 0, "utility_damage": 0, "by_type": {}},
            )
            st["utility_damage"] += d.dmg_health

    players = []
    for name, s in sorted(per_player.items(), key=lambda item: item[1]["thrown"], reverse=True):
        players.append(
            {
                "player_name": name,
                "utility_thrown": s["thrown"],
                "utility_per_round": round(s["thrown"] / rounds_count, 2),
                "flash_assists": s["flash_assists"],
                "utility_damage": s["utility_damage"],
                "by_type": s["by_type"],
            }
        )

    return {
        "total_utility_thrown": len(demo.grenades),
        "by_type": by_type,
        "players": players,
    }


def get_utility_summary(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Aggregates persisted utility_thrown, flash_assists, and utility/round per player."""
    sql = """
        SELECT mp.player_name,
               SUM(mp.utility_thrown) AS thrown,
               SUM(mp.flash_assists) AS flash_assists,
               SUM(COALESCE(m.total_rounds, 1)) AS rounds,
               COUNT(DISTINCT mp.match_id) AS matches
        FROM match_players mp
        JOIN matches m ON mp.match_id = m.id
    """
    params: tuple[Any, ...] = ()
    if map_slug:
        sql += " WHERE m.map_slug = ?"
        params = (map_slug.lower(),)
    sql += " GROUP BY LOWER(mp.player_name) ORDER BY thrown DESC"

    rows = conn.execute(sql, params).fetchall()
    players = []
    for r in rows:
        thrown = int(r["thrown"] or 0)
        rounds = max(int(r["rounds"] or 1), 1)
        players.append(
            {
                "player_name": r["player_name"],
                "matches": int(r["matches"] or 0),
                "utility_thrown": thrown,
                "flash_assists": int(r["flash_assists"] or 0),
                "utility_per_round": round(thrown / rounds, 2),
            }
        )
    return {"map_slug": map_slug.lower() if map_slug else "all", "players": players}
