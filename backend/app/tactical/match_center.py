from typing import Any


def build_gsi_match_center_snapshot(last_gsi: dict[str, Any] | None) -> dict[str, Any]:
    """Transforms the latest raw CS2 GSI payload into a clean Match Center view."""
    if not last_gsi:
        return {
            "live": False,
            "map_name": None,
            "phase": "idle",
            "score_ct": 0,
            "score_t": 0,
            "round_num": 0,
            "player": None,
        }
    map_info = last_gsi.get("map", {}) or {}
    round_info = last_gsi.get("round", {}) or {}
    player_info = last_gsi.get("player", {}) or {}
    state = player_info.get("state", {}) or {}
    return {
        "live": True,
        "map_name": map_info.get("name"),
        "phase": map_info.get("phase", "live"),
        "score_ct": (map_info.get("team_ct") or {}).get("score", 0),
        "score_t": (map_info.get("team_t") or {}).get("score", 0),
        "round_num": map_info.get("round", 0),
        "round_phase": round_info.get("phase", "live"),
        "bomb_state": round_info.get("bomb"),
        "player": {
            "name": player_info.get("name"),
            "team": player_info.get("team"),
            "hp": state.get("health", 100),
            "armor": state.get("armor", 0),
            "money": state.get("money", 0),
        },
    }
