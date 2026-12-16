from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from app.services.demo_parser import _clean_weapon_name, _ensure_decompressed


def normalize_side(raw: Any) -> str:
    val = str(raw or "").upper().strip()
    if val in ("CT", "COUNTERTERRORIST", "COUNTER-TERRORIST", "3"):
        return "CT"
    if val in ("T", "TR", "TERRORIST", "2"):
        return "TR"
    return "UNKNOWN"


def _to_int(val: Any, default: int = 0) -> int:
    try:
        if val is None or val != val:  # NaN check
            return default
        return int(val)
    except (TypeError, ValueError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val != val:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_opt_float(val: Any) -> float | None:
    if val is None or val != val:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if val is None or val != val:
        return False
    if isinstance(val, (int, float)):
        return val != 0
    return str(val).strip().lower() in ("true", "1", "yes")


@dataclass
class NormalizedPlayer:
    steamid: str
    name: str
    team: str = "UNKNOWN"


@dataclass
class NormalizedKill:
    tick: int
    round_num: int
    attacker_steamid: str
    attacker_name: str
    attacker_team: str
    victim_steamid: str
    victim_name: str
    victim_team: str
    weapon: str
    headshot: bool = False
    assisted_flash: bool = False
    assister_name: str = ""
    thru_smoke: bool = False
    attacker_x: float = 0.0
    attacker_y: float = 0.0
    victim_x: float = 0.0
    victim_y: float = 0.0
    attacker_z: float | None = None
    victim_z: float | None = None
    attacker_yaw: float | None = None
    victim_yaw: float | None = None
    round_t_sec: float | None = None


@dataclass
class NormalizedDamage:
    tick: int
    round_num: int
    attacker_steamid: str
    attacker_name: str
    victim_steamid: str
    weapon: str
    dmg_health: int


@dataclass
class NormalizedGrenade:
    tick: int
    round_num: int
    thrower_steamid: str
    thrower_name: str
    thrower_team: str
    grenade_type: str  # SMOKE | MOLOTOV | FLASH | HE
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    round_t_sec: float | None = None


@dataclass
class NormalizedRound:
    round_num: int
    winner_side: str = "UNKNOWN"
    reason: str = ""
    bomb_planted: bool = False
    bomb_defused: bool = False
    ct_score: int = 0
    t_score: int = 0


@dataclass
class NormalizedBlind:
    tick: int
    round_num: int
    attacker_steamid: str
    attacker_name: str
    attacker_team: str
    victim_steamid: str
    victim_name: str
    victim_team: str
    blind_duration: float
    is_team_flash: bool = False


@dataclass
class NormalizedPurchase:
    tick: int
    round_num: int
    player_steamid: str
    player_name: str
    item_name: str


@dataclass
class NormalizedShot:
    tick: int
    round_num: int
    player_steamid: str
    player_name: str
    weapon: str


NON_FIREARM_WEAPONS = {
    "knife",
    "knife_t",
    "bayonet",
    "hegrenade",
    "flashbang",
    "smokegrenade",
    "molotov",
    "incgrenade",
    "inferno",
    "decoy",
    "c4",
    "planted_c4",
    "taser",
}


@dataclass
class NormalizedDemo:
    match_id: str
    map_slug: str
    demo_path: str = ""
    tickrate: int = 64
    played_at: str | None = None
    players: list[NormalizedPlayer] = field(default_factory=list)
    rounds: list[NormalizedRound] = field(default_factory=list)
    kills: list[NormalizedKill] = field(default_factory=list)
    damages: list[NormalizedDamage] = field(default_factory=list)
    grenades: list[NormalizedGrenade] = field(default_factory=list)
    blinds: list[NormalizedBlind] = field(default_factory=list)
    purchases: list[NormalizedPurchase] = field(default_factory=list)
    shots: list[NormalizedShot] = field(default_factory=list)


def _iter_rows(source: Any) -> Iterable[dict[str, Any]]:
    if source is None:
        return []
    if hasattr(source, "to_dict"):
        return source.to_dict(orient="records")  # type: ignore[no-any-return]
    return list(source)


def normalize_raw_events(
    match_id: str,
    map_slug: str,
    raw_kills: Any = None,
    raw_damages: Any = None,
    raw_rounds: Any = None,
    raw_grenades: Any = None,
    raw_players: Any = None,
    raw_blinds: Any = None,
    raw_purchases: Any = None,
    raw_shots: Any = None,
    raw_freeze_ends: Any = None,
    demo_path: str = "",
    tickrate: int = 64,
    played_at: str | None = None,
) -> NormalizedDemo:
    """Converts raw demoparser2 DataFrames or dicts into a clean, deterministic NormalizedDemo."""
    clean_map = map_slug.lower().strip()
    if clean_map.startswith("de_"):
        clean_map = clean_map[3:]

    players_by_id: dict[str, NormalizedPlayer] = {}
    for row in _iter_rows(raw_players):
        sid = str(row.get("steamid") or row.get("user_steamid") or row.get("name") or "").strip()
        name = str(row.get("name") or row.get("user_name") or sid).strip()
        if not sid:
            continue
        players_by_id[sid] = NormalizedPlayer(
            steamid=sid,
            name=name,
            team=normalize_side(row.get("team_name") or row.get("team") or row.get("team_number")),
        )

    freeze_end_by_round: dict[int, int] = {}
    for row in _iter_rows(raw_freeze_ends):
        t_tick = _to_int(row.get("tick"))
        if t_tick <= 0:
            continue
        rnum = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        rnum = max(1, rnum)
        # Keep the latest freeze_end tick for that round
        if rnum not in freeze_end_by_round or t_tick > freeze_end_by_round[rnum]:
            freeze_end_by_round[rnum] = t_tick

    def _calc_round_t(rnum: int, tick_val: int) -> float | None:
        fe = freeze_end_by_round.get(rnum)
        if fe is None or tickrate <= 0:
            return None
        return round(max(0.0, (tick_val - fe) / float(tickrate)), 2)

    kills: list[NormalizedKill] = []
    for row in _iter_rows(raw_kills):
        att_sid = str(row.get("attacker_steamid") or row.get("attacker_name") or "").strip()
        att_name = str(row.get("attacker_name") or att_sid).strip()
        vic_sid = str(row.get("user_steamid") or row.get("victim_steamid") or row.get("user_name") or "").strip()
        vic_name = str(row.get("user_name") or row.get("victim_name") or vic_sid).strip()
        att_team = normalize_side(row.get("attacker_team_name") or row.get("attacker_team"))
        vic_team = normalize_side(row.get("user_team_name") or row.get("victim_team"))
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        rnum_clean = max(1, round_num)
        k_tick = _to_int(row.get("tick"))
        kills.append(
            NormalizedKill(
                tick=k_tick,
                round_num=rnum_clean,
                attacker_steamid=att_sid,
                attacker_name=att_name,
                attacker_team=att_team,
                victim_steamid=vic_sid,
                victim_name=vic_name,
                victim_team=vic_team,
                weapon=_clean_weapon_name(str(row.get("weapon") or "")),
                headshot=_to_bool(row.get("headshot")),
                assisted_flash=_to_bool(row.get("assistedflash") or row.get("assisted_flash")),
                assister_name=str(row.get("assister_name") or "").strip(),
                thru_smoke=_to_bool(row.get("thrusmoke") or row.get("thru_smoke")),
                attacker_x=_to_float(row.get("attacker_X") or row.get("attacker_x")),
                attacker_y=_to_float(row.get("attacker_Y") or row.get("attacker_y")),
                victim_x=_to_float(row.get("user_X") or row.get("victim_x")),
                victim_y=_to_float(row.get("user_Y") or row.get("victim_y")),
                attacker_z=_to_opt_float(row.get("attacker_Z")),
                victim_z=_to_opt_float(row.get("user_Z")),
                attacker_yaw=_to_opt_float(row.get("attacker_yaw")),
                victim_yaw=_to_opt_float(row.get("user_yaw")),
                round_t_sec=_calc_round_t(rnum_clean, k_tick),
            )
        )
        if att_sid and att_sid not in players_by_id:
            players_by_id[att_sid] = NormalizedPlayer(steamid=att_sid, name=att_name, team=att_team)
        if vic_sid and vic_sid not in players_by_id:
            players_by_id[vic_sid] = NormalizedPlayer(steamid=vic_sid, name=vic_name, team=vic_team)

    kills.sort(key=lambda k: (k.round_num, k.tick))

    damages: list[NormalizedDamage] = []
    for row in _iter_rows(raw_damages):
        dmg = _to_int(row.get("dmg_health") or row.get("damage"))
        if dmg <= 0:
            continue
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        damages.append(
            NormalizedDamage(
                tick=_to_int(row.get("tick")),
                round_num=max(1, round_num),
                attacker_steamid=str(row.get("attacker_steamid") or row.get("attacker_name") or "").strip(),
                attacker_name=str(row.get("attacker_name") or "").strip(),
                victim_steamid=str(row.get("user_steamid") or row.get("victim_steamid") or "").strip(),
                weapon=_clean_weapon_name(str(row.get("weapon") or "")),
                dmg_health=min(dmg, 100),
            )
        )
    damages.sort(key=lambda d: (d.round_num, d.tick))

    grenades: list[NormalizedGrenade] = []
    for row in _iter_rows(raw_grenades):
        gtype = str(row.get("grenade_type") or "SMOKE").upper().strip()
        if gtype not in ("SMOKE", "MOLOTOV", "FLASH", "HE"):
            gtype = "SMOKE"
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        rnum_clean = max(1, round_num)
        g_tick = _to_int(row.get("tick"))
        grenades.append(
            NormalizedGrenade(
                tick=g_tick,
                round_num=rnum_clean,
                thrower_steamid=str(row.get("user_steamid") or row.get("thrower_steamid") or "").strip(),
                thrower_name=str(row.get("user_name") or row.get("thrower_name") or "").strip(),
                thrower_team=normalize_side(row.get("user_team_name") or row.get("thrower_team")),
                grenade_type=gtype,
                x=_to_float(row.get("x") or row.get("X")),
                y=_to_float(row.get("y") or row.get("Y")),
                z=_to_float(row.get("z") or row.get("Z")),
                round_t_sec=_calc_round_t(rnum_clean, g_tick),
            )
        )
    grenades.sort(key=lambda g: (g.round_num, g.tick))

    rounds: list[NormalizedRound] = []
    ct_score = 0
    t_score = 0
    for idx, row in enumerate(_iter_rows(raw_rounds), start=1):
        rnum = _to_int(row.get("round_num"), idx)
        winner = normalize_side(row.get("winner") or row.get("winner_side"))
        if winner == "CT":
            ct_score += 1
        elif winner == "TR":
            t_score += 1
        rounds.append(
            NormalizedRound(
                round_num=rnum,
                winner_side=winner,
                reason=str(row.get("reason") or "").strip(),
                bomb_planted=_to_bool(row.get("bomb_planted")),
                bomb_defused=_to_bool(row.get("bomb_defused")),
                ct_score=_to_int(row.get("ct_score"), ct_score),
                t_score=_to_int(row.get("t_score"), t_score),
            )
        )
    rounds.sort(key=lambda r: r.round_num)

    blinds: list[NormalizedBlind] = []
    for row in _iter_rows(raw_blinds):
        dur = _to_float(row.get("blind_duration"))
        if dur <= 0.1:
            continue
        att_sid = str(row.get("attacker_steamid") or row.get("attacker_name") or "").strip()
        vic_sid = str(row.get("user_steamid") or row.get("victim_steamid") or row.get("user_name") or "").strip()
        att_team = normalize_side(row.get("attacker_team_name") or row.get("attacker_team"))
        vic_team = normalize_side(row.get("user_team_name") or row.get("victim_team"))
        is_tf = (att_team in ("CT", "TR")) and (att_team == vic_team) and (att_sid != vic_sid)
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        blinds.append(
            NormalizedBlind(
                tick=_to_int(row.get("tick")),
                round_num=max(1, round_num),
                attacker_steamid=att_sid,
                attacker_name=str(row.get("attacker_name") or att_sid).strip(),
                attacker_team=att_team,
                victim_steamid=vic_sid,
                victim_name=str(row.get("user_name") or row.get("victim_name") or vic_sid).strip(),
                victim_team=vic_team,
                blind_duration=round(dur, 2),
                is_team_flash=is_tf,
            )
        )
    blinds.sort(key=lambda b: (b.round_num, b.tick))

    purchases: list[NormalizedPurchase] = []
    for row in _iter_rows(raw_purchases):
        item = _clean_weapon_name(str(row.get("weapon") or row.get("item_name") or ""))
        if not item:
            continue
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        purchases.append(
            NormalizedPurchase(
                tick=_to_int(row.get("tick")),
                round_num=max(1, round_num),
                player_steamid=str(row.get("user_steamid") or row.get("player_steamid") or "").strip(),
                player_name=str(row.get("user_name") or row.get("player_name") or "").strip(),
                item_name=item,
            )
        )
    purchases.sort(key=lambda p: (p.round_num, p.tick))

    shots: list[NormalizedShot] = []
    for row in _iter_rows(raw_shots):
        raw_w = str(row.get("weapon") or "").lower().replace("weapon_", "").strip()
        if not raw_w or raw_w in NON_FIREARM_WEAPONS or "knife" in raw_w or "grenade" in raw_w:
            continue
        weapon = _clean_weapon_name(raw_w) or raw_w
        round_num = _to_int(row.get("round_num") or row.get("total_rounds_played"), 0) + (
            0 if "round_num" in row else 1
        )
        shots.append(
            NormalizedShot(
                tick=_to_int(row.get("tick")),
                round_num=max(1, round_num),
                player_steamid=str(row.get("user_steamid") or row.get("player_steamid") or "").strip(),
                player_name=str(row.get("user_name") or row.get("player_name") or "").strip(),
                weapon=weapon,
            )
        )
    shots.sort(key=lambda s: (s.round_num, s.tick))

    return NormalizedDemo(
        match_id=match_id,
        map_slug=clean_map,
        demo_path=demo_path,
        tickrate=tickrate,
        played_at=played_at,
        players=list(players_by_id.values()),
        rounds=rounds,
        kills=kills,
        damages=damages,
        grenades=grenades,
        blinds=blinds,
        purchases=purchases,
        shots=shots,
    )


def extract_normalized_demo(demo_file: Path, parser: Any | None = None) -> NormalizedDemo:
    """Single-pass extraction from a real `.dem` or `.dem.gz` file using demoparser2."""
    from demoparser2 import DemoParser  # type: ignore[import-not-found]

    decompressed = _ensure_decompressed(demo_file)
    if parser is None:
        parser = DemoParser(str(decompressed))
    header = parser.parse_header()
    raw_map = str(header.get("map_name", "unknown"))

    events = dict(
        parser.parse_events(
            [
                "player_death",
                "player_hurt",
                "round_end",
                "round_freeze_end",
                "smokegrenade_detonate",
                "flashbang_detonate",
                "hegrenade_detonate",
                "inferno_startburn",
                "player_blind",
                "item_purchase",
                "weapon_fire",
            ],
            player=["X", "Y", "Z", "yaw", "team_name"],
            other=["total_rounds_played"],
        )
    )

    grenade_rows: list[dict[str, Any]] = []
    event_to_gtype = [
        ("smokegrenade_detonate", "SMOKE"),
        ("inferno_startburn", "MOLOTOV"),
        ("flashbang_detonate", "FLASH"),
        ("hegrenade_detonate", "HE"),
    ]
    for ev_name, gtype in event_to_gtype:
        for row in _iter_rows(events.get(ev_name)):
            row_copy = dict(row)
            row_copy["grenade_type"] = gtype
            grenade_rows.append(row_copy)

    try:
        player_info = parser.parse_player_info()
    except Exception:
        player_info = None

    try:
        played_at_iso = datetime.fromtimestamp(
            demo_file.stat().st_mtime, tz=timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        played_at_iso = None

    return normalize_raw_events(
        match_id=f"local:{decompressed.name}",
        map_slug=raw_map,
        raw_kills=events.get("player_death"),
        raw_damages=events.get("player_hurt"),
        raw_rounds=events.get("round_end"),
        raw_grenades=grenade_rows,
        raw_players=player_info,
        raw_blinds=events.get("player_blind"),
        raw_purchases=events.get("item_purchase"),
        raw_shots=events.get("weapon_fire"),
        raw_freeze_ends=events.get("round_freeze_end"),
        demo_path=str(decompressed),
        played_at=played_at_iso,
    )
