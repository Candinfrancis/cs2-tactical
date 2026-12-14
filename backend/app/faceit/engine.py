import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


FACEIT_LEVEL_THRESHOLDS = [
    (10, 2001), (9, 1751), (8, 1531), (7, 1351), (6, 1201),
    (5, 1051), (4, 901), (3, 751), (2, 501), (1, 0),
]

BENCHMARKS = {
    "level_5": {"kd": 1.00, "adr": 72.0, "hs_pct": 42.0},
    "level_8": {"kd": 1.12, "adr": 80.0, "hs_pct": 48.0},
    "level_10": {"kd": 1.22, "adr": 88.0, "hs_pct": 53.0},
}


def elo_to_level(elo: int) -> int:
    for lvl, threshold in FACEIT_LEVEL_THRESHOLDS:
        if elo >= threshold:
            return lvl
    return 1


def fetch_faceit_player_profile(nickname: str, timeout_sec: float = 6.0) -> dict[str, Any]:
    """Fetches FACEIT player profile via Data API v4 when FACEIT_API_KEY is set, else graceful fallback."""
    api_key = os.getenv("FACEIT_API_KEY", "").strip()
    if api_key:
        url = f"https://open.faceit.com/data/v4/players?nickname={quote(nickname)}"
        req = Request(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
        )
        try:
            with urlopen(req, timeout=timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cs2 = (data.get("games") or {}).get("cs2") or (data.get("games") or {}).get("csgo") or {}
            return {
                "player_id": data.get("player_id"),
                "nickname": data.get("nickname", nickname),
                "country": data.get("country", ""),
                "avatar": data.get("avatar", ""),
                "api_configured": True,
                "skill_level": int(cs2.get("skill_level", 1)),
                "faceit_elo": int(cs2.get("faceit_elo", 1000)),
                "region": cs2.get("region", "EU"),
                "source": "faceit_api_v4",
            }
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            return {
                "nickname": nickname,
                "api_configured": True,
                "skill_level": 7,
                "faceit_elo": 1450,
                "region": "EU",
                "source": "local_fallback",
                "error": str(exc),
            }

    return {
        "nickname": nickname,
        "api_configured": False,
        "skill_level": 7,
        "faceit_elo": 1450,
        "region": "EU",
        "source": "local_fallback",
    }


def compute_elo_progress(elo_history: list[int]) -> dict[str, Any]:
    """Tracks ELO trend, current level, and points to next level."""
    if not elo_history:
        return {"current_elo": 1000, "level": 4, "elo_delta": 0, "points_to_next_level": 51}
    current = elo_history[-1]
    delta = current - elo_history[0]
    lvl = elo_to_level(current)
    next_threshold = next((t for l, t in FACEIT_LEVEL_THRESHOLDS if l == lvl + 1), None)
    return {
        "current_elo": current,
        "level": lvl,
        "elo_delta": delta,
        "points_to_next_level": max(0, next_threshold - current) if next_threshold else 0,
        "matches_tracked": len(elo_history),
    }


def analyze_opponent_roster(players: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarizes enemy stack average ELO, star threat, and weakest link."""
    if not players:
        return {"avg_elo": 0, "star_player": None, "weakest_link": None, "players": []}
    sorted_p = sorted(players, key=lambda p: (p.get("elo", 1000), p.get("kd", 1.0)), reverse=True)
    avg_elo = round(sum(int(p.get("elo", 1000)) for p in players) / len(players), 1)
    return {
        "avg_elo": avg_elo,
        "avg_level": elo_to_level(int(avg_elo)),
        "star_player": sorted_p[0],
        "weakest_link": sorted_p[-1],
        "players": sorted_p,
    }


def recommend_map_veto(
    our_winrates: dict[str, float],
    enemy_winrates: dict[str, float],
    map_pool: list[str] | None = None,
) -> dict[str, Any]:
    """Recommends bans (enemy best - our worst) and picks (our best - enemy worst)."""
    pool = map_pool or ["anubis", "ancient", "dust2", "inferno", "mirage", "nuke", "overpass"]
    scored = []
    for m in pool:
        ours = float(our_winrates.get(m, 50.0))
        theirs = float(enemy_winrates.get(m, 50.0))
        scored.append({"map": m, "our_wr": ours, "enemy_wr": theirs, "edge": round(ours - theirs, 1)})
    scored.sort(key=lambda x: x["edge"], reverse=True)
    return {
        "recommended_picks": scored[:2],
        "recommended_bans": list(reversed(scored[-2:])),
        "full_ranking": scored,
    }


def compare_against_benchmarks(kd: float, adr: float, hs_pct: float, target: str = "level_10") -> dict[str, Any]:
    """Compares player stats against competitive FACEIT tier benchmarks."""
    ref = BENCHMARKS.get(target, BENCHMARKS["level_10"])
    return {
        "target_tier": target,
        "benchmark": ref,
        "player": {"kd": kd, "adr": adr, "hs_pct": hs_pct},
        "deltas": {
            "kd": round(kd - ref["kd"], 2),
            "adr": round(adr - ref["adr"], 1),
            "hs_pct": round(hs_pct - ref["hs_pct"], 1),
        },
    }
