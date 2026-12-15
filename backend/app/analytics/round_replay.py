import sqlite3
from pathlib import Path
from typing import Any

from app.analytics.coord_mapper import world_xy_to_radar_pct
from app.analytics.normalizer import normalize_side
from app.services.demo_parser import _ensure_decompressed


def extract_round_frames_from_demo(
    demo_file: Path,
    map_slug: str,
    sample_step_ticks: int = 32,
    tickrate: int = 64,
) -> list[tuple[int, float, str, str, float, float, float, int, float | None]]:
    """
    Extracts sampled player positions (0.5s steps at 64 tick) per round from a CS2 demo.
    Returns tuples: (round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z).
    """
    from demoparser2 import DemoParser  # type: ignore[import-not-found]

    decompressed = _ensure_decompressed(demo_file)
    parser = DemoParser(str(decompressed))

    events = dict(parser.parse_events(["round_freeze_end", "round_end"]))
    freeze_ends = events.get("round_freeze_end")
    round_ends = events.get("round_end")

    def _to_records(df: Any) -> list[dict[str, Any]]:
        if df is None:
            return []
        return df.to_dict(orient="records") if hasattr(df, "to_dict") else list(df)

    fe_ticks = sorted(int(r["tick"]) for r in _to_records(freeze_ends) if r.get("tick") is not None)
    re_ticks = sorted(int(r["tick"]) for r in _to_records(round_ends) if r.get("tick") is not None)

    if not re_ticks:
        return []

    # Build (round_num, start_tick, end_tick) windows
    windows: list[tuple[int, int, int]] = []
    for idx, end_t in enumerate(re_ticks):
        round_num = idx + 1
        # Find latest freeze_end before end_t (and after previous round_end)
        prev_end = re_ticks[idx - 1] if idx > 0 else 0
        candidates = [t for t in fe_ticks if prev_end <= t < end_t]
        start_t = candidates[-1] if candidates else max(prev_end + 1, end_t - 115 * tickrate)
        # Cap to 120s per round
        end_capped = min(end_t, start_t + 120 * tickrate)
        if end_capped > start_t:
            windows.append((round_num, start_t, end_capped))

    if not windows:
        return []

    tick_to_round_t: dict[int, tuple[int, float]] = {}
    sampled_ticks: list[int] = []
    for round_num, start_t, end_t in windows:
        for t in range(start_t, end_t + 1, sample_step_ticks):
            t_sec = round((t - start_t) / float(tickrate), 2)
            tick_to_round_t[t] = (round_num, t_sec)
            sampled_ticks.append(t)

    if not sampled_ticks:
        return []

    df = parser.parse_ticks(["X", "Y", "Z", "yaw", "is_alive", "team_num", "total_rounds_played"], ticks=sampled_ticks)
    rows: list[tuple[int, float, str, str, float, float, float, int, float | None]] = []
    for rec in _to_records(df):
        tick = int(rec.get("tick") or 0)
        if tick not in tick_to_round_t:
            continue
        fallback_round, t_sec = tick_to_round_t[tick]
        trp = rec.get("total_rounds_played")
        round_num = (int(trp) + 1) if (trp is not None and trp == trp) else fallback_round
        x = rec.get("X")
        y = rec.get("Y")
        if x is None or y is None or x != x or y != y:
            continue
        rx, ry = world_xy_to_radar_pct(map_slug, float(x), float(y))
        yaw_raw = rec.get("yaw")
        yaw = round(float(yaw_raw), 1) if yaw_raw is not None and yaw_raw == yaw_raw else 0.0
        side = normalize_side(rec.get("team_num"))
        if side not in ("CT", "TR"):
            continue
        name = str(rec.get("name") or rec.get("steamid") or "").strip()
        if not name:
            continue
        is_alive = 1 if bool(rec.get("is_alive")) else 0
        z_raw = rec.get("Z")
        world_z = round(float(z_raw), 1) if z_raw is not None and z_raw == z_raw else None
        rows.append((round_num, t_sec, name, side, rx, ry, yaw, is_alive, world_z))

    return rows


def persist_round_frames(
    conn: sqlite3.Connection,
    match_id: int,
    frames: list[tuple[Any, ...]],
) -> int:
    """Idempotently stores sampled round player frames for a match."""
    conn.execute("DELETE FROM round_player_frames WHERE match_id = ?", (match_id,))
    if not frames:
        return 0
    normalized = [
        (*f, None) if len(f) == 8 else f[:9]
        for f in frames
    ]
    conn.executemany(
        """
        INSERT INTO round_player_frames (
            match_id, round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [(match_id, *f) for f in normalized],
    )
    return len(normalized)


def get_round_replay_data(
    conn: sqlite3.Connection,
    match_id: int,
    round_num: int,
) -> dict[str, Any] | None:
    """Returns real round timeline: sampled player frames + XY kills/utility for that round."""
    match_row = conn.execute(
        "SELECT id, map_slug, score_us, score_them, result FROM matches WHERE id = ?",
        (match_id,),
    ).fetchone()
    if not match_row:
        return None

    frame_rows = conn.execute(
        """
        SELECT t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z
        FROM round_player_frames
        WHERE match_id = ? AND round_num = ?
        ORDER BY t_sec ASC, player_name ASC
        """,
        (match_id, round_num),
    ).fetchall()

    # Group frames by t_sec
    by_t: dict[float, list[dict[str, Any]]] = {}
    for r in frame_rows:
        t = float(r["t_sec"])
        by_t.setdefault(t, []).append(
            {
                "player_name": r["player_name"],
                "side": r["side"],
                "x": float(r["radar_x"]),
                "y": float(r["radar_y"]),
                "yaw": float(r["yaw"]),
                "is_alive": bool(r["is_alive"]),
                "z": float(r["world_z"]) if r["world_z"] is not None else None,
            }
        )

    frames = [{"t_sec": t, "players": plist} for t, plist in sorted(by_t.items())]
    duration_sec = max(by_t.keys(), default=0.0)

    # Also include kills & grenades that occurred in this round from demo_events_xy
    events_rows = conn.execute(
        """
        SELECT tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, is_headshot
        FROM demo_events_xy
        WHERE match_id = ? AND round_num = ?
        ORDER BY tick ASC
        """,
        (match_id, round_num),
    ).fetchall()

    return {
        "match_id": match_id,
        "map_slug": match_row["map_slug"],
        "round_num": round_num,
        "duration_sec": duration_sec,
        "frames": frames,
        "events": [dict(e) for e in events_rows],
    }
