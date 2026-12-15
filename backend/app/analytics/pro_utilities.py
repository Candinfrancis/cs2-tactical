import sqlite3
from pathlib import Path
from typing import Any

from app.analytics.coord_mapper import (
    load_map_callout_coords,
    nearest_callout,
    world_xy_to_radar_pct,
)
from app.analytics.normalizer import normalize_side
from app.services.demo_parser import _ensure_decompressed


def upsert_pro_real_utility(
    conn: sqlite3.Connection,
    *,
    map_slug: str,
    side: str,
    utility_type: str,
    from_x: float,
    from_y: float,
    to_x: float,
    to_y: float,
    callout_from: str,
    callout_to: str,
    source_demo: str = "",
) -> None:
    """Clusters near-identical Pro utility throws (within ~4% radar radius) and increments usage_count."""
    existing = conn.execute(
        """
        SELECT id, from_x, from_y, to_x, to_y, usage_count
        FROM pro_real_utilities
        WHERE map_slug = ? AND side = ? AND utility_type = ?
        """,
        (map_slug, side, utility_type),
    ).fetchall()

    for row in existing:
        d_to = ((float(row["to_x"]) - to_x) ** 2 + (float(row["to_y"]) - to_y) ** 2) ** 0.5
        d_from = ((float(row["from_x"]) - from_x) ** 2 + (float(row["from_y"]) - from_y) ** 2) ** 0.5
        if d_to <= 4.0 and d_from <= 8.0:
            n = int(row["usage_count"] or 1)
            new_n = n + 1
            conn.execute(
                """
                UPDATE pro_real_utilities
                SET from_x = ?, from_y = ?, to_x = ?, to_y = ?,
                    usage_count = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    round((float(row["from_x"]) * n + from_x) / new_n, 2),
                    round((float(row["from_y"]) * n + from_y) / new_n, 2),
                    round((float(row["to_x"]) * n + to_x) / new_n, 2),
                    round((float(row["to_y"]) * n + to_y) / new_n, 2),
                    new_n,
                    row["id"],
                ),
            )
            return

    conn.execute(
        """
        INSERT INTO pro_real_utilities (
            map_slug, side, utility_type, from_x, from_y, to_x, to_y,
            callout_from, callout_to, throw_type, usage_count, source_demo
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pro Demo', 1, ?)
        """,
        (
            map_slug,
            side,
            utility_type,
            round(from_x, 2),
            round(from_y, 2),
            round(to_x, 2),
            round(to_y, 2),
            callout_from,
            callout_to,
            source_demo,
        ),
    )


def extract_pro_utilities_from_demo(
    conn: sqlite3.Connection,
    demo_file: Path,
) -> dict[str, int]:
    """Extracts real Smoke, Flash, and Molotov throws (from_xy -> to_xy) from a Pro demo."""
    from demoparser2 import DemoParser  # type: ignore[import-not-found]

    decompressed = _ensure_decompressed(demo_file)
    parser = DemoParser(str(decompressed))
    header = parser.parse_header()
    raw_map = str(header.get("map_name", "unknown")).lower().replace("de_", "")
    map_slug = "dust2" if raw_map in ("dust_2", "dustii") else raw_map

    callout_coords = load_map_callout_coords(conn, map_slug)
    events = dict(
        parser.parse_events(
            ["smokegrenade_detonate", "flashbang_detonate", "inferno_startburn"],
            player=["X", "Y", "team_name"],
        )
    )

    mapping = [
        ("smokegrenade_detonate", "SMOKE"),
        ("flashbang_detonate", "FLASH"),
        ("inferno_startburn", "MOLOTOV"),
    ]
    extracted = 0
    for ev_name, utype in mapping:
        df = events.get(ev_name)
        if df is None:
            continue
        rows = df.to_dict(orient="records") if hasattr(df, "to_dict") else list(df)
        for r in rows:
            side = normalize_side(r.get("user_team_name"))
            if side not in ("CT", "TR"):
                continue
            ux, uy = r.get("user_X"), r.get("user_Y")
            tx, ty = r.get("x"), r.get("y")
            if None in (ux, uy, tx, ty):
                continue
            if any(v != v for v in (ux, uy, tx, ty)):  # NaN check
                continue
            from_rx, from_ry = world_xy_to_radar_pct(map_slug, float(ux), float(uy))
            to_rx, to_ry = world_xy_to_radar_pct(map_slug, float(tx), float(ty))
            # Filter out invalid/out-of-bounds points
            if not (2.0 <= from_rx <= 98.0 and 2.0 <= from_ry <= 98.0):
                continue
            if not (2.0 <= to_rx <= 98.0 and 2.0 <= to_ry <= 98.0):
                continue
            c_from = nearest_callout(from_rx, from_ry, callout_coords)
            c_to = nearest_callout(to_rx, to_ry, callout_coords)
            upsert_pro_real_utility(
                conn,
                map_slug=map_slug,
                side=side,
                utility_type=utype,
                from_x=from_rx,
                from_y=from_ry,
                to_x=to_rx,
                to_y=to_ry,
                callout_from=c_from if c_from != "Unknown" else "",
                callout_to=c_to if c_to != "Unknown" else "",
                source_demo=decompressed.name,
            )
            extracted += 1

    return {"map_slug": map_slug, "extracted": extracted}


def list_pro_real_utilities(
    conn: sqlite3.Connection,
    map_slug: str,
    side: str | None = None,
    utility_type: str | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    clauses = ["map_slug = ?"]
    params: list[Any] = [map_slug.lower()]
    if side:
        clauses.append("side = ?")
        params.append(side.upper())
    if utility_type:
        clauses.append("utility_type = ?")
        params.append(utility_type.upper())
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT * FROM pro_real_utilities
        WHERE {' AND '.join(clauses)}
        ORDER BY usage_count DESC, id ASC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]
