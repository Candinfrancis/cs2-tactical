import json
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
    trajectory_json: str = "[]",
    world_from_x: float | None = None,
    world_from_y: float | None = None,
    world_from_z: float | None = None,
    pitch: float | None = None,
    yaw: float | None = None,
) -> None:
    """Clusters near-identical Pro utility throws and increments usage_count while preserving a canonical exemplar."""
    existing = conn.execute(
        """
        SELECT id, from_x, from_y, to_x, to_y, usage_count,
               trajectory_json, world_from_x, pitch, yaw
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
            # Never average trajectory_json, world_from_*, pitch, or yaw — keep canonical exemplar
            keep_traj = row["trajectory_json"] if (row["trajectory_json"] and row["trajectory_json"] != "[]") else trajectory_json
            has_canonical = row["world_from_x"] is not None and row["pitch"] is not None and row["yaw"] is not None
            conn.execute(
                """
                UPDATE pro_real_utilities
                SET from_x = ?, from_y = ?, to_x = ?, to_y = ?,
                    usage_count = ?,
                    trajectory_json = ?,
                    world_from_x = COALESCE(world_from_x, ?),
                    world_from_y = COALESCE(world_from_y, ?),
                    world_from_z = COALESCE(world_from_z, ?),
                    pitch = COALESCE(pitch, ?),
                    yaw = COALESCE(yaw, ?),
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    round((float(row["from_x"]) * n + from_x) / new_n, 2),
                    round((float(row["from_y"]) * n + from_y) / new_n, 2),
                    round((float(row["to_x"]) * n + to_x) / new_n, 2),
                    round((float(row["to_y"]) * n + to_y) / new_n, 2),
                    new_n,
                    keep_traj,
                    None if has_canonical else world_from_x,
                    None if has_canonical else world_from_y,
                    None if has_canonical else world_from_z,
                    None if has_canonical else pitch,
                    None if has_canonical else yaw,
                    row["id"],
                ),
            )
            return

    conn.execute(
        """
        INSERT INTO pro_real_utilities (
            map_slug, side, utility_type, from_x, from_y, to_x, to_y,
            callout_from, callout_to, throw_type, usage_count, source_demo,
            trajectory_json, world_from_x, world_from_y, world_from_z, pitch, yaw
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pro Demo', 1, ?, ?, ?, ?, ?, ?, ?)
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
            trajectory_json,
            world_from_x,
            world_from_y,
            world_from_z,
            pitch,
            yaw,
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
            player=["X", "Y", "Z", "pitch", "yaw", "team_name"],
        )
    )

    # Extract real ballistic grenade trajectories when available
    traj_by_entity: dict[int, list[dict[str, Any]]] = {}
    try:
        gdf = parser.parse_grenades()
        grows = gdf.to_dict(orient="records") if hasattr(gdf, "to_dict") else (list(gdf) if gdf else [])
        for gr in grows:
            eid = gr.get("entity_id") or gr.get("grenade_entity_id")
            gx, gy, gz, gtick = gr.get("X"), gr.get("Y"), gr.get("Z"), gr.get("tick")
            if eid is None or None in (gx, gy, gtick):
                continue
            if any(v != v for v in (gx, gy)):
                continue
            traj_by_entity.setdefault(int(eid), []).append(
                {"tick": int(gtick), "x": float(gx), "y": float(gy), "z": float(gz) if gz is not None and gz == gz else 0.0}
            )
    except Exception:
        traj_by_entity = {}

    def _build_trajectory_json(entity_id: Any) -> str:
        if entity_id is None:
            return "[]"
        pts = traj_by_entity.get(int(entity_id))
        if not pts or len(pts) < 2:
            return "[]"
        pts_sorted = sorted(pts, key=lambda p: p["tick"])
        t0 = pts_sorted[0]["tick"]
        tspan = max(1, pts_sorted[-1]["tick"] - t0)
        # Downsample to at most 10 waypoints
        step = max(1, len(pts_sorted) // 9)
        sampled = pts_sorted[::step]
        if sampled[-1] is not pts_sorted[-1]:
            sampled.append(pts_sorted[-1])
        out: list[dict[str, Any]] = []
        for sp in sampled:
            rx, ry = world_xy_to_radar_pct(map_slug, sp["x"], sp["y"])
            out.append(
                {
                    "t": round((sp["tick"] - t0) / float(tspan), 3),
                    "x": rx,
                    "y": ry,
                    "z": round(sp["z"], 1),
                }
            )
        return json.dumps(out)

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
            uz = r.get("user_Z")
            upitch, uyaw = r.get("user_pitch"), r.get("user_yaw")
            traj_str = _build_trajectory_json(r.get("entityid") or r.get("entity_id"))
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
                trajectory_json=traj_str,
                world_from_x=round(float(ux), 2),
                world_from_y=round(float(uy), 2),
                world_from_z=round(float(uz), 2) if uz is not None and uz == uz else None,
                pitch=round(float(upitch), 2) if upitch is not None and upitch == upitch else None,
                yaw=round(float(uyaw), 2) if uyaw is not None and uyaw == uyaw else None,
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
