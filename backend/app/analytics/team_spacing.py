"""Team spacing & isolated peek analyzer using death events and round player frames."""

import math
import sqlite3
from typing import Any


TRADABLE_MAX_UNITS = 650.0
ISOLATED_MIN_UNITS = 900.0
RADAR_PCT_TO_UNITS = 42.0


def classify_spacing(distance_units: float) -> str:
    if distance_units <= TRADABLE_MAX_UNITS:
        return "TRADABLE"
    if distance_units >= ISOLATED_MIN_UNITS:
        return "ISOLATED"
    return "MEDIUM"


def compute_spacing_stats(distances_units: list[float]) -> dict[str, Any]:
    if not distances_units:
        return {
            "avg_teammate_spacing_units": 0.0,
            "isolated_peeks_count": 0,
            "tradable_deaths_count": 0,
        }
    avg_u = round(sum(distances_units) / len(distances_units), 1)
    isolated = sum(1 for d in distances_units if d >= ISOLATED_MIN_UNITS)
    tradable = sum(1 for d in distances_units if d <= TRADABLE_MAX_UNITS)
    return {
        "avg_teammate_spacing_units": avg_u,
        "isolated_peeks_count": isolated,
        "tradable_deaths_count": tradable,
    }


def compute_and_persist_team_spacing(conn: sqlite3.Connection, match_id: int) -> int:
    """Computes nearest-alive-teammate distance at each death from round_player_frames + demo_events_xy."""
    deaths = conn.execute(
        """
        SELECT round_num, player_name, side, radar_x, radar_y
        FROM demo_events_xy
        WHERE match_id = ? AND event_type = 'DEATH'
        """,
        (match_id,),
    ).fetchall()
    if not deaths:
        return 0

    frames = conn.execute(
        """
        SELECT round_num, t_sec, player_name, side, radar_x, radar_y, is_alive
        FROM round_player_frames
        WHERE match_id = ? AND is_alive = 1
        ORDER BY round_num ASC, t_sec ASC
        """,
        (match_id,),
    ).fetchall()
    if not frames:
        return 0

    frames_by_round: dict[int, list[dict[str, Any]]] = {}
    for f in frames:
        frames_by_round.setdefault(int(f["round_num"]), []).append(dict(f))

    distances_by_player: dict[str, list[float]] = {}
    for d in deaths:
        rnum = int(d["round_num"])
        pname = str(d["player_name"] or "").strip()
        pside = str(d["side"] or "").upper()
        dx = float(d["radar_x"] or 0.0)
        dy = float(d["radar_y"] or 0.0)
        r_frames = frames_by_round.get(rnum, [])
        if not pname or not r_frames:
            continue

        # Find snapshot closest to victim's death position, then measure nearest alive teammate
        teammates = [
            f
            for f in r_frames
            if str(f["side"]).upper() == pside
            and str(f["player_name"]).strip().lower() != pname.lower()
        ]
        if not teammates:
            continue

        # Group by t_sec and pick latest snapshot where victim was near (dx, dy)
        by_t: dict[float, list[dict[str, Any]]] = {}
        for f in r_frames:
            by_t.setdefault(float(f["t_sec"]), []).append(f)

        best_t: float | None = None
        best_victim_dist = 999999.0
        for t_sec, snap in by_t.items():
            for f in snap:
                if str(f["player_name"]).strip().lower() == pname.lower():
                    vd = math.hypot(float(f["radar_x"]) - dx, float(f["radar_y"]) - dy)
                    if vd < best_victim_dist:
                        best_victim_dist = vd
                        best_t = t_sec

        snap = by_t.get(best_t, []) if best_t is not None else r_frames
        mates_at_t = [
            f
            for f in snap
            if str(f["side"]).upper() == pside
            and str(f["player_name"]).strip().lower() != pname.lower()
        ]
        if not mates_at_t:
            continue
        min_radar_dist = min(
            math.hypot(float(m["radar_x"]) - dx, float(m["radar_y"]) - dy)
            for m in mates_at_t
        )
        distances_by_player.setdefault(pname, []).append(min_radar_dist * RADAR_PCT_TO_UNITS)

    updated = 0
    for pname, dists in distances_by_player.items():
        stats = compute_spacing_stats(dists)
        conn.execute(
            """
            INSERT INTO player_aim_mechanics (
                match_id, player_name, avg_teammate_spacing_units,
                isolated_peeks_count, tradable_deaths_count, updated_at
            )
            VALUES (?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(match_id, player_name) DO UPDATE SET
                avg_teammate_spacing_units = excluded.avg_teammate_spacing_units,
                isolated_peeks_count = excluded.isolated_peeks_count,
                tradable_deaths_count = excluded.tradable_deaths_count,
                updated_at = datetime('now')
            """,
            (
                match_id,
                pname,
                stats["avg_teammate_spacing_units"],
                stats["isolated_peeks_count"],
                stats["tradable_deaths_count"],
            ),
        )
        updated += 1
    return updated
