import sqlite3
from typing import Any


def load_player_aim_profile(
    conn: sqlite3.Connection,
    match_id: int,
    player_name: str,
) -> dict[str, float]:
    """Fetches real match aim/spray stats for a player from match_players."""
    row = conn.execute(
        """
        SELECT accuracy_pct, hs_pct, spray_accuracy_pct, opening_kills, opening_deaths
        FROM match_players
        WHERE match_id = ? AND LOWER(player_name) = LOWER(?)
        LIMIT 1
        """,
        (match_id, player_name),
    ).fetchone()

    if not row:
        return {
            "accuracy_pct": 24.0,
            "hs_pct": 42.0,
            "spray_pct": 26.0,
            "opening_pct": 48.0,
        }

    op_k = int(row["opening_kills"] or 0)
    op_d = int(row["opening_deaths"] or 0)
    op_pct = round((op_k / max(op_k + op_d, 1)) * 100.0, 1) if (op_k + op_d) > 0 else 48.0
    return {
        "accuracy_pct": float(row["accuracy_pct"] or 24.0),
        "hs_pct": float(row["hs_pct"] or 42.0),
        "spray_pct": float(row["spray_accuracy_pct"] or 26.0),
        "opening_pct": op_pct,
    }


def compute_win_prediction(
    aim_profile: dict[str, float],
    utilities: list[dict[str, Any]],
    has_teammate_support: bool = True,
    weapon_used: str = "AK-47",
    budget_tier: str = "FULL_BUY",
    weapon_bonus_pct: float = 0.0,
) -> dict[str, Any]:
    """Calculates Real (dry peek) vs. Simulated (with utility & trade) success probability."""
    acc = aim_profile["accuracy_pct"]
    hs = aim_profile["hs_pct"]
    spray = aim_profile["spray_pct"]
    opening = aim_profile["opening_pct"]

    # Baseline dry-peek probability driven by player's real mechanical stats
    raw_base = 22.0 + (acc * 0.45) + (hs * 0.14) + (spray * 0.22) + ((opening - 50.0) * 0.15)
    real_win_pct = round(max(15.0, min(78.0, raw_base)), 1)

    factors: list[str] = [
        f"Base mecânica ({weapon_used}): Accuracy {acc:.1f}%, HS {hs:.1f}%, Spray {spray:.1f}%"
    ]
    bonus = 0.0
    utypes = {str(u.get("type", "")).upper() for u in utilities}

    if "SMOKE" in utypes:
        bonus += 14.0
        factors.append("+14% Smoke a cortar ângulo secundário / crossfire")
    if "FLASH" in utypes:
        bonus += 18.0
        factors.append("+18% Flash de suporte para cegar o adversário")
    if "MOLOTOV" in utypes:
        bonus += 9.0
        factors.append("+9% Molotov para forçar reposicionamento do anchor")
    if has_teammate_support:
        bonus += 8.0
        factors.append("+8% Colega em distância de trade")
    if weapon_bonus_pct != 0.0:
        bonus += weapon_bonus_pct
        sign = "+" if weapon_bonus_pct > 0 else ""
        factors.append(f"{sign}{weapon_bonus_pct:.0f}% Ajuste de alcance/arma ({weapon_used})")

    simulated_win_pct = round(max(18.0, min(94.0, real_win_pct + bonus)), 1)
    delta_pct = round(simulated_win_pct - real_win_pct, 1)

    return {
        "real_win_pct": real_win_pct,
        "simulated_win_pct": simulated_win_pct,
        "delta_pct": delta_pct,
        "weapon_used": weapon_used,
        "budget_tier": budget_tier,
        "player_accuracy_pct": round(acc, 1),
        "player_hs_pct": round(hs, 1),
        "player_spray_pct": round(spray, 1),
        "factors_pt": factors,
    }


def generate_shot_exchanges(
    players: list[dict[str, Any]],
    utilities: list[dict[str, Any]],
    aim_profile: dict[str, float],
    duration_sec: float,
    weapon_used: str = "AK-47",
) -> list[dict[str, Any]]:
    """Generates simulated bullet exchanges at post-utility contact proportional to player stats."""
    you = next((p for p in players if p.get("role") == "YOU"), None)
    enemies = [p for p in players if p.get("role") == "ENEMY"]
    if not you or not enemies:
        return []

    max_det = max((float(u.get("detonate_sec", 2.5)) for u in utilities), default=2.5)
    t_contact = round(min(max(2.0, duration_sec - 2.0), max_det + 0.7), 1)

    def _pos_at(actor: dict[str, Any], t_val: float) -> tuple[float, float]:
        kfs = actor.get("keyframes", [])
        if not kfs:
            return 50.0, 50.0
        chosen = kfs[0]
        for k in kfs:
            if float(k.get("t", 0.0)) <= t_val:
                chosen = k
        return float(chosen.get("x", 50.0)), float(chosen.get("y", 50.0))

    yx, yy = _pos_at(you, t_contact)
    # Nearest enemy at contact time
    nearest_enemy = min(
        enemies,
        key=lambda e: ((_pos_at(e, t_contact)[0] - yx) ** 2 + (_pos_at(e, t_contact)[1] - yy) ** 2),
    )
    ex, ey = _pos_at(nearest_enemy, t_contact)
    # Never draw bullet tracers across the entire map through walls!
    if ((ex - yx) ** 2 + (ey - yy) ** 2) ** 0.5 > 24.0:
        return []

    acc = aim_profile["accuracy_pct"]
    hs = aim_profile["hs_pct"]
    # 4 simulated shots from YOU: hits based on accuracy + utility boost
    shots: list[dict[str, Any]] = []
    num_shots = 4 if acc >= 20.0 else 5
    hit_threshold = 2 if acc >= 25.0 else 1

    for i in range(num_shots):
        is_hit = i >= (num_shots - hit_threshold - 1)
        is_hs = is_hit and (i == num_shots - 1) and hs >= 35.0
        jitter_x = 0.0 if is_hit else (1.8 if i % 2 == 0 else -1.8)
        jitter_y = 0.0 if is_hit else (-1.4 if i % 2 == 0 else 1.4)
        shots.append(
            {
                "t": round(t_contact + i * 0.25, 2),
                "shooter_role": "YOU",
                "from_x": round(yx, 2),
                "from_y": round(yy, 2),
                "to_x": round(max(2.0, min(98.0, ex + jitter_x)), 2),
                "to_y": round(max(2.0, min(98.0, ey + jitter_y)), 2),
                "hit": is_hit,
                "headshot": is_hs,
                "weapon": weapon_used,
            }
        )

    # Enemy return shot (less accurate when flashed/smoked)
    has_flash = any(str(u.get("type", "")).upper() == "FLASH" for u in utilities)
    shots.append(
        {
            "t": round(t_contact + 0.35, 2),
            "shooter_role": "ENEMY",
            "from_x": round(ex, 2),
            "from_y": round(ey, 2),
            "to_x": round(max(2.0, min(98.0, yx + (2.5 if has_flash else 0.8))), 2),
            "to_y": round(max(2.0, min(98.0, yy - (2.2 if has_flash else 0.6))), 2),
            "hit": not has_flash,
            "headshot": False,
            "weapon": "M4A1-S",
        }
    )
    return shots
