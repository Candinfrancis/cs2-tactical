from typing import Any


MAP_RADAR_META: dict[str, dict[str, Any]] = {
    "mirage": {"pos_x": -3230, "pos_y": 1713, "scale": 5.0, "zones": ["A Site", "Mid", "B Site", "Palace", "Apartments"]},
    "inferno": {"pos_x": -2087, "pos_y": 3870, "scale": 4.9, "zones": ["A Site", "Banana", "Mid", "B Site", "Apartments"]},
    "dust2": {"pos_x": -2476, "pos_y": 3239, "scale": 4.4, "zones": ["A Long", "A Short", "Mid", "B Tunnels", "B Site"]},
    "nuke": {
        "pos_x": -3453,
        "pos_y": 2887,
        "scale": 7.0,
        "zones": ["Outside", "Ramp", "A Site", "B Site", "Secret"],
        "lower_level": {"z_threshold": -495.0, "lower_suffix": "_lower"},
    },
    "ancient": {"pos_x": -2953, "pos_y": 2164, "scale": 5.0, "zones": ["A Main", "Mid", "Donut", "B Lane", "Cave"]},
    "anubis": {"pos_x": -2796, "pos_y": 3328, "scale": 5.22, "zones": ["A Main", "Mid", "Connector", "Canal", "B Main"]},
    "overpass": {"pos_x": -4831, "pos_y": 1781, "scale": 5.2, "zones": ["Long A", "Bathrooms", "Connector", "Water", "Monster"]},
    "train": {"pos_x": -2308, "pos_y": 2078, "scale": 4.08, "zones": ["A Main", "Ivy", "Popdog", "B Ramp", "Heaven"]},
    "cobblestone": {"pos_x": -3840, "pos_y": 3072, "scale": 6.0, "zones": ["Drop", "B Plat", "Mid", "Long A", "Chicken Coop"]},
    "vertigo": {
        "pos_x": -3168,
        "pos_y": 1762,
        "scale": 4.0,
        "zones": ["A Ramp", "Mid", "B Stairs", "A Site", "B Site"],
        "lower_level": {"z_threshold": 11700.0, "lower_suffix": "_lower"},
    },
    "cache": {"pos_x": -2000, "pos_y": 3250, "scale": 5.5, "zones": ["A Main", "Mid", "Highway", "B Main", "Checkers"]},
}


def resolve_radar_layer(map_slug: str, z: float | None = None) -> str:
    """Returns '<map_slug>_lower' for multi-level maps when z is below the floor threshold."""
    slug = map_slug.lower().strip()
    if z is None:
        return slug
    lower_cfg = MAP_RADAR_META.get(slug, {}).get("lower_level")
    if lower_cfg and float(z) < float(lower_cfg["z_threshold"]):
        return f"{slug}{lower_cfg.get('lower_suffix', '_lower')}"
    return slug


def world_to_radar(map_slug: str, x: float, y: float) -> dict[str, float]:
    meta = MAP_RADAR_META.get(map_slug.lower(), {"pos_x": -3000, "pos_y": 2500, "scale": 5.0})
    rx = round((x - meta["pos_x"]) / meta["scale"], 1)
    ry = round((meta["pos_y"] - y) / meta["scale"], 1)
    return {"radar_x": rx, "radar_y": ry}


def get_radar_config(map_slug: str) -> dict[str, Any]:
    slug = map_slug.lower()
    meta = MAP_RADAR_META.get(slug, {"pos_x": -3000, "pos_y": 2500, "scale": 5.0, "zones": ["A Site", "Mid", "B Site"]})
    return {"map_slug": slug, "layers": ["callouts", "utility", "kills", "routes"], **meta}


def get_utility_radii_pct(map_slug: str) -> dict[str, float]:
    """
    Computes true CS2 utility radii in radar percentage (0..100) using each map's official scale.
    In CS2, radar overviews are 1024px wide (world width = scale * 1024).
    Volumetric smoke radius ~165 units; Molotov fire radius ~135 units; HE radius ~115 units.
    """
    meta = MAP_RADAR_META.get(map_slug.lower(), {"scale": 5.0})
    scale = float(meta.get("scale", 5.0))
    world_width = max(1000.0, scale * 1024.0)
    return {
        "smoke_radius_pct": round((165.0 / world_width) * 100.0, 2),
        "molotov_radius_pct": round((135.0 / world_width) * 100.0, 2),
        "he_radius_pct": round((115.0 / world_width) * 100.0, 2),
        "flash_radius_pct": 2.4,
    }


def build_heatmap(
    map_slug: str,
    points: list[dict[str, Any]],
    bucket_size: int = 32,
) -> dict[str, Any]:
    """Buckets world (x, y) kill/death coordinates into a radar grid heatmap."""
    grid: dict[tuple[int, int], int] = {}
    for pt in points:
        rc = world_to_radar(map_slug, float(pt.get("x", 0.0)), float(pt.get("y", 0.0)))
        bx = int(rc["radar_x"] // bucket_size) * bucket_size
        by = int(rc["radar_y"] // bucket_size) * bucket_size
        grid[(bx, by)] = grid.get((bx, by), 0) + 1

    cells = [
        {"x": bx, "y": by, "count": cnt}
        for (bx, by), cnt in sorted(grid.items(), key=lambda item: item[1], reverse=True)
    ]
    return {"map_slug": map_slug.lower(), "bucket_size": bucket_size, "total_points": len(points), "cells": cells}


def get_map_control_routes(map_slug: str, side: str = "TR") -> dict[str, Any]:
    """Returns default map-control routes and timings for a map and side."""
    slug = map_slug.lower()
    side_u = side.upper()
    zones = MAP_RADAR_META.get(slug, {}).get("zones", ["A Site", "Mid", "B Site"])
    routes = [
        {"name": f"{side_u} Default {zones[0]}", "timing_sec": 14, "priority": "HIGH", "waypoints": [zones[1], zones[0]]},
        {"name": f"{side_u} Mid Control", "timing_sec": 11, "priority": "HIGH", "waypoints": [zones[1]]},
        {"name": f"{side_u} Split {zones[-1]}", "timing_sec": 28, "priority": "MEDIUM", "waypoints": [zones[1], zones[-1]]},
    ]
    return {"map_slug": slug, "side": side_u, "routes": routes}
