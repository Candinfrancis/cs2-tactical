import sqlite3
from typing import Any

from app.analytics.normalizer import NormalizedDemo


def analyze_rounds_from_demo(demo: NormalizedDemo) -> list[dict[str, Any]]:
    """Computes detailed per-round breakdown from a NormalizedDemo."""
    rounds_out: list[dict[str, Any]] = []
    round_nums = sorted({r.round_num for r in demo.rounds} | {k.round_num for k in demo.kills})
    round_map = {r.round_num: r for r in demo.rounds}

    for rnum in round_nums:
        rnd = round_map.get(rnum)
        r_kills = [k for k in demo.kills if k.round_num == rnum]
        r_nades = [g for g in demo.grenades if g.round_num == rnum]

        kills_by_player: dict[str, int] = {}
        for k in r_kills:
            if k.attacker_name:
                kills_by_player[k.attacker_name] = kills_by_player.get(k.attacker_name, 0) + 1

        multikills = [
            {"player": name, "kills": cnt}
            for name, cnt in kills_by_player.items()
            if cnt >= 2
        ]
        opening = r_kills[0] if r_kills else None

        nade_counts = {"SMOKE": 0, "MOLOTOV": 0, "FLASH": 0, "HE": 0}
        for g in r_nades:
            if g.grenade_type in nade_counts:
                nade_counts[g.grenade_type] += 1

        rounds_out.append(
            {
                "round_num": rnum,
                "half": "FIRST" if rnum <= 12 else ("SECOND" if rnum <= 24 else "OVERTIME"),
                "is_pistol": rnum in (1, 13),
                "winner_side": rnd.winner_side if rnd else "UNKNOWN",
                "reason": rnd.reason if rnd else "",
                "bomb_planted": rnd.bomb_planted if rnd else False,
                "bomb_defused": rnd.bomb_defused if rnd else False,
                "ct_score": rnd.ct_score if rnd else 0,
                "t_score": rnd.t_score if rnd else 0,
                "kills_count": len(r_kills),
                "opening_duel": {
                    "killer": opening.attacker_name,
                    "victim": opening.victim_name,
                    "weapon": opening.weapon,
                    "killer_side": opening.attacker_team,
                }
                if opening
                else None,
                "multikills": multikills,
                "utility": nade_counts,
            }
        )
    return rounds_out


def get_match_rounds_analysis(conn: sqlite3.Connection, match_id: int) -> dict[str, Any] | None:
    match_row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not match_row:
        return None

    rows = conn.execute(
        "SELECT * FROM match_rounds WHERE match_id = ? ORDER BY round_num ASC",
        (match_id,),
    ).fetchall()

    timeline: list[dict[str, Any]] = []
    max_ct_streak = 0
    max_tr_streak = 0
    cur_ct_streak = 0
    cur_tr_streak = 0
    pistol_winners: list[dict[str, Any]] = []
    half_summary = {
        "first_half": {"ct": 0, "tr": 0},
        "second_half": {"ct": 0, "tr": 0},
        "overtime": {"ct": 0, "tr": 0},
    }

    for r in rows:
        rnum = int(r["round_num"])
        winner = str(r["winner_side"])
        if winner == "CT":
            cur_ct_streak += 1
            cur_tr_streak = 0
            max_ct_streak = max(max_ct_streak, cur_ct_streak)
        elif winner == "TR":
            cur_tr_streak += 1
            cur_ct_streak = 0
            max_tr_streak = max(max_tr_streak, cur_tr_streak)

        half_key = "first_half" if rnum <= 12 else ("second_half" if rnum <= 24 else "overtime")
        if winner == "CT":
            half_summary[half_key]["ct"] += 1
        elif winner == "TR":
            half_summary[half_key]["tr"] += 1

        if rnum in (1, 13):
            pistol_winners.append({"round_num": rnum, "winner_side": winner})

        timeline.append(
            {
                "round_num": rnum,
                "half": half_key,
                "is_pistol": rnum in (1, 13),
                "winner_side": winner,
                "reason": r["reason"],
                "bomb_planted": bool(r["bomb_planted"]),
                "bomb_defused": bool(r["bomb_defused"]),
                "ct_score": r["ct_score"],
                "t_score": r["t_score"],
                "opening_killer": r["opening_killer"],
                "opening_victim": r["opening_victim"],
                "streak": cur_ct_streak if winner == "CT" else cur_tr_streak,
            }
        )

    return {
        "match_id": match_id,
        "map_slug": match_row["map_slug"],
        "total_rounds": len(timeline),
        "max_ct_streak": max_ct_streak,
        "max_tr_streak": max_tr_streak,
        "pistol_rounds": pistol_winners,
        "half_summary": half_summary,
        "rounds": timeline,
    }
