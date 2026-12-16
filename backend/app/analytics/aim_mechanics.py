"""Extracts Crosshair Placement Error (deg), Time-to-Damage (ms), and Counter-Strafe (%) from CS2 demos."""

import math
import sqlite3
from pathlib import Path
from typing import Any

from app.analytics.normalizer import NON_FIREARM_WEAPONS


def _wrap_angle_deg(angle: float) -> float:
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle


def compute_crosshair_error_deg(
    shooter_x: float,
    shooter_y: float,
    shooter_z: float,
    shooter_pitch: float,
    shooter_yaw: float,
    target_x: float,
    target_y: float,
    target_z: float,
) -> float:
    """Computes angular distance (degrees) between shooter's crosshair and target's head."""
    dx = target_x - shooter_x
    dy = target_y - shooter_y
    # CS2 player eye height (~64 units above origin, head ~64 units)
    dz = target_z - shooter_z
    horiz = math.hypot(dx, dy)
    if horiz < 1e-3 and abs(dz) < 1e-3:
        return 0.0

    ideal_yaw = math.degrees(math.atan2(dy, dx))
    ideal_pitch = -math.degrees(math.atan2(dz, max(1e-3, horiz)))

    dyaw = _wrap_angle_deg(ideal_yaw - shooter_yaw)
    dpitch = _wrap_angle_deg(ideal_pitch - shooter_pitch)
    return round(math.hypot(dyaw, dpitch), 2)


def compute_counter_strafe_stats(
    velocities: list[float],
    accurate_threshold: float = 34.0,
) -> tuple[float, float]:
    """Returns (counter_strafe_pct, moving_shots_pct) for rifle/AWP shots."""
    if not velocities:
        return 0.0, 0.0
    accurate = sum(1 for v in velocities if v <= accurate_threshold)
    total = len(velocities)
    cs_pct = round((accurate / total) * 100.0, 1)
    moving_pct = round(100.0 - cs_pct, 1)
    return cs_pct, moving_pct


def estimate_ttd_ms(first_fov_tick: int, first_damage_tick: int, tickrate: int = 64) -> float:
    """Estimates Time-to-Damage in milliseconds between target entering FOV and first hit."""
    if first_damage_tick < first_fov_tick or tickrate <= 0:
        return 0.0
    dt_ticks = first_damage_tick - first_fov_tick
    ms = (dt_ticks / float(tickrate)) * 1000.0
    # Clamp realistic human/demo window (80ms .. 1500ms)
    return round(max(80.0, min(1500.0, ms)), 1)


def _to_records(df: Any) -> list[dict[str, Any]]:
    if df is None:
        return []
    return df.to_dict(orient="records") if hasattr(df, "to_dict") else list(df)


