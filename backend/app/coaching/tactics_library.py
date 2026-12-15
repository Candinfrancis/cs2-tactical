import json
from typing import Any

from app.config import BASE_DIR


TACTICS_FILE = BASE_DIR / "data" / "tactics" / "tactics_library.json"


def load_map_tactics(map_slug: str) -> list[dict[str, Any]]:
    """Loads curated tactical anchor plays (routes + smoke/flash/molotov coords) for a map."""
    if not TACTICS_FILE.exists():
        return []
    data = json.loads(TACTICS_FILE.read_text(encoding="utf-8"))
    return list(data.get(map_slug.lower(), []))


def find_best_tactic_anchor(
    map_slug: str,
    callout: str = "",
    hint_text: str = "",
) -> dict[str, Any] | None:
    """Selects the closest tactical anchor play matching callout or improvement text."""
    plays = load_map_tactics(map_slug)
    if not plays:
        plays = load_map_tactics("mirage")
    if not plays:
        return None

    needle = f"{callout} {hint_text}".lower()
    for play in plays:
        zone = str(play.get("zone", "")).lower()
        title = str(play.get("title_pt", "")).lower()
        if zone and (zone in needle or any(tok in needle for tok in zone.split())):
            return play
        if any(tok in title for tok in needle.split() if len(tok) >= 4):
            return play
    return plays[0]
