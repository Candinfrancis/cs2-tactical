"""Context-aware, geometrically validated, and timing-synchronized utility planner for 2D simulations."""

import json
import math
import sqlite3
from typing import Any

from app.analytics.pro_utilities import list_pro_real_utilities
from app.tactical.radar_collision import is_line_clear_of_solids


def _dist(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)


def _pos_at_time(keyframes: list[dict[str, Any]], t: float) -> tuple[float, float]:
    if not keyframes:
        return 50.0, 50.0
    if t <= float(keyframes[0]["t"]):
        return float(keyframes[0]["x"]), float(keyframes[0]["y"])
    for idx in range(len(keyframes) - 1):
        a = keyframes[idx]
        b = keyframes[idx + 1]
        ta, tb = float(a["t"]), float(b["t"])
        if ta <= t <= tb:
            span = max(0.01, tb - ta)
            alpha = (t - ta) / span
            return (
                float(a["x"]) + (float(b["x"]) - float(a["x"])) * alpha,
                float(a["y"]) + (float(b["y"]) - float(a["y"])) * alpha,
            )
    return float(keyframes[-1]["x"]), float(keyframes[-1]["y"])


def audit_round_utilities(
    conn: sqlite3.Connection,
    match_id: int,
    round_num: int,
    player_name: str,
) -> dict[str, Any]:
    """Reads what utilities and mistakes actually occurred for the player in this round."""
    util_rows = conn.execute(
        """
        SELECT event_type, callout, radar_x, radar_y
        FROM demo_events_xy
        WHERE match_id = ? AND round_num = ? AND LOWER(player_name) = LOWER(?)
          AND event_type IN ('SMOKE', 'FLASH', 'MOLOTOV', 'HE')
        """,
        (match_id, round_num, player_name),
    ).fetchall()
    used_types = {str(r["event_type"]).upper() for r in util_rows}

    mistake_rows = conn.execute(
        """
        SELECT mistake_type
        FROM demo_mistakes
        WHERE match_id = ? AND round_num = ? AND LOWER(player_name) = LOWER(?)
        """,
        (match_id, round_num, player_name),
    ).fetchall()
    mistakes = {str(r["mistake_type"]).upper() for r in mistake_rows}

    return {
        "used_types": sorted(used_types),
        "mistakes": sorted(mistakes),
        "had_smoke": "SMOKE" in used_types,
        "had_flash": "FLASH" in used_types,
        "had_molotov": "MOLOTOV" in used_types,
        "had_team_flash": "TEAM_FLASH" in mistakes,
        "wasted_utility": "WASTED_UTILITY" in mistakes,
    }


def estimate_contact_sec(
    you_kfs: list[dict[str, Any]],
    enemy_actors: list[dict[str, Any]],
    duration_sec: float,
) -> float:
    """Finds the first timestamp where YOU approaches an enemy or reaches the mid/end of the route."""
    if not you_kfs:
        return 5.0
    if enemy_actors:
        for kf in you_kfs:
            t = float(kf["t"])
            if t < 1.5:
                continue
            yx, yy = float(kf["x"]), float(kf["y"])
            for en in enemy_actors:
                ex, ey = _pos_at_time(en.get("keyframes", []), t)
                if _dist(yx, yy, ex, ey) <= 26.0:
                    return round(max(3.5, min(duration_sec - 1.5, t)), 1)
    mid_t = float(you_kfs[min(len(you_kfs) - 1, max(0, int(len(you_kfs) * 0.65)))]["t"])
    return round(max(4.0, min(duration_sec - 1.5, mid_t)), 1)


def is_flash_safe_for_team(
    flash_to_x: float,
    flash_to_y: float,
    friendly_positions: list[tuple[float, float]],
    enemy_positions: list[tuple[float, float]],
) -> bool:
    """Rejects flashes that pop right on top of teammates or nowhere near enemies."""
    for fx, fy in friendly_positions:
        if _dist(flash_to_x, flash_to_y, fx, fy) < 8.5:
            return False
    if enemy_positions:
        nearest_en = min(_dist(flash_to_x, flash_to_y, ex, ey) for ex, ey in enemy_positions)
        if nearest_en > 36.0:
            return False
    return True


