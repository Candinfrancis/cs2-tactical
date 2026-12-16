import json
import sqlite3
import zlib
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
    parser: Any | None = None,
) -> list[tuple[int, float, str, str, float, float, float, int, float | None]]:
    """
    Extracts sampled player positions (0.5s steps at 64 tick) per round from a CS2 demo.
    Returns tuples: (round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z).
    """
    from demoparser2 import DemoParser  # type: ignore[import-not-found]

    decompressed = _ensure_decompressed(demo_file)
    if parser is None:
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
    dead_seen: set[tuple[int, str]] = set()

    if df is not None and hasattr(df, "columns"):
        n_rows = len(df)
        cols = set(df.columns)
        col_list = lambda c: df[c].tolist() if c in cols else [None] * n_rows
        ticks_c = col_list("tick")
        x_c = col_list("X")
        y_c = col_list("Y")
        z_c = col_list("Z")
        yaw_c = col_list("yaw")
        alive_c = col_list("is_alive")
        team_c = col_list("team_num")
        trp_c = col_list("total_rounds_played")
        name_c = df["name"].tolist() if "name" in cols else (df["steamid"].tolist() if "steamid" in cols else [None] * n_rows)
        row_iter = zip(ticks_c, x_c, y_c, z_c, yaw_c, alive_c, team_c, trp_c, name_c)
    else:
        row_iter = (
            (
                r.get("tick"),
                r.get("X"),
                r.get("Y"),
                r.get("Z"),
                r.get("yaw"),
                r.get("is_alive"),
                r.get("team_num"),
                r.get("total_rounds_played"),
                r.get("name") or r.get("steamid"),
            )
            for r in _to_records(df)
        )

    for tick_raw, x, y, z_raw, yaw_raw, alive_raw, team_raw, trp, name_raw in row_iter:
        tick = int(tick_raw or 0)
        if tick not in tick_to_round_t:
            continue
        fallback_round, t_sec = tick_to_round_t[tick]
        round_num = (int(trp) + 1) if (trp is not None and trp == trp) else fallback_round
        if x is None or y is None or x != x or y != y:
            continue
        rx, ry = world_xy_to_radar_pct(map_slug, float(x), float(y))
        yaw = round(float(yaw_raw), 1) if yaw_raw is not None and yaw_raw == yaw_raw else 0.0
        side = normalize_side(team_raw)
        if side not in ("CT", "TR"):
            continue
        name = str(name_raw or "").strip()
        if not name:
            continue
        is_alive = 1 if bool(alive_raw) else 0
        key = (round_num, name.lower())
        if is_alive == 0:
            if key in dead_seen:
                continue
            dead_seen.add(key)
        else:
            dead_seen.discard(key)
        world_z = round(float(z_raw), 1) if z_raw is not None and z_raw == z_raw else None
        rows.append((round_num, t_sec, name, side, rx, ry, yaw, is_alive, world_z))

    return rows


