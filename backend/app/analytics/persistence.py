import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


def persist_normalized_demo(
    conn: sqlite3.Connection,
    demo: NormalizedDemo,
    target_player_name: str | None = None,
    source: str = "local",
    demo_type: str = "mine",
    analyzed_player: str | None = None,
) -> int:
    """Idempotently persists a NormalizedDemo into matches, match_rounds, and match_players."""
    total_rounds = len(demo.rounds) if demo.rounds else max((k.round_num for k in demo.kills), default=0)
    final_ct = demo.rounds[-1].ct_score if demo.rounds else 0
    final_t = demo.rounds[-1].t_score if demo.rounds else 0

    # Determine score_us / score_them relative to target player if specified
    score_us, score_them, result = final_ct, final_t, "UNKNOWN"
    if target_player_name:
        target = next(
            (p for p in demo.players if p.name.lower() == target_player_name.lower()),
            None,
        )
        if target and target.team == "TR":
            score_us, score_them = final_t, final_ct
    if score_us > score_them:
        result = "WIN"
    elif score_them > score_us:
        result = "LOSS"
    elif total_rounds > 0 and score_us == score_them:
        result = "DRAW"

    conn.execute(
        """
        INSERT INTO matches (
            match_id_external, map_slug, demo_path, result, score_us, score_them,
            total_rounds, source, demo_type, analyzed_player, played_at, parsed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now')), datetime('now'))
        ON CONFLICT(match_id_external) DO UPDATE SET
            map_slug = excluded.map_slug,
            demo_path = excluded.demo_path,
            result = excluded.result,
            score_us = excluded.score_us,
            score_them = excluded.score_them,
            total_rounds = excluded.total_rounds,
            source = excluded.source,
            demo_type = excluded.demo_type,
            analyzed_player = COALESCE(excluded.analyzed_player, matches.analyzed_player),
            played_at = COALESCE(excluded.played_at, matches.played_at),
            parsed_at = datetime('now')
        """,
        (
            demo.match_id,
            demo.map_slug,
            demo.demo_path,
            result,
            score_us,
            score_them,
            total_rounds,
            source,
            demo_type,
            analyzed_player or target_player_name or "",
            demo.played_at,
        ),
    )
    match_row = conn.execute(
        "SELECT id FROM matches WHERE match_id_external = ?", (demo.match_id,)
    ).fetchone()
    match_id = int(match_row["id"])

    # Determine opening kill/death per round
    opening_by_round: dict[int, tuple[str, str]] = {}
    for k in demo.kills:
        if k.round_num not in opening_by_round:
            opening_by_round[k.round_num] = (k.attacker_name, k.victim_name)

    for rnd in demo.rounds:
        op_k, op_v = opening_by_round.get(rnd.round_num, ("", ""))
        conn.execute(
            """
            INSERT INTO match_rounds (
                match_id, round_num, winner_side, reason, bomb_planted, bomb_defused,
                ct_score, t_score, opening_killer, opening_victim
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(match_id, round_num) DO UPDATE SET
                winner_side = excluded.winner_side,
                reason = excluded.reason,
                bomb_planted = excluded.bomb_planted,
                bomb_defused = excluded.bomb_defused,
                ct_score = excluded.ct_score,
                t_score = excluded.t_score,
                opening_killer = excluded.opening_killer,
                opening_victim = excluded.opening_victim
            """,
            (
                match_id,
                rnd.round_num,
                rnd.winner_side,
                rnd.reason,
                int(rnd.bomb_planted),
                int(rnd.bomb_defused),
                rnd.ct_score,
                rnd.t_score,
                op_k,
                op_v,
            ),
        )

    # Aggregate per-player stats for match_players
    rounds_denom = max(total_rounds, 1)
    for player in demo.players:
        sid = player.steamid
        p_kills = [k for k in demo.kills if k.attacker_steamid == sid]
        p_deaths = [k for k in demo.kills if k.victim_steamid == sid]
        p_assists = [k for k in demo.kills if k.assister_name and k.assister_name.lower() == player.name.lower()]
        p_hs = sum(1 for k in p_kills if k.headshot)
        p_flash_assists = sum(1 for k in p_kills if k.assisted_flash)
        p_dmg = sum(d.dmg_health for d in demo.damages if d.attacker_steamid == sid)
        p_util = sum(1 for g in demo.grenades if g.thrower_steamid == sid)
        p_op_k = sum(1 for op_k, _ in opening_by_round.values() if op_k.lower() == player.name.lower())
        p_op_d = sum(1 for _, op_v in opening_by_round.values() if op_v.lower() == player.name.lower())

        kills_n = len(p_kills)
        deaths_n = len(p_deaths)
        kd = round(kills_n / max(deaths_n, 1), 2)
        hs_pct = round((p_hs / max(kills_n, 1)) * 100.0, 1) if kills_n > 0 else 0.0
        adr = round(p_dmg / rounds_denom, 1)

        # Shots fired, hits, missed shots, accuracy %, and spray accuracy %
        non_firearm = {"hegrenade", "inferno", "molotov", "incgrenade", "flashbang", "smokegrenade", "knife"}
        p_shots = [s for s in demo.shots if s.player_steamid == sid]
        p_firearm_hits = [
            d for d in demo.damages
            if d.attacker_steamid == sid
            and d.attacker_steamid != d.victim_steamid
            and d.weapon.lower() not in non_firearm
            and "knife" not in d.weapon.lower()
        ]
        shots_fired = len(p_shots)
        shots_hit = min(len(p_firearm_hits), shots_fired) if shots_fired > 0 else 0
        missed_shots = max(0, shots_fired - shots_hit)
        accuracy_pct = round((shots_hit / max(shots_fired, 1)) * 100.0, 1) if shots_fired > 0 else 0.0

        # Spray shots: consecutive shots in same round <= 22 ticks (~0.34s at 64 tick)
        hit_ticks_by_round: dict[int, list[int]] = {}
        for d in p_firearm_hits:
            hit_ticks_by_round.setdefault(d.round_num, []).append(d.tick)

        spray_shots = 0
        spray_hits = 0
        prev_round = -1
        prev_tick = -999
        for s in p_shots:
            if s.round_num == prev_round and 0 < (s.tick - prev_tick) <= 22:
                spray_shots += 1
                rticks = hit_ticks_by_round.get(s.round_num, [])
                if any(-2 <= (ht - s.tick) <= 6 for ht in rticks):
                    spray_hits += 1
            prev_round = s.round_num
            prev_tick = s.tick
        spray_accuracy_pct = round((spray_hits / max(spray_shots, 1)) * 100.0, 1) if spray_shots > 0 else 0.0

        conn.execute(
            """
            INSERT INTO match_players (
                match_id, steamid, player_name, team, kills, deaths, assists, headshots,
                damage, adr, hs_pct, kd_ratio, opening_kills, opening_deaths,
                flash_assists, utility_thrown,
                shots_fired, shots_hit, missed_shots, accuracy_pct, spray_shots, spray_accuracy_pct
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(match_id, steamid) DO UPDATE SET
                player_name = excluded.player_name,
                team = excluded.team,
                kills = excluded.kills,
                deaths = excluded.deaths,
                assists = excluded.assists,
                headshots = excluded.headshots,
                damage = excluded.damage,
                adr = excluded.adr,
                hs_pct = excluded.hs_pct,
                kd_ratio = excluded.kd_ratio,
                opening_kills = excluded.opening_kills,
                opening_deaths = excluded.opening_deaths,
                flash_assists = excluded.flash_assists,
                utility_thrown = excluded.utility_thrown,
                shots_fired = excluded.shots_fired,
                shots_hit = excluded.shots_hit,
                missed_shots = excluded.missed_shots,
                accuracy_pct = excluded.accuracy_pct,
                spray_shots = excluded.spray_shots,
                spray_accuracy_pct = excluded.spray_accuracy_pct
            """,
            (
                match_id,
                sid,
                player.name,
                player.team,
                kills_n,
                deaths_n,
                len(p_assists),
                p_hs,
                p_dmg,
                adr,
                hs_pct,
                kd,
                p_op_k,
                p_op_d,
                p_flash_assists,
                p_util,
                shots_fired,
                shots_hit,
                missed_shots,
                accuracy_pct,
                spray_shots,
                spray_accuracy_pct,
            ),
        )

    return match_id


def list_match_history(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    if map_slug:
        rows = conn.execute(
            """
            SELECT * FROM matches
            WHERE map_slug = ?
            ORDER BY parsed_at DESC LIMIT ?
            """,
            (map_slug.lower(), limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM matches ORDER BY parsed_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_match_detail(conn: sqlite3.Connection, match_id: int) -> dict[str, Any] | None:
    match_row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not match_row:
        return None
    players = conn.execute(
        "SELECT * FROM match_players WHERE match_id = ? ORDER BY kills DESC, adr DESC",
        (match_id,),
    ).fetchall()
    rounds = conn.execute(
        "SELECT * FROM match_rounds WHERE match_id = ? ORDER BY round_num ASC",
        (match_id,),
    ).fetchall()
    return {
        "match": dict(match_row),
        "players": [dict(p) for p in players],
        "rounds": [dict(r) for r in rounds],
    }