def is_smoke_blocking_enemy(
    smoke_to_x: float,
    smoke_to_y: float,
    you_xy: tuple[float, float],
    enemy_positions: list[tuple[float, float]],
) -> bool:
    """Rejects smokes that land directly on the player without blocking an enemy angle."""
    if _dist(smoke_to_x, smoke_to_y, you_xy[0], you_xy[1]) < 4.5:
        return False
    if enemy_positions:
        nearest_en = min(_dist(smoke_to_x, smoke_to_y, ex, ey) for ex, ey in enemy_positions)
        if nearest_en > 42.0:
            return False
    return True


def _load_feedback_suppressions(
    conn: sqlite3.Connection,
    match_id: int,
    round_num: int,
    player_name: str,
    map_slug: str,
) -> set[str]:
    """Reads explicit user negative feedback (-1) to deterministically suppress unwanted utilities."""
    rows = conn.execute(
        """
        SELECT comment_pt, target_ref, match_id
        FROM ai_coaching_feedback
        WHERE rating = -1
          AND (LOWER(player_name) = LOWER(?) OR player_name = '')
          AND (LOWER(map_slug) = LOWER(?) OR map_slug = '')
        ORDER BY id DESC
        LIMIT 20
        """,
        (player_name, map_slug),
    ).fetchall()
    suppressed: set[str] = set()
    round_tag = f"R{round_num}"
    for r in rows:
        txt = str(r["comment_pt"] or "").lower()
        ref = str(r["target_ref"] or "").upper()
        same_round = (r["match_id"] == match_id and ref == round_tag)
        if any(k in txt for k in ("sem util", "sem granada", "nenhuma")):
            suppressed.update({"FLASH", "SMOKE", "MOLOTOV"})
        else:
            if "sem flash" in txt or ("parar" in txt and "flash" in txt):
                suppressed.add("FLASH")
            if "sem smoke" in txt or ("parar" in txt and "smoke" in txt):
                suppressed.add("SMOKE")
            if "sem molo" in txt:
                suppressed.add("MOLOTOV")
        if same_round and not txt:
            suppressed.update({"FLASH", "SMOKE", "MOLOTOV"})
    return suppressed


