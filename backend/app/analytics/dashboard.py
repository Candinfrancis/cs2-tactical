import sqlite3
from typing import Any

from app.analytics.clutches import get_clutch_summary
from app.analytics.history import compute_session_fatigue_stats, get_historical_performance
from app.analytics.map_side_stats import compute_map_and_side_stats
from app.analytics.openings import get_opening_duels_summary
from app.analytics.player_stats import list_tracked_players
from app.analytics.trades import get_trade_summary
from app.analytics.utility import get_utility_summary
from app.analytics.weapon_stats import get_weapon_analytics


def get_performance_dashboard(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Aggregates all Phase 1 KPIs into a single dashboard payload."""
    return {
        "player_name": player_name or "all",
        "map_slug": map_slug.lower() if map_slug else "all",
        "history": get_historical_performance(conn, player_name=player_name, limit=15),
        "maps": compute_map_and_side_stats(conn, map_slug=map_slug),
        "weapons": get_weapon_analytics(conn),
        "openings": get_opening_duels_summary(conn, map_slug=map_slug),
        "trades": get_trade_summary(conn, map_slug=map_slug),
        "clutches": get_clutch_summary(conn, map_slug=map_slug),
        "utility": get_utility_summary(conn, map_slug=map_slug),
        "sessions": compute_session_fatigue_stats(conn, player_name=player_name),
        "top_players": list_tracked_players(conn, limit=10),
    }
