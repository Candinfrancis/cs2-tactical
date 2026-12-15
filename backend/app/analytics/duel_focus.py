"""Extracts focused 5-10s player trajectories and trade evaluation for a clicked Kill/Death event."""

import math
import sqlite3
from typing import Any

from app.analytics.team_spacing import RADAR_PCT_TO_UNITS, TRADABLE_MAX_UNITS


def _dist(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)


def _evaluate_duel(
    event_type: str,
    callout: str,
    weapon: str,
    enemies_near: int,
    nearest_mate_units: float | None,
    had_utility: bool,
    was_traded: bool,
) -> dict[str, str]:
    loc = callout or "esta zona"
    if event_type == "KILL":
        if enemies_near >= 2 and (nearest_mate_units is None or nearest_mate_units > TRADABLE_MAX_UNITS):
            return {
                "verdict_status": "ARRISCADO",
                "verdict_pt": f"Kill conseguida em {loc} ({weapon}), mas enfrentaste {enemies_near} inimigos sozinho.",
                "trade_tip_pt": "Após a 1ª kill, recua imediatamente para cover ou espera pelo colega (<650u) antes de re-peekar o 2º.",
            }
        if nearest_mate_units is not None and nearest_mate_units <= TRADABLE_MAX_UNITS:
            return {
                "verdict_status": "BOM",
                "verdict_pt": f"Boa jogada em {loc} ({weapon}): duelo limpo com colega a {int(nearest_mate_units)}u para garantir trade.",
                "trade_tip_pt": "Excelente spacing — mantém esta distância de refrag (~1-2s) nas próximas entradas.",
            }
        return {
            "verdict_status": "BOM" if had_utility else "MELHORAR",
            "verdict_pt": (
                f"Boa kill com apoio de utilitário em {loc}."
                if had_utility
                else f"Kill individual em {loc} sem utilitário ou colega perto."
            ),
            "trade_tip_pt": "Se o duelo falhasse, não havia colega em distância de trade; coordena flash ou entrada dupla.",
        }

    # DEATH event evaluation
    if was_traded:
        return {
            "verdict_status": "MELHORAR",
            "verdict_pt": f"Morreste em {loc}, mas a tua equipa conseguiu fazer o trade logo a seguir.",
            "trade_tip_pt": (
                "Para sobreviver ao 1º contacto, pede flash antes de abrir ou joga um off-angle após o utilitário."
                if not had_utility
                else "Timing de trade funcionou; tenta recuar após o 1º tiro para não ficar exposto."
            ),
        }
    if enemies_near >= 2:
        return {
            "verdict_status": "ARRISCADO",
            "verdict_pt": f"Morreste em {loc} contra {enemies_near} inimigos nessa janela sem trade possível.",
            "trade_tip_pt": "Nunca abras ângulo contra 2 jogadores sozinho; usa smoke/flash para isolar 1v1 ou espera pelo colega (<650u).",
        }
    if nearest_mate_units is None or nearest_mate_units > 900.0:
        dist_txt = f" ({int(nearest_mate_units)}u)" if nearest_mate_units is not None else ""
        return {
            "verdict_status": "ARRISCADO",
            "verdict_pt": f"Morte isolada em {loc}{dist_txt} — nenhum colega estava perto para fazer trade.",
            "trade_tip_pt": "Aproxima-te de um colega (<650u) antes do contacto ou joga passivo só para informação até a equipa rodar.",
        }
    return {
        "verdict_status": "MELHORAR",
        "verdict_pt": f"Duelo perdido em {loc} mesmo com colega por perto ({int(nearest_mate_units)}u).",
        "trade_tip_pt": "Sincroniza o peek com o colega (1-2s de diferença) ou usa flash para o inimigo não conseguir segurar os dois.",
    }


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
    win_sec = max(5.0, min(10.0, float(window_sec)))

    # Align round_num between demo_events_xy and round_player_frames (some older parses had warmup shift +1)
    min_ev_r = conn.execute(
        "SELECT MIN(round_num) FROM demo_events_xy WHERE match_id = ?", (match_id,)
    ).fetchone()[0]
    min_fr_r = conn.execute(
        "SELECT MIN(round_num) FROM round_player_frames WHERE match_id = ?", (match_id,)
    ).fetchone()[0]
    frame_round = round_num
    if min_ev_r is not None and min_fr_r is not None:
        frame_round = round_num + (int(min_fr_r) - int(min_ev_r))

    # Fetch round frames for the aligned round
    frame_rows = conn.execute(
        """
        SELECT t_sec, player_name, side, radar_x, radar_y, is_alive
        FROM round_player_frames
        WHERE match_id = ? AND round_num = ?
        ORDER BY t_sec ASC
        """,
        (match_id, frame_round),
    ).fetchall()

    by_player: dict[str, list[dict[str, Any]]] = {}
    for r in frame_rows:
        by_player.setdefault(str(r["player_name"]), []).append(dict(r))

    # Estimate exact t_event in round_player_frames:
    # For DEATH, prefer the last alive frame before is_alive drops to 0 near (ev_x, ev_y);
    # otherwise pick the alive frame closest to (ev_x, ev_y).
    t_event = 8.0
    you_key = next((p for p in by_player if p.lower() == player_name.lower()), None)
    if you_key and by_player[you_key]:
        you_all = by_player[you_key]
        alive_frames = [f for f in you_all if f["is_alive"]]
        if ev_type == "DEATH" and alive_frames and len(alive_frames) < len(you_all):
            # Last alive frame before death
            t_event = float(alive_frames[-1]["t_sec"])
        elif alive_frames:
            best_f = min(alive_frames, key=lambda f: _dist(float(f["radar_x"]), float(f["radar_y"]), ev_x, ev_y))
            t_event = float(best_f["t_sec"])

    t_start = round(max(0.0, t_event - win_sec), 2)
    t_end = round(t_event + 2.0, 2)

    # Events in this 5-10s tick window
    tick_radius = int(win_sec * 64)
    nearby_ev_rows = conn.execute(
        """
        SELECT id, tick, event_type, player_name, side, weapon, callout, radar_x, radar_y
        FROM demo_events_xy
        WHERE match_id = ? AND round_num = ? AND ABS(tick - ?) <= ?
        ORDER BY tick ASC
        """,
        (match_id, round_num, ev_tick, tick_radius),
    ).fetchall()
    window_events = [dict(r) for r in nearby_ev_rows]
    had_utility = any(
        e["event_type"] in ("SMOKE", "FLASH", "MOLOTOV") and str(e["side"]).upper() == player_side
        for e in window_events
    )
    was_traded = ev_type == "DEATH" and any(
        e["event_type"] == "KILL"
        and str(e["side"]).upper() == player_side
        and 0 <= int(e["tick"]) - ev_tick <= 224
        and _dist(float(e["radar_x"]), float(e["radar_y"]), ev_x, ev_y) <= 22.0
        for e in window_events
    )

    # Build paths for ALL players alive in [t_start, t_end] of THIS exact round (never mix rounds!)
    tracks: list[dict[str, Any]] = []
    if you_key:
        pts = [
            {"t_sec": float(f["t_sec"]), "x": float(f["radar_x"]), "y": float(f["radar_y"])}
            for f in by_player[you_key]
            if t_start <= float(f["t_sec"]) <= t_end and (f["is_alive"] or float(f["t_sec"]) <= t_event + 0.5)
        ]
        if pts:
            tracks.append({"player_name": you_key, "role": "YOU", "side": player_side, "points": pts})

    enemy_candidates: list[tuple[float, str, str, list[dict[str, Any]]]] = []
    mate_candidates: list[tuple[float, str, str, list[dict[str, Any]]]] = []
    for pname, flist in by_player.items():
        if pname == you_key:
            continue
        pside = str(flist[0]["side"] or "").upper()
        pts = [
            {"t_sec": float(f["t_sec"]), "x": float(f["radar_x"]), "y": float(f["radar_y"])}
            for f in flist
            if t_start <= float(f["t_sec"]) <= t_end and f["is_alive"]
        ]
        if not pts:
            continue
        min_d = min(_dist(p["x"], p["y"], ev_x, ev_y) for p in pts)
        if pside != player_side:
            enemy_candidates.append((min_d, pname, pside, pts))
        else:
            mate_candidates.append((min_d, pname, pside, pts))

    enemy_candidates.sort(key=lambda item: item[0])
    for _d, pname, pside, pts in enemy_candidates:
        tracks.append({"player_name": pname, "role": "ENEMY", "side": pside, "points": pts})

    nearest_mate_units: float | None = None
    mate_candidates.sort(key=lambda item: item[0])
    if mate_candidates:
        nearest_mate_units = round(mate_candidates[0][0] * RADAR_PCT_TO_UNITS, 1)
        for _d, pname, pside, pts in mate_candidates:
            tracks.append({"player_name": pname, "role": "TEAMMATE", "side": pside, "points": pts})

    enemies_near_count = sum(1 for d, *_ in enemy_candidates if d <= 26.0)
    evaluation = _evaluate_duel(
        event_type=ev_type,
        callout=str(ev["callout"] or ""),
        weapon=str(ev["weapon"] or ""),
        enemies_near=enemies_near_count,
        nearest_mate_units=nearest_mate_units,
        had_utility=had_utility,
        was_traded=was_traded,
    )

    # Include ALL events from THIS exact round inside [t_start, t_end] (no cross-round overlap!)
    enriched_events: list[dict[str, Any]] = []
    for e in window_events:
        if e["event_type"] not in ("KILL", "DEATH", "SMOKE", "FLASH", "MOLOTOV", "HE"):
            continue
        raw_t = t_event + (int(e["tick"]) - ev_tick) / 64.0
        if raw_t < t_start or raw_t > t_end:
            continue
        enriched_events.append({**e, "t_sec": round(raw_t, 2)})

    return {
        "event": dict(ev),
        "round_num": round_num,
        "window_sec": win_sec,
        "t_start": t_start,
        "t_end": t_end,
        "t_event": round(t_event, 2),
        "tracks": tracks,
        "window_events": enriched_events,
        **evaluation,
    }
