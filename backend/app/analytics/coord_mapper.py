import math
import sqlite3

from app.tactical.radar import MAP_RADAR_META


def world_xy_to_radar_pct(map_slug: str, x: float, y: float) -> tuple[float, float]:
    """Converts Source 2 world (X, Y) coordinates into normalized 0..100 radar percentages."""
    meta = MAP_RADAR_META.get(map_slug.lower(), {"pos_x": -3000, "pos_y": 2500, "scale": 5.0})
    px = (x - meta["pos_x"]) / meta["scale"]
    py = (meta["pos_y"] - y) / meta["scale"]
    rx = max(0.0, min(100.0, round(px / 10.24, 2)))
    ry = max(0.0, min(100.0, round(py / 10.24, 2)))
    return rx, ry


def load_map_callout_coords(
    conn: sqlite3.Connection, map_slug: str
) -> list[tuple[str, float, float]]:
    rows = conn.execute(
        """
        SELECT c.name_en, c.radar_x, c.radar_y
        FROM callouts c
        JOIN maps m ON c.map_id = m.id
        WHERE m.slug = ?
        """,
        (map_slug.lower(),),
    ).fetchall()
    return [(str(r["name_en"]), float(r["radar_x"]), float(r["radar_y"])) for r in rows]


def nearest_callout(
    rx: float,
    ry: float,
    callout_coords: list[tuple[str, float, float]],
    max_dist: float = 25.0,
) -> str:
    """Returns the nearest English callout name for normalized (rx, ry) radar coordinates."""
    if not callout_coords:
        return "Unknown"
    best_name = "Unknown"
    best_d = max_dist
    for name, cx, cy in callout_coords:
        d = math.hypot(rx - cx, ry - cy)
        if d <= best_d:
            best_d = d
            best_name = name
    return best_name


def map_world_point(
    conn: sqlite3.Connection, map_slug: str, x: float, y: float
) -> tuple[float, float, str]:
    """Convenience helper returning (radar_x_pct, radar_y_pct, callout_name)."""
    rx, ry = world_xy_to_radar_pct(map_slug, x, y)
    coords = load_map_callout_coords(conn, map_slug)
    return rx, ry, nearest_callout(rx, ry, coords)
