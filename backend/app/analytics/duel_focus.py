"""Simple, exact duel location lookup: shows where YOU were and where your killer/victim was, with FOV cones."""

import math
import sqlite3
from typing import Any

from app.analytics.aim_mechanics import _wrap_angle_deg


def classify_duel_angle(
    you_x: float,
    you_y: float,
    you_yaw: float | None,
    opp_x: float,
    opp_y: float,
) -> tuple[float | None, str, str]:
    """Computes relative angle between player's yaw and vector to opponent in radar coords."""
    if you_yaw is None:
        return None, "UNKNOWN", ""
    dx = opp_x - you_x
    dy = opp_y - you_y
    if math.hypot(dx, dy) < 0.1:
        return 0.0, "FRONTAL", "Duelo frontal"
    # Radar Y is inverted vs Source 2 world Y (+Y is North in Source 2, South in radar/SVG)
    ideal_yaw = math.degrees(math.atan2(-dy, dx))
    diff = round(_wrap_angle_deg(ideal_yaw - float(you_yaw)), 1)
    abs_diff = abs(diff)
    if abs_diff > 110.0:
        return diff, "BACKSTAB", "De costas / Timing"
    if abs_diff > 45.0:
        return diff, "OFF_ANGLE", "Off-angle / Flanco"
    return diff, "FRONTAL", "Duelo frontal"


def get_duel_focus(
    conn: sqlite3.Connection,
    match_id: int,
    event_id: int,
    window_sec: float = 8.0,
) -> dict[str, Any] | None:
    ev = conn.execute(
        """
        SELECT id, match_id, round_num, tick, event_type, player_name, side, weapon, callout,
               radar_x, radar_y, is_headshot, world_z, yaw
        FROM demo_events_xy
        WHERE id = ? AND match_id = ?
        """,
        (event_id, match_id),
    ).fetchone()
    if not ev:
        return None

    round_num = int(ev["round_num"])
    player_name = str(ev["player_name"] or "")
    player_side = str(ev["side"] or "TR").upper()
    ev_type = str(ev["event_type"] or "DEATH").upper()
    ev_x, ev_y = float(ev["radar_x"]), float(ev["radar_y"])
    ev_tick = int(ev["tick"] or 0)
    weapon = str(ev["weapon"] or "")
    callout = str(ev["callout"] or "Mapa")
    you_yaw = float(ev["yaw"]) if ev["yaw"] is not None else None
    you_z = float(ev["world_z"]) if ev["world_z"] is not None else None

    # Find the exact counterpart event (KILL <-> DEATH) at the same tick in the same round
    counter_type = "DEATH" if ev_type == "KILL" else "KILL"
    counter = conn.execute(
        """
        SELECT id, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, world_z, yaw
        FROM demo_events_xy
        WHERE match_id = ? AND round_num = ? AND event_type = ? AND side != ?
        ORDER BY ABS(tick - ?) ASC
        LIMIT 1
        """,
        (match_id, round_num, counter_type, player_side, ev_tick),
    ).fetchone()

    opponent_point: dict[str, Any] | None = None
    angle_diff_deg: float | None = None
    angle_class = "UNKNOWN"
    angle_label_pt = ""
    if counter and abs(int(counter["tick"]) - ev_tick) <= 64:
        opp_x, opp_y = float(counter["radar_x"]), float(counter["radar_y"])
        opponent_point = {
            "player_name": str(counter["player_name"] or "Adversário"),
            "side": str(counter["side"] or ""),
            "x": opp_x,
            "y": opp_y,
            "callout": str(counter["callout"] or "Mapa"),
            "weapon": str(counter["weapon"] or weapon),
            "yaw": float(counter["yaw"]) if counter["yaw"] is not None else None,
            "world_z": float(counter["world_z"]) if counter["world_z"] is not None else None,
        }
        angle_diff_deg, angle_class, angle_label_pt = classify_duel_angle(
            ev_x, ev_y, you_yaw, opp_x, opp_y
        )

    if ev_type == "KILL":
        opp_txt = (
            f"Mataste {opponent_point['player_name']} em {opponent_point['callout']}"
            if opponent_point
            else f"Kill em {callout}"
        )
        verdict_pt = f"Ronda {round_num}: {opp_txt} a partir de {callout} ({weapon})."
    else:
        opp_txt = (
            f"Morto por {opponent_point['player_name']} ({opponent_point['weapon']}) desde {opponent_point['callout']}"
            if opponent_point
            else f"Morreste em {callout}"
        )
        verdict_pt = f"Ronda {round_num}: {opp_txt} enquanto estavas em {callout}."

    return {
        "event": dict(ev),
        "round_num": round_num,
        "you_point": {
            "player_name": player_name,
            "side": player_side,
            "x": ev_x,
            "y": ev_y,
            "callout": callout,
            "yaw": you_yaw,
            "world_z": you_z,
        },
        "opponent_point": opponent_point,
        "angle_diff_deg": angle_diff_deg,
        "duel_angle_classification": angle_class,
        "duel_angle_label_pt": angle_label_pt,
        "verdict_pt": verdict_pt,
    }
