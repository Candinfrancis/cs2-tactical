"""Multi-match chronological trend analytics across coaching categories."""

import sqlite3
from typing import Any


def _build_category(
    key: str,
    label_pt: str,
    unit: str,
    series: list[dict[str, Any]],
) -> dict[str, Any]:
    values = [float(p["value"]) for p in series]
    if not values:
        return {
            "key": key,
            "label_pt": label_pt,
            "unit": unit,
            "current_avg": 0.0,
            "previous_avg": 0.0,
            "delta": 0.0,
            "direction": "flat",
            "points": [],
        }

    split_idx = max(1, len(values) // 2)
    if len(values) >= 6:
        prev_vals = values[:-5]
        curr_vals = values[-5:]
    else:
        prev_vals = values[:split_idx]
        curr_vals = values[split_idx:] or values

    prev_avg = round(sum(prev_vals) / len(prev_vals), 2)
    curr_avg = round(sum(curr_vals) / len(curr_vals), 2)
    delta = round(curr_avg - prev_avg, 2)
    direction = "up" if delta > 0.2 else ("down" if delta < -0.2 else "flat")

    return {
        "key": key,
        "label_pt": label_pt,
        "unit": unit,
        "current_avg": curr_avg,
        "previous_avg": prev_avg,
        "delta": delta,
        "direction": direction,
        "points": series,
    }


def compute_player_trends(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    params: list[Any] = []
    player_filter = ""
    if player_name and player_name.strip():
        player_filter = "AND LOWER(mps.player_name) = LOWER(?)"
        params.append(player_name.strip())
    params.append(limit)

    rows = conn.execute(
        f"""
        SELECT
            m.id AS match_id,
            m.map_slug,
            m.total_rounds,
            mps.player_name,
            mps.adr,
            mps.kd_ratio,
            mps.hs_pct,
            mps.opening_kills,
            mps.opening_deaths,
            mps.utility_thrown
        FROM matches m
        JOIN match_players mps ON mps.match_id = m.id
        WHERE COALESCE(m.demo_type, 'mine') = 'mine'
          {player_filter}
        ORDER BY m.id DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()

    ordered = list(reversed(rows))
    if not ordered:
        return {"player_name": player_name or "", "matches_count": 0, "categories": []}

    resolved_player = str(ordered[-1]["player_name"])
    mira_pts: list[dict[str, Any]] = []
    adr_pts: list[dict[str, Any]] = []
    open_pts: list[dict[str, Any]] = []
    util_pts: list[dict[str, Any]] = []
    kd_pts: list[dict[str, Any]] = []

    for r in ordered:
        mid = int(r["match_id"])
        mslug = str(r["map_slug"])
        rounds = max(1, int(r["total_rounds"] or 1))
        ok = int(r["opening_kills"] or 0)
        od = int(r["opening_deaths"] or 0)
        open_pct = round((ok / max(1, ok + od)) * 100.0, 1) if (ok + od) > 0 else 50.0
        util_pr = round(int(r["utility_thrown"] or 0) / float(rounds), 2)

        mira_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["hs_pct"] or 0.0), 1)})
        adr_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["adr"] or 0.0), 1)})
        open_pts.append({"match_id": mid, "map_slug": mslug, "value": open_pct})
        util_pts.append({"match_id": mid, "map_slug": mslug, "value": util_pr})
        kd_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["kd_ratio"] or 0.0), 2)})

    return {
        "player_name": resolved_player,
        "matches_count": len(ordered),
        "categories": [
            _build_category("mira", "Mira (HS%)", "%", mira_pts),
            _build_category("adr", "Impacto (ADR)", "", adr_pts),
            _build_category("openings", "Openings", "%", open_pts),
            _build_category("utility", "Utilitários/Ronda", "", util_pts),
            _build_category("kd", "Trocas & K/D", "", kd_pts),
        ],
    }
