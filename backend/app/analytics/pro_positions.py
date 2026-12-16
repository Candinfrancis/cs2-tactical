"""Aggregates and queries Pro player positions strictly by map, side (CT/TR), and round timing."""

import math
import sqlite3
from pathlib import Path
from typing import Any

from app.analytics.coord_mapper import load_map_callout_coords, nearest_callout
from app.analytics.round_replay import extract_round_frames_from_demo
from app.tactical.radar_collision import is_line_clear_of_solids


def aggregate_pro_positions_from_demo(
    conn: sqlite3.Connection,
    demo_file: Path,
    map_slug: str,
    parser: Any | None = None,
) -> int:
    """Extracts Pro player frames and aggregates them into pro_position_anchors by (map, side, time_bucket, callout)."""
    frames = extract_round_frames_from_demo(demo_file, map_slug, parser=parser)
    if not frames:
        return 0

    callout_coords = load_map_callout_coords(conn, map_slug)
    buckets: dict[tuple[str, int, str], list[tuple[float, float, float, int]]] = {}
    for _rnum, t_sec, _pname, side, rx, ry, yaw, is_alive, *_ in frames:
        if side not in ("CT", "TR") or t_sec > 45.0:
            continue
        tb = int(t_sec // 3) * 3
        callout = nearest_callout(rx, ry, callout_coords) or "Mapa"
        buckets.setdefault((side, tb, callout), []).append((rx, ry, yaw, is_alive))

    updated = 0
    for (side, tb, callout), pts in buckets.items():
        n_new = len(pts)
        avg_x = sum(p[0] for p in pts) / n_new
        avg_y = sum(p[1] for p in pts) / n_new
        avg_yaw = sum(p[2] for p in pts) / n_new
        surv = (sum(p[3] for p in pts) / n_new) * 100.0

        existing = conn.execute(
            """
            SELECT radar_x, radar_y, yaw, survival_rate_pct, sample_count
            FROM pro_position_anchors
            WHERE map_slug = ? AND side = ? AND time_bucket = ? AND callout = ?
            """,
            (map_slug, side, tb, callout),
        ).fetchone()
        if existing:
            n_old = int(existing["sample_count"])
            n_tot = n_old + n_new
            bx = (float(existing["radar_x"]) * n_old + avg_x * n_new) / n_tot
            by = (float(existing["radar_y"]) * n_old + avg_y * n_new) / n_tot
            byaw = (float(existing["yaw"]) * n_old + avg_yaw * n_new) / n_tot
            bsurv = (float(existing["survival_rate_pct"]) * n_old + surv * n_new) / n_tot
            conn.execute(
                """
                UPDATE pro_position_anchors
                SET radar_x = ?, radar_y = ?, yaw = ?, survival_rate_pct = ?, sample_count = ?, updated_at = datetime('now')
                WHERE map_slug = ? AND side = ? AND time_bucket = ? AND callout = ?
                """,
                (round(bx, 2), round(by, 2), round(byaw, 1), round(bsurv, 1), n_tot, map_slug, side, tb, callout),
            )
        else:
            conn.execute(
                """
                INSERT INTO pro_position_anchors (
                    map_slug, side, time_bucket, callout, radar_x, radar_y, yaw, survival_rate_pct, sample_count
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (map_slug, side, tb, callout, round(avg_x, 2), round(avg_y, 2), round(avg_yaw, 1), round(surv, 1), n_new),
            )
        updated += 1
    return updated


def find_best_pro_position(
    conn: sqlite3.Connection,
    map_slug: str,
    side: str,
    t_sec: float,
    near_xy: tuple[float, float],
    callout: str = "",
) -> dict[str, Any] | None:
    """Finds the best Pro anchor for the EXACT map_slug, side (CT/TR), and round timing window."""
    clean_side = "CT" if str(side).upper() == "CT" else "TR"
    tb = int(max(0.0, t_sec) // 3) * 3
    rows = conn.execute(
        """
        SELECT time_bucket, callout, radar_x, radar_y, yaw, survival_rate_pct, sample_count
        FROM pro_position_anchors
        WHERE map_slug = ? AND side = ? AND ABS(time_bucket - ?) <= 6
        ORDER BY sample_count DESC
        LIMIT 40
        """,
        (map_slug.lower(), clean_side, tb),
    ).fetchall()
    if not rows:
        return None

    callout_l = callout.strip().lower()
    best_row: dict[str, Any] | None = None
    best_score = 999999.0
    for r in rows:
        rx, ry = float(r["radar_x"]), float(r["radar_y"])
        dist = math.hypot(rx - near_xy[0], ry - near_xy[1])
        # Must be in the same local area (2%..22%) and clear of solid walls
        if dist < 1.5 or dist > 22.0:
            continue
        if not is_line_clear_of_solids(map_slug, near_xy[0], near_xy[1], rx, ry, max_solid_ratio=0.08):
            continue
        c_bonus = -10.0 if (callout_l and callout_l in str(r["callout"]).lower()) else 0.0
        surv_bonus = -(float(r["survival_rate_pct"]) * 0.08)
        score = dist + c_bonus + surv_bonus
        if score < best_score:
            best_score = score
            best_row = dict(r)
    return best_row


def get_pro_positions_summary(conn: sqlite3.Connection, map_slug: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT side, callout, ROUND(AVG(survival_rate_pct), 1) AS avg_survival_pct, SUM(sample_count) AS samples
        FROM pro_position_anchors
        WHERE map_slug = ?
        GROUP BY side, callout
        ORDER BY samples DESC
        LIMIT 10
        """,
        (map_slug.lower(),),
    ).fetchall()
    return [dict(r) for r in rows]
