"""Validates CS2 radar overviews, PNG masks, callouts, and raw demo coordinate alignment."""

import sqlite3
from pathlib import Path
from typing import Any

from app.tactical.radar import MAP_RADAR_META, world_to_radar
from app.tactical.radar_collision import RADARS_DIR, _load_radar_mask


def project_raw_xy_unclamped(map_slug: str, x: float, y: float) -> tuple[float, float]:
    """Projects Source 2 world (x, y) to 0..100 radar percentages without clamping."""
    rc = world_to_radar(map_slug, x, y)
    return round(rc["radar_x"] / 10.24, 2), round(rc["radar_y"] / 10.24, 2)


def validate_raw_world_points(
    map_slug: str,
    points: list[tuple[float, float]],
) -> dict[str, Any]:
    """Checks whether unclamped world (x, y) coordinates fit inside [2.0, 98.0] on the radar."""
    slug = map_slug.lower().strip()
    if not points:
        return {"map_slug": slug, "sample_points": 0, "in_bounds_pct": 100.0, "status": "NO_DATA"}

    out_of_bounds = 0
    for x, y in points:
        rx, ry = project_raw_xy_unclamped(slug, x, y)
        if not (2.0 <= rx <= 98.0 and 2.0 <= ry <= 98.0):
            out_of_bounds += 1

    in_bounds_pct = round(((len(points) - out_of_bounds) / len(points)) * 100.0, 1)
    status = "OK" if in_bounds_pct >= 95.0 else "MISALIGNED"
    return {
        "map_slug": slug,
        "sample_points": len(points),
        "out_of_bounds_count": out_of_bounds,
        "in_bounds_pct": in_bounds_pct,
        "status": status,
    }


def validate_radars_from_db(conn: sqlite3.Connection) -> dict[str, Any]:
    """Audits radar PNG availability, callout bounds, edge clamping, and solid-mask hits."""
    results: list[dict[str, Any]] = []
    warnings_count = 0

    for slug, meta in sorted(MAP_RADAR_META.items()):
        png_exists = (RADARS_DIR / f"{slug}.png").exists()
        loaded = _load_radar_mask(slug) if png_exists else None

        callout_rows = conn.execute(
            """
            SELECT c.radar_x, c.radar_y
            FROM callouts c
            JOIN maps m ON c.map_id = m.id
            WHERE m.slug = ?
            """,
            (slug,),
        ).fetchall()
        bad_callouts = sum(
            1
            for r in callout_rows
            if not (0.0 <= float(r["radar_x"]) <= 100.0 and 0.0 <= float(r["radar_y"]) <= 100.0)
        )

        ev_rows = conn.execute(
            """
            SELECT e.radar_x, e.radar_y, e.event_type
            FROM demo_events_xy e
            JOIN matches m ON m.id = e.match_id
            WHERE LOWER(m.map_slug) = ? AND e.event_type IN ('KILL', 'DEATH')
            ORDER BY e.id DESC
            LIMIT 1000
            """,
            (slug,),
        ).fetchall()

        edge_clamped = 0
        solid_hits = 0
        for r in ev_rows:
            rx, ry = float(r["radar_x"]), float(r["radar_y"])
            if rx <= 0.5 or rx >= 99.5 or ry <= 0.5 or ry >= 99.5:
                edge_clamped += 1
            if loaded is not None:
                w, h, mask = loaded
                px = max(0, min(w - 1, int((rx / 100.0) * (w - 1))))
                py = max(0, min(h - 1, int((ry / 100.0) * (h - 1))))
                if mask[py * w + px] == 0:
                    solid_hits += 1

        ev_total = len(ev_rows)
        clamped_pct = round((edge_clamped / ev_total) * 100.0, 1) if ev_total else 0.0
        solid_pct = round((solid_hits / ev_total) * 100.0, 1) if (ev_total and loaded) else 0.0

        issues: list[str] = []
        if not png_exists:
            issues.append(f"PNG em falta: {slug}.png")
        if bad_callouts > 0:
            issues.append(f"{bad_callouts} callouts fora de [0, 100]")
        if ev_total >= 10 and clamped_pct > 5.0:
            issues.append(f"{clamped_pct}% eventos encostados às bordas (pos_x/pos_y/scale desatualizado)")
        if ev_total >= 10 and solid_pct > 12.0:
            issues.append(f"{solid_pct}% kills/deaths em pixels sólidos do radar")

        if issues:
            warnings_count += 1

        results.append(
            {
                "map_slug": slug,
                "png_exists": png_exists,
                "pos_x": meta.get("pos_x"),
                "pos_y": meta.get("pos_y"),
                "scale": meta.get("scale"),
                "callouts_count": len(callout_rows),
                "events_checked": ev_total,
                "edge_clamped_pct": clamped_pct,
                "solid_mask_pct": solid_pct,
                "status": "WARN" if issues else "OK",
                "issues": issues,
            }
        )

    return {
        "maps_checked": len(results),
        "warnings_count": warnings_count,
        "maps": results,
    }


def validate_demo_file_alignment(demo_file: Path) -> dict[str, Any]:
    """Extracts raw (X, Y) kill/death coordinates from a .dem/.zst and checks radar alignment."""
    from demoparser2 import DemoParser  # type: ignore[import-not-found]
    from app.services.demo_parser import decompressed_demo_context

    with decompressed_demo_context(demo_file) as decompressed:
        parser = DemoParser(str(decompressed))
        header = parser.parse_header()
        raw_map = str(header.get("map_name", "unknown")).lower().replace("de_", "")
        map_slug = "dust2" if raw_map in ("dust_2", "dustii") else raw_map
        events = dict(parser.parse_events(["player_death"], player=["X", "Y"]))
        df = events.get("player_death")
        rows = df.to_dict(orient="records") if hasattr(df, "to_dict") else (list(df) if df else [])

    points: list[tuple[float, float]] = []
    for r in rows:
        for kx, ky in (("attacker_X", "attacker_Y"), ("user_X", "user_Y")):
            x, y = r.get(kx), r.get(ky)
            if x is not None and y is not None and x == x and y == y:
                points.append((float(x), float(y)))

    return validate_raw_world_points(map_slug, points)
