import sqlite3
from typing import Any

from app.analytics.coord_mapper import load_map_callout_coords, nearest_callout, world_xy_to_radar_pct
from app.analytics.normalizer import NormalizedDemo


GRENADE_PURCHASE_ITEMS = {
    "SMOKEGRENADE",
    "FLASHBANG",
    "MOLOTOV",
    "INCGRENADE",
    "HEGRENADE",
}


def detect_mistakes_from_demo(
    demo: NormalizedDemo,
    callout_coords: list[tuple[str, float, float]],
    target_player_name: str | None = None,
    trade_window_ticks: int = 320,
) -> list[dict[str, Any]]:
    """
    Detects concrete round-by-round tactical & utility mistakes from a NormalizedDemo:
      1. UNTRADED_OPENING_DEATH (HIGH)
      2. MAN_ADVANTAGE_LOST (HIGH)
      3. UTILITY_WASTED (MEDIUM)
      4. TEAM_FLASH (MEDIUM)
      5. REPEATED_DEATH_ZONE (MEDIUM)
    """
    mistakes: list[dict[str, Any]] = []
    round_winners = {r.round_num: r.winner_side for r in demo.rounds}

    def _matches_target(name: str) -> bool:
        if not target_player_name:
            return True
        return name.lower() == target_player_name.lower()

    # Group events by round
    kills_by_round: dict[int, list[Any]] = {}
    for k in demo.kills:
        kills_by_round.setdefault(k.round_num, []).append(k)

    nades_by_round_player: dict[tuple[int, str], int] = {}
    for g in demo.grenades:
        if g.thrower_name:
            key = (g.round_num, g.thrower_name.lower())
            nades_by_round_player[key] = nades_by_round_player.get(key, 0) + 1

    nade_buys_by_round_player: dict[tuple[int, str], int] = {}
    for p in demo.purchases:
        if p.player_name and p.item_name in GRENADE_PURCHASE_ITEMS:
            key = (p.round_num, p.player_name.lower())
            nade_buys_by_round_player[key] = nade_buys_by_round_player.get(key, 0) + 1

    death_zones_by_player: dict[tuple[str, str], list[int]] = {}

    for rnum, r_kills in sorted(kills_by_round.items()):
        if not r_kills:
            continue

        # 1. Opening death without trade
        first_kill = r_kills[0]
        if _matches_target(first_kill.victim_name):
            traded = any(
                k.victim_name.lower() == first_kill.attacker_name.lower()
                and 0 < (k.tick - first_kill.tick) <= trade_window_ticks
                for k in r_kills[1:]
            )
            if not traded:
                rx, ry = world_xy_to_radar_pct(demo.map_slug, first_kill.victim_x, first_kill.victim_y)
                cname = nearest_callout(rx, ry, callout_coords)
                mistakes.append(
                    {
                        "round_num": rnum,
                        "tick": first_kill.tick,
                        "player_name": first_kill.victim_name,
                        "side": first_kill.victim_team,
                        "callout": cname,
                        "mistake_type": "UNTRADED_OPENING_DEATH",
                        "severity": "HIGH",
                        "description_pt": (
                            f"Ronda {rnum}: Morte de abertura isolada em {cname} ({first_kill.weapon}) "
                            "sem trade possível da equipa."
                        ),
                    }
                )

        # 2. Man-advantage lost (team got first blood and still lost the round)
        winner = round_winners.get(rnum, "UNKNOWN")
        if (
            winner in ("CT", "TR")
            and first_kill.attacker_team in ("CT", "TR")
            and first_kill.attacker_team != winner
            and _matches_target(first_kill.attacker_name)
        ):
            mistakes.append(
                {
                    "round_num": rnum,
                    "tick": first_kill.tick,
                    "player_name": first_kill.attacker_name,
                    "side": first_kill.attacker_team,
                    "callout": "Map-Wide",
                    "mistake_type": "MAN_ADVANTAGE_LOST",
                    "severity": "HIGH",
                    "description_pt": (
                        f"Ronda {rnum}: Vantagem numérica inicial desperdiçada — a equipa abriu 5v4 "
                        f"({first_kill.attacker_team}) mas perdeu a ronda."
                    ),
                }
            )

        # 3. Utility wasted (bought grenades in round, died, threw 0 grenades)
        for k in r_kills:
            vname = k.victim_name
            if not vname or not _matches_target(vname):
                continue
            bought = nade_buys_by_round_player.get((rnum, vname.lower()), 0)
            thrown = nades_by_round_player.get((rnum, vname.lower()), 0)
            if bought > 0 and thrown == 0:
                rx, ry = world_xy_to_radar_pct(demo.map_slug, k.victim_x, k.victim_y)
                cname = nearest_callout(rx, ry, callout_coords)
                mistakes.append(
                    {
                        "round_num": rnum,
                        "tick": k.tick,
                        "player_name": vname,
                        "side": k.victim_team,
                        "callout": cname,
                        "mistake_type": "UTILITY_WASTED",
                        "severity": "MEDIUM",
                        "description_pt": (
                            f"Ronda {rnum}: Morreste em {cname} com {bought} granada(s) comprada(s) "
                            "sem lançar nenhuma."
                        ),
                    }
                )

            # Track death zones for repeated-death check
            if k.victim_x != 0.0 or k.victim_y != 0.0:
                rx, ry = world_xy_to_radar_pct(demo.map_slug, k.victim_x, k.victim_y)
                cname = nearest_callout(rx, ry, callout_coords)
                if cname != "Unknown":
                    death_zones_by_player.setdefault((vname, cname), []).append(rnum)

    # 4. Team-flashes >= 1.5s
    for b in demo.blinds:
        if b.is_team_flash and b.blind_duration >= 1.5 and _matches_target(b.attacker_name):
            mistakes.append(
                {
                    "round_num": b.round_num,
                    "tick": b.tick,
                    "player_name": b.attacker_name,
                    "side": b.attacker_team,
                    "callout": "Team Flash",
                    "mistake_type": "TEAM_FLASH",
                    "severity": "MEDIUM",
                    "description_pt": (
                        f"Ronda {b.round_num}: Team-flash de {b.blind_duration:.1f}s em {b.victim_name}."
                    ),
                }
            )

    # 5. Repeated deaths in same callout (>= 3 times)
    for (pname, cname), rounds_list in death_zones_by_player.items():
        if len(rounds_list) >= 3:
            mistakes.append(
                {
                    "round_num": rounds_list[-1],
                    "tick": 0,
                    "player_name": pname,
                    "side": "UNKNOWN",
                    "callout": cname,
                    "mistake_type": "REPEATED_DEATH_ZONE",
                    "severity": "LOW",
                    "description_pt": (
                        f"Padrão previsível: {len(rounds_list)} mortes na zona {cname} "
                        f"(rondas {', '.join(str(r) for r in rounds_list[:5])})."
                    ),
                }
            )

    mistakes.sort(key=lambda m: (m["round_num"], m["tick"]))
    return mistakes


