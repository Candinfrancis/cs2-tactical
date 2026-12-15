"""Simple, exact duel location lookup: shows where YOU were and where your killer/victim was."""

import sqlite3
from typing import Any


def get_duel_focus(
    conn: sqlite3.Connection,
    match_id: int,
    event_id: int,
    window_sec: float = 8.0,
) -> dict[str, Any] | None:
    ev = conn.execute(
        """
        SELECT id, match_id, round_num, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y, is_headshot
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

    # Find the exact counterpart event (KILL <-> DEATH) at the same tick in the same round
    counter_type = "DEATH" if ev_type == "KILL" else "KILL"
    counter = conn.execute(
        """
        SELECT id, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y
        FROM demo_events_xy
        WHERE match_id = ? AND round_num = ? AND event_type = ? AND side != ?
        ORDER BY ABS(tick - ?) ASC
        LIMIT 1
        """,
        (match_id, round_num, counter_type, player_side, ev_tick),
    ).fetchone()

    opponent_point: dict[str, Any] | None = None
    if counter and abs(int(counter["tick"]) - ev_tick) <= 64:
        opponent_point = {
            "player_name": str(counter["player_name"] or "Adversário"),
            "side": str(counter["side"] or ""),
            "x": float(counter["radar_x"]),
            "y": float(counter["radar_y"]),
            "callout": str(counter["callout"] or "Mapa"),
            "weapon": str(counter["weapon"] or weapon),
        }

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
        },
        "opponent_point": opponent_point,
        "verdict_pt": verdict_pt,
    }
