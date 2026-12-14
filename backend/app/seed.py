import json
from pathlib import Path

from app.config import BASE_DIR
from app.db import get_db, init_db


MAPS_DATA_DIR = BASE_DIR / "data" / "maps"


def seed_database(db_path: Path | None = None) -> dict[str, int]:
    """Idempotently seed competitive maps, callouts (EN/PT), and lineups from data/maps/*.json."""
    init_db(db_path)

    maps_seeded = 0
    callouts_seeded = 0
    lineups_seeded = 0

    registry_file = MAPS_DATA_DIR / "maps_registry.json"
    if not registry_file.exists():
        raise FileNotFoundError(f"Maps registry not found at {registry_file}")

    registry = json.loads(registry_file.read_text(encoding="utf-8"))

    with get_db(db_path) as conn:
        for m in registry:
            conn.execute(
                """
                INSERT INTO maps (slug, name, active_duty, radar_image_url)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    name = excluded.name,
                    active_duty = excluded.active_duty,
                    radar_image_url = excluded.radar_image_url
                """,
                (m["slug"], m["name"], int(m.get("active_duty", True)), m.get("radar_image_url", "")),
            )
            maps_seeded += 1

        # Load per-map seed files (e.g., mirage.json, inferno.json)
        for seed_file in sorted(MAPS_DATA_DIR.glob("*.json")):
            if seed_file.name == "maps_registry.json":
                continue

            data = json.loads(seed_file.read_text(encoding="utf-8"))
            map_slug = data["map_slug"]
            row = conn.execute("SELECT id FROM maps WHERE slug = ?", (map_slug,)).fetchone()
            if not row:
                continue
            map_id = row["id"]

            for c in data.get("callouts", []):
                conn.execute(
                    """
                    INSERT INTO callouts (
                        map_id, name_en, aliases_en, name_pt, description_pt,
                        radar_x, radar_y, side_relevance, tip_pt
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(map_id, name_en) DO UPDATE SET
                        aliases_en = excluded.aliases_en,
                        name_pt = excluded.name_pt,
                        description_pt = excluded.description_pt,
                        radar_x = excluded.radar_x,
                        radar_y = excluded.radar_y,
                        side_relevance = excluded.side_relevance,
                        tip_pt = excluded.tip_pt
                    """,
                    (
                        map_id,
                        c["name_en"],
                        json.dumps(c.get("aliases_en", []), ensure_ascii=False),
                        c["name_pt"],
                        c.get("description_pt", ""),
                        float(c["radar_x"]),
                        float(c["radar_y"]),
                        c.get("side_relevance", "BOTH"),
                        c.get("tip_pt", ""),
                    ),
                )
                callouts_seeded += 1

            for lu in data.get("lineups", []):
                conn.execute(
                    """
                    INSERT INTO lineups (
                        map_id, title, side, utility_type, from_callout, to_callout,
                        throw_type, difficulty, instructions_pt,
                        position_image_url, aim_image_url, result_image_url, video_url, tags
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(map_id, title) DO UPDATE SET
                        side = excluded.side,
                        utility_type = excluded.utility_type,
                        from_callout = excluded.from_callout,
                        to_callout = excluded.to_callout,
                        throw_type = excluded.throw_type,
                        difficulty = excluded.difficulty,
                        instructions_pt = excluded.instructions_pt,
                        tags = excluded.tags
                    """,
                    (
                        map_id,
                        lu["title"],
                        lu["side"],
                        lu["utility_type"],
                        lu["from_callout"],
                        lu["to_callout"],
                        lu.get("throw_type", "JUMPTHROW"),
                        lu.get("difficulty", "EASY"),
                        lu["instructions_pt"],
                        lu.get("position_image_url", ""),
                        lu.get("aim_image_url", ""),
                        lu.get("result_image_url", ""),
                        lu.get("video_url", ""),
                        json.dumps(lu.get("tags", []), ensure_ascii=False),
                    ),
                )
                lineups_seeded += 1

    return {
        "maps": maps_seeded,
        "callouts": callouts_seeded,
        "lineups": lineups_seeded,
    }


if __name__ == "__main__":
    summary = seed_database()
    print(f"Seed complete: {summary}")