def persist_demo_mistakes_and_xy(
    conn: sqlite3.Connection,
    match_id: int,
    demo: NormalizedDemo,
    target_player_name: str | None = None,
) -> dict[str, int]:
    """Persists detected mistakes and mapped XY kill/death/utility events for a match."""
    callout_coords = load_map_callout_coords(conn, demo.map_slug)

    conn.execute("DELETE FROM demo_mistakes WHERE match_id = ?", (match_id,))
    conn.execute("DELETE FROM demo_events_xy WHERE match_id = ?", (match_id,))

    mistakes = detect_mistakes_from_demo(
        demo,
        callout_coords=callout_coords,
        target_player_name=target_player_name,
    )
    for m in mistakes:
        conn.execute(
            """
            INSERT INTO demo_mistakes (
                match_id, round_num, tick, player_name, side, callout,
                mistake_type, severity, description_pt
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                match_id,
                m["round_num"],
                m["tick"],
                m["player_name"],
                m["side"],
                m["callout"],
                m["mistake_type"],
                m["severity"],
                m["description_pt"],
            ),
        )

    xy_count = 0
    for k in demo.kills:
        if (not target_player_name or k.attacker_name.lower() == target_player_name.lower()) and (
            k.attacker_x != 0.0 or k.attacker_y != 0.0
        ):
            rx, ry = world_xy_to_radar_pct(demo.map_slug, k.attacker_x, k.attacker_y)
            cname = nearest_callout(rx, ry, callout_coords)
            conn.execute(
                """
                INSERT INTO demo_events_xy (
                    match_id, round_num, tick, event_type, player_name, side,
                    weapon, callout, radar_x, radar_y, is_headshot, round_t_sec, world_z, yaw
                )
                VALUES (?, ?, ?, 'KILL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (match_id, k.round_num, k.tick, k.attacker_name, k.attacker_team, k.weapon, cname, rx, ry, int(k.headshot), k.round_t_sec, k.attacker_z, k.attacker_yaw),
            )
            xy_count += 1

        if (not target_player_name or k.victim_name.lower() == target_player_name.lower()) and (
            k.victim_x != 0.0 or k.victim_y != 0.0
        ):
            rx, ry = world_xy_to_radar_pct(demo.map_slug, k.victim_x, k.victim_y)
            cname = nearest_callout(rx, ry, callout_coords)
            conn.execute(
                """
                INSERT INTO demo_events_xy (
                    match_id, round_num, tick, event_type, player_name, side,
                    weapon, callout, radar_x, radar_y, is_headshot, round_t_sec, world_z, yaw
                )
                VALUES (?, ?, ?, 'DEATH', ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (match_id, k.round_num, k.tick, k.victim_name, k.victim_team, k.weapon, cname, rx, ry, k.round_t_sec, k.victim_z, k.victim_yaw),
            )
            xy_count += 1

    valid_nade_types = {"SMOKE", "MOLOTOV", "FLASH", "HE"}
    for g in demo.grenades:
        ev_type = (g.grenade_type or "").upper()
        if ev_type not in valid_nade_types:
            continue
        if (not target_player_name or g.thrower_name.lower() == target_player_name.lower()) and (
            g.x != 0.0 or g.y != 0.0
        ):
            rx, ry = world_xy_to_radar_pct(demo.map_slug, g.x, g.y)
            cname = nearest_callout(rx, ry, callout_coords)
            conn.execute(
                """
                INSERT INTO demo_events_xy (
                    match_id, round_num, tick, event_type, player_name, side,
                    weapon, callout, radar_x, radar_y, is_headshot, round_t_sec, world_z
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (match_id, g.round_num, g.tick, ev_type, g.thrower_name, g.thrower_team, ev_type.lower(), cname, rx, ry, g.round_t_sec, g.z),
            )
            xy_count += 1

    return {"mistakes_count": len(mistakes), "xy_events_count": xy_count}