def plan_tactical_utilities(
    conn: sqlite3.Connection,
    match_id: int,
    round_num: int,
    map_slug: str,
    you_side: str,
    player_name: str,
    callout: str,
    improvement_text: str,
    budget_tier: str,
    players: list[dict[str, Any]],
    duration_sec: float,
) -> dict[str, Any]:
    """Plans validated, non-redundant, timing-synchronized utilities for the 2D simulation."""
    audit = audit_round_utilities(conn, match_id, round_num, player_name)
    friendly_actors = [p for p in players if p.get("role") in ("YOU", "TEAMMATE")]
    you_only_actors = [p for p in players if p.get("role") == "YOU"]
    enemy_actors = [p for p in players if p.get("role") == "ENEMY"]
    you_actor = you_only_actors[0] if you_only_actors else {"label": player_name, "keyframes": []}
    you_kfs = you_actor.get("keyframes", [])
    contact_sec = estimate_contact_sec(you_kfs, enemy_actors, duration_sec)

    tier = (budget_tier or "FULL_BUY").upper()
    imp_lower = improvement_text.lower()
    mistakes = set(audit["mistakes"])

    # Decide which utility types actually make sense in this context
    if tier == "ECO":
        desired_types: list[str] = []
        verdict_pt = "Ronda ECO — sem orçamento para executes; foco em stack, crossfire e arma curta."
    elif audit["had_team_flash"] or "team" in imp_lower and "flash" in imp_lower:
        desired_types = ["FLASH"]
        verdict_pt = "Correção de Team-Flash — substituída por pop-flash segura sem cegar a equipa."
    elif tier == "FORCE_BUY":
        desired_types = ["FLASH"] if not audit["had_flash"] else []
        if "OPENING_DEATH" in mistakes or "smoke" in imp_lower:
            desired_types = ["SMOKE", "FLASH"]
        verdict_pt = "Ronda Force Buy — utilitário mínimo (Flash/Smoke) apenas para o duelo principal."
    elif audit["had_smoke"] and not audit["wasted_utility"]:
        desired_types = ["FLASH"]
        if tier == "FULL_BUY" and ("molotov" in imp_lower or "site" in imp_lower or "clear" in imp_lower):
            desired_types.append("MOLOTOV")
        verdict_pt = "Smoke já usada nesta ronda — mantida a abordagem e ajustada apenas a Flash/Timing."
    else:
        desired_types = ["SMOKE", "FLASH"]
        if tier == "FULL_BUY" and ("molotov" in imp_lower or "molo" in imp_lower or "execute" in imp_lower or "site" in imp_lower):
            desired_types.append("MOLOTOV")
        verdict_pt = (
            "Utilitário desperdiçado na ronda — sequência Smoke → Flash agendada antes do contacto."
            if audit["wasted_utility"]
            else f"Sequência tática sincronizada antes do contacto ({contact_sec}s)."
        )

    # Apply explicit user feedback suppressions (so 👎 Corrigir actually changes the 2D simulation!)
    suppressed = _load_feedback_suppressions(conn, match_id, round_num, player_name, map_slug)
    if suppressed:
        desired_types = [u for u in desired_types if u not in suppressed]
        if not desired_types:
            verdict_pt = "Regra do utilizador aplicada: utilitários removidos desta jogada."

    timing_offsets = {
        "SMOKE": (-3.6, 1.6, 13.0),
        "MOLOTOV": (-2.4, 1.3, 7.0),
        "FLASH": (-1.5, 1.1, 2.0),
    }

    max_throw_dist = {
        "SMOKE": 48.0,
        "MOLOTOV": 20.0,
        "FLASH": 14.0,
    }
    max_origin_snap_by_type = {
        "SMOKE": 10.0,  # Smokes can be adjusted from nearby cover before peeking
        "MOLOTOV": 6.0,
        "FLASH": 4.5,   # Flashes stay strict + radar collision checked
    }

    callout_lower = callout.lower().strip()
    you_at_contact = _pos_at_time(you_kfs, contact_sec)
    planned: list[dict[str, Any]] = []

    for utype in desired_types:
        offset, flight_sec, active_dur = timing_offsets[utype]
        candidates = list_pro_real_utilities(conn, map_slug, side=you_side, utility_type=utype, limit=30)
        if not candidates:
            continue

        # Match Pro utilities near YOU's real position
        valid_matches: list[tuple[float, dict[str, Any], dict[str, Any], dict[str, Any]]] = []
        for cand in candidates:
            px, py = float(cand["from_x"]), float(cand["from_y"])
            tx, ty = float(cand["to_x"]), float(cand["to_y"])
            throw_dist = _dist(px, py, tx, ty)
            if throw_dist < 3.0 or throw_dist > max_throw_dist[utype]:
                continue

            # ONLY plan utilities thrown by YOU (never alter teammates' smokes/flashes!)
            best_actor: dict[str, Any] | None = None
            best_kf: dict[str, Any] | None = None
            best_d = max_origin_snap_by_type[utype]
            for actor in you_only_actors:
                for kf in actor.get("keyframes", []):
                    t_kf = float(kf.get("t", 0.0))
                    if t_kf > max(contact_sec, duration_sec - 1.0):
                        continue
                    d = _dist(float(kf["x"]), float(kf["y"]), px, py)
                    if d < best_d:
                        best_d = d
                        best_actor = actor
                        best_kf = kf

            if best_actor is None or best_kf is None:
                continue

            t_throw = round(max(1.0, float(best_kf["t"])), 1)
            t_det = round(t_throw + flight_sec, 1)
            friendly_at_det = [_pos_at_time(a.get("keyframes", []), t_det) for a in friendly_actors]
            enemy_at_det = [_pos_at_time(e.get("keyframes", []), t_det) for e in enemy_actors]

            if utype == "FLASH" and not is_flash_safe_for_team(tx, ty, friendly_at_det, enemy_at_det):
                continue

            raw_traj = cand.get("trajectory_json") or "[]"
            try:
                parsed_traj = json.loads(raw_traj) if isinstance(raw_traj, str) else list(raw_traj)
            except Exception:
                parsed_traj = []
            has_real_traj = isinstance(parsed_traj, list) and len(parsed_traj) >= 2

            if utype in ("FLASH", "MOLOTOV") and not has_real_traj:
                from_z = best_kf.get("z")
                to_z = parsed_traj[-1].get("z") if (isinstance(parsed_traj, list) and parsed_traj) else None
                if not is_line_clear_of_solids(
                    map_slug,
                    float(best_kf["x"]),
                    float(best_kf["y"]),
                    tx,
                    ty,
                    max_solid_ratio=0.08,
                    from_z=float(from_z) if from_z is not None else None,
                    to_z=float(to_z) if to_z is not None else None,
                ):
                    continue
            if utype == "SMOKE" and not is_smoke_blocking_enemy(tx, ty, you_at_contact, enemy_at_det):
                continue

            callout_bonus = -20.0 if (callout_lower and callout_lower in str(cand.get("callout_to", "")).lower()) else 0.0
            usage_bonus = -min(10.0, float(cand.get("usage_count", 1)) * 2.0)
            score = best_d + callout_bonus + usage_bonus
            valid_matches.append((score, cand, best_actor, best_kf))

        if not valid_matches:
            continue

        valid_matches.sort(key=lambda item: item[0])
        _, chosen, best_actor, best_kf = valid_matches[0]
        # Ensure Smoke throws before Flash if both exist
        throw_sec = round(max(1.0, float(best_kf["t"])), 1)
        if utype == "FLASH" and planned:
            prev_smoke_t = max((float(u["throw_sec"]) for u in planned if u["type"] == "SMOKE"), default=0.0)
            if prev_smoke_t > 0.0 and throw_sec <= prev_smoke_t:
                throw_sec = round(prev_smoke_t + 0.8, 1)
        detonate_sec = round(throw_sec + flight_sec, 1)

        c_from = chosen.get("callout_from") or "Posição Tática"
        c_to = chosen.get("callout_to") or callout or "Choke Point"
        uses = int(chosen.get("usage_count") or 1)
        try:
            chosen_traj = json.loads(chosen.get("trajectory_json") or "[]")
            if not isinstance(chosen_traj, list):
                chosen_traj = []
        except Exception:
            chosen_traj = []
        planned.append(
            {
                "type": utype,
                "utility_id": int(chosen["id"]) if chosen.get("id") is not None else None,
                "thrower_label": best_actor["label"],
                "throw_type": chosen.get("throw_type") or "Pro Demo",
                "callout_from": c_from,
                "callout_to": c_to,
                "from_x": round(max(4.0, min(96.0, float(best_kf["x"]))), 2),
                "from_y": round(max(4.0, min(96.0, float(best_kf["y"]))), 2),
                "to_x": round(max(4.0, min(96.0, float(chosen["to_x"]))), 2),
                "to_y": round(max(4.0, min(96.0, float(chosen["to_y"]))), 2),
                "throw_sec": throw_sec,
                "detonate_sec": detonate_sec,
                "duration_sec": active_dur,
                "note_pt": f"{utype.title()} ({throw_sec}s): {c_from} → {c_to} ({uses}x Pro)",
                "trajectory": chosen_traj,
            }
        )

    if not planned and tier != "ECO":
        verdict_pt = "Sem lineup Pro válido a partir da tua posição real — foca-te no posicionamento/reposition sem lançar granadas através de paredes."

    return {
        "utilities": planned,
        "audit": audit,
        "contact_sec": contact_sec,
        "utility_verdict_pt": verdict_pt,
    }