def persist_round_frames(
    conn: sqlite3.Connection,
    match_id: int,
    frames: list[tuple[Any, ...]],
) -> int:
    """Idempotently stores sampled round player frames as compressed per-round zlib blobs."""
    conn.execute("DELETE FROM round_replay_blobs WHERE match_id = ?", (match_id,))
    conn.execute("DELETE FROM round_player_frames WHERE match_id = ?", (match_id,))
    if not frames:
        return 0

    by_round: dict[int, list[dict[str, Any]]] = {}
    for f in frames:
        rnum = int(f[0])
        wz = f[8] if len(f) > 8 else None
        by_round.setdefault(rnum, []).append(
            {
                "t": float(f[1]),
                "p": str(f[2]),
                "s": str(f[3]),
                "x": float(f[4]),
                "y": float(f[5]),
                "yaw": float(f[6]),
                "a": int(f[7]),
                "z": float(wz) if wz is not None else None,
            }
        )

    blob_rows: list[tuple[int, int, bytes, int]] = []
    for rnum, rframes in sorted(by_round.items()):
        raw_bytes = json.dumps(rframes, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        blob_rows.append((match_id, rnum, zlib.compress(raw_bytes, level=6), len(rframes)))

    conn.executemany(
        """
        INSERT INTO round_replay_blobs (match_id, round_num, payload_z, frames_count)
        VALUES (?, ?, ?, ?)
        """,
        blob_rows,
    )
    return len(frames)


def load_round_frames(
    conn: sqlite3.Connection,
    match_id: int,
    round_num: int | None = None,
    max_t_sec: float | None = None,
    only_alive: bool = False,
) -> list[dict[str, Any]]:
    """Loads round frames from compressed blobs, falling back transparently to legacy round_player_frames."""
    clauses = ["match_id = ?"]
    params: list[Any] = [match_id]
    if round_num is not None:
        clauses.append("round_num = ?")
        params.append(round_num)

    blob_rows = conn.execute(
        f"SELECT round_num, payload_z FROM round_replay_blobs WHERE {' AND '.join(clauses)} ORDER BY round_num ASC",
        tuple(params),
    ).fetchall()

    out: list[dict[str, Any]] = []
    if blob_rows:
        for br in blob_rows:
            rnum = int(br["round_num"])
            items = json.loads(zlib.decompress(br["payload_z"]).decode("utf-8"))
            for it in items:
                t_sec = float(it["t"])
                is_alive = int(it["a"])
                if max_t_sec is not None and t_sec > max_t_sec:
                    continue
                if only_alive and is_alive != 1:
                    continue
                out.append(
                    {
                        "round_num": rnum,
                        "t_sec": t_sec,
                        "player_name": it["p"],
                        "side": it["s"],
                        "radar_x": float(it["x"]),
                        "radar_y": float(it["y"]),
                        "yaw": float(it["yaw"]),
                        "is_alive": is_alive,
                        "world_z": it.get("z"),
                    }
                )
        out.sort(key=lambda r: (r["round_num"], r["t_sec"], str(r["player_name"])))
        return out

    # Fallback for legacy matches stored in round_player_frames
    if max_t_sec is not None:
        clauses.append("t_sec <= ?")
        params.append(max_t_sec)
    if only_alive:
        clauses.append("is_alive = 1")

    rows = conn.execute(
        f"""
        SELECT round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z
        FROM round_player_frames
        WHERE {' AND '.join(clauses)}
        ORDER BY round_num ASC, t_sec ASC, player_name ASC
        """,
        tuple(params),
    ).fetchall()
    return [dict(r) for r in rows]


def compact_legacy_round_frames(conn: sqlite3.Connection) -> dict[str, int]:
    """Migrates legacy round_player_frames rows into compressed round_replay_blobs and deletes old rows."""
    match_ids = [
        int(r[0])
        for r in conn.execute("SELECT DISTINCT match_id FROM round_player_frames").fetchall()
    ]
    compacted_rows = 0
    compacted_rounds = 0
    for mid in match_ids:
        rows = conn.execute(
            """
            SELECT round_num, t_sec, player_name, side, radar_x, radar_y, yaw, is_alive, world_z
            FROM round_player_frames
            WHERE match_id = ?
            ORDER BY round_num ASC, t_sec ASC
            """,
            (mid,),
        ).fetchall()
        if not rows:
            continue
        frames = [
            (
                int(r["round_num"]),
                float(r["t_sec"]),
                str(r["player_name"]),
                str(r["side"]),
                float(r["radar_x"]),
                float(r["radar_y"]),
                float(r["yaw"]),
                int(r["is_alive"]),
                r["world_z"],
            )
            for r in rows
        ]
        compacted_rows += len(frames)
        compacted_rounds += len({f[0] for f in frames})
        persist_round_frames(conn, mid, frames)

    return {"compacted_matches": len(match_ids), "compacted_rounds": compacted_rounds, "compacted_rows": compacted_rows}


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

    frame_rows = load_round_frames(conn, match_id, round_num=round_num)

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