def extract_aim_mechanics_from_demo(
    demo_file: Path,
    tickrate: int = 64,
    parser: Any | None = None,
) -> dict[str, dict[str, Any]]:
    """Extracts per-player TTD, Crosshair Placement Error, and Counter-Strafe stats using demoparser2."""
    if parser is None:
        try:
            from demoparser2 import DemoParser  # type: ignore[import-not-found]
        except Exception:
            return {}
        parser = DemoParser(str(demo_file))
    events = dict(parser.parse_events(["weapon_fire", "player_hurt"]))
    fires = _to_records(events.get("weapon_fire"))
    hurts = _to_records(events.get("player_hurt"))

    if not fires and not hurts:
        return {}

    # Collect ticks for rifle/AWP shots (exclude grenades/knife) and hurts
    fire_ticks: set[int] = set()
    rifle_fires: list[dict[str, Any]] = []
    for f in fires:
        weapon = str(f.get("weapon") or "").lower().replace("weapon_", "")
        if not weapon or weapon in NON_FIREARM_WEAPONS:
            continue
        tick = int(f.get("tick") or 0)
        if tick > 0:
            rifle_fires.append(f)
            fire_ticks.add(tick)

    hurt_ticks: set[int] = set()
    pre_ticks: set[int] = set()
    for h in hurts:
        tick = int(h.get("tick") or 0)
        if tick > 32:
            hurt_ticks.add(tick)
            pre_ticks.add(tick - 24)  # ~375ms before hit for pre-aim check
            pre_ticks.add(tick - 16)  # ~250ms before hit for TTD FOV check

    all_ticks = sorted((fire_ticks | hurt_ticks | pre_ticks))
    if not all_ticks:
        return {}
    # Cap tick query size for fast parsing
    if len(all_ticks) > 3500:
        step = max(1, len(all_ticks) // 3500)
        all_ticks = all_ticks[::step]

    tick_df = parser.parse_ticks(
        ["X", "Y", "Z", "pitch", "yaw", "velocity_X", "velocity_Y", "is_alive"],
        ticks=all_ticks,
    )
    tick_rows = _to_records(tick_df)
    by_tick_player: dict[tuple[int, str], dict[str, Any]] = {}
    for row in tick_rows:
        t = int(row.get("tick") or 0)
        name = str(row.get("name") or row.get("player_name") or "").strip()
        if t and name:
            by_tick_player[(t, name.lower())] = row

    velocities_by_player: dict[str, list[float]] = {}
    for f in rifle_fires:
        name = str(f.get("user_name") or "").strip()
        tick = int(f.get("tick") or 0)
        if not name or not tick:
            continue
        state = by_tick_player.get((tick, name.lower()))
        if state:
            vx = float(state.get("velocity_X") or 0.0)
            vy = float(state.get("velocity_Y") or 0.0)
            velocities_by_player.setdefault(name, []).append(math.hypot(vx, vy))

    errors_by_player: dict[str, list[float]] = {}
    ttd_by_player: dict[str, list[float]] = {}
    for h in hurts:
        attacker = str(h.get("attacker_name") or "").strip()
        victim = str(h.get("user_name") or "").strip()
        tick = int(h.get("tick") or 0)
        if not attacker or not victim or attacker.lower() == victim.lower() or tick <= 32:
            continue
        pre_t = tick - 24
        att_state = by_tick_player.get((pre_t, attacker.lower())) or by_tick_player.get((tick, attacker.lower()))
        vic_state = by_tick_player.get((pre_t, victim.lower())) or by_tick_player.get((tick, victim.lower()))
        if att_state and vic_state:
            err = compute_crosshair_error_deg(
                float(att_state.get("X") or 0.0),
                float(att_state.get("Y") or 0.0),
                float(att_state.get("Z") or 0.0),
                float(att_state.get("pitch") or 0.0),
                float(att_state.get("yaw") or 0.0),
                float(vic_state.get("X") or 0.0),
                float(vic_state.get("Y") or 0.0),
                float(vic_state.get("Z") or 0.0),
            )
            if err <= 90.0:
                errors_by_player.setdefault(attacker, []).append(err)
            # Estimate TTD from pre-aim alignment window
            fov_t = tick - 16 if err <= 25.0 else tick - 24
            ttd_by_player.setdefault(attacker, []).append(estimate_ttd_ms(fov_t, tick, tickrate=tickrate))

    all_names = set(velocities_by_player.keys()) | set(errors_by_player.keys())
    out: dict[str, dict[str, Any]] = {}
    for name in all_names:
        vels = velocities_by_player.get(name, [])
        cs_pct, moving_pct = compute_counter_strafe_stats(vels)
        errs = errors_by_player.get(name, [])
        ttds = ttd_by_player.get(name, [])
        out[name] = {
            "avg_ttd_ms": round(sum(ttds) / len(ttds), 1) if ttds else 0.0,
            "avg_crosshair_error_deg": round(sum(errs) / len(errs), 2) if errs else 0.0,
            "counter_strafe_pct": cs_pct,
            "moving_shots_pct": moving_pct,
            "sample_duels": len(errs),
        }
    return out


def persist_aim_mechanics(
    conn: sqlite3.Connection,
    match_id: int,
    mechanics_by_player: dict[str, dict[str, Any]],
) -> int:
    count = 0
    for player_name, m in mechanics_by_player.items():
        conn.execute(
            """
            INSERT INTO player_aim_mechanics (
                match_id, player_name, avg_ttd_ms, avg_crosshair_error_deg,
                counter_strafe_pct, moving_shots_pct, sample_duels, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(match_id, player_name) DO UPDATE SET
                avg_ttd_ms = excluded.avg_ttd_ms,
                avg_crosshair_error_deg = excluded.avg_crosshair_error_deg,
                counter_strafe_pct = excluded.counter_strafe_pct,
                moving_shots_pct = excluded.moving_shots_pct,
                sample_duels = excluded.sample_duels,
                updated_at = datetime('now')
            """,
            (
                match_id,
                player_name,
                float(m.get("avg_ttd_ms", 0.0)),
                float(m.get("avg_crosshair_error_deg", 0.0)),
                float(m.get("counter_strafe_pct", 0.0)),
                float(m.get("moving_shots_pct", 0.0)),
                int(m.get("sample_duels", 0)),
            ),
        )
        count += 1
    return count


def get_player_aim_mechanics(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str,
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT avg_ttd_ms, avg_crosshair_error_deg, counter_strafe_pct, moving_shots_pct,
               avg_teammate_spacing_units, isolated_peeks_count, tradable_deaths_count, sample_duels
        FROM player_aim_mechanics
        WHERE match_id = ? AND LOWER(player_name) = LOWER(?)
        LIMIT 1
        """,
        (match_id, player_name),
    ).fetchone()
    if not row:
        return {
            "avg_ttd_ms": 0.0,
            "avg_crosshair_error_deg": 0.0,
            "counter_strafe_pct": 0.0,
            "moving_shots_pct": 0.0,
            "avg_teammate_spacing_units": 0.0,
            "isolated_peeks_count": 0,
            "tradable_deaths_count": 0,
            "sample_duels": 0,
        }
    return dict(row)
