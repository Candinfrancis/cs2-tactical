import json
from pathlib import Path

from app.config import BASE_DIR
from app.db import get_db, init_db


MAPS_DATA_DIR = BASE_DIR / "data" / "maps"
PRO_META_FILE = BASE_DIR / "data" / "pro_meta.json"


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
                INSERT INTO maps (slug, name, active_duty, radar_image_url, tactical_focus, meta_note)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    name = excluded.name,
                    active_duty = excluded.active_duty,
                    radar_image_url = excluded.radar_image_url,
                    tactical_focus = excluded.tactical_focus,
                    meta_note = excluded.meta_note
                """,
                (
                    m["slug"],
                    m["name"],
                    int(m.get("active_duty", True)),
                    m.get("radar_image_url", ""),
                    m.get("tactical_focus", ""),
                    m.get("meta_note", ""),
                ),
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
                        position_image_url = CASE WHEN excluded.position_image_url != '' THEN excluded.position_image_url ELSE lineups.position_image_url END,
                        aim_image_url = CASE WHEN excluded.aim_image_url != '' THEN excluded.aim_image_url ELSE lineups.aim_image_url END,
                        result_image_url = CASE WHEN excluded.result_image_url != '' THEN excluded.result_image_url ELSE lineups.result_image_url END,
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

        # Seed FACEIT Challenger / Pro Meta benchmarks
        pro_meta_seeded = 0
        if PRO_META_FILE.exists():
            pro_items = json.loads(PRO_META_FILE.read_text(encoding="utf-8"))
            for pm in pro_items:
                conn.execute(
                    """
                    INSERT INTO pro_meta_benchmarks (
                        map_slug, side, buy_tier, top_weapons, priority_smokes,
                        key_positions, avg_utility_dmg, avg_flash_assists,
                        win_rate_pct, sample_matches, source, notes_pt
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(map_slug, side, buy_tier) DO UPDATE SET
                        top_weapons = excluded.top_weapons,
                        priority_smokes = excluded.priority_smokes,
                        key_positions = excluded.key_positions,
                        avg_utility_dmg = excluded.avg_utility_dmg,
                        avg_flash_assists = excluded.avg_flash_assists,
                        win_rate_pct = excluded.win_rate_pct,
                        sample_matches = excluded.sample_matches,
                        notes_pt = excluded.notes_pt
                    WHERE pro_meta_benchmarks.source = 'faceit_challenger_meta'
                    """,
                    (
                        pm["map_slug"],
                        pm["side"],
                        pm["buy_tier"],
                        json.dumps(pm.get("top_weapons", []), ensure_ascii=False),
                        json.dumps(pm.get("priority_smokes", []), ensure_ascii=False),
                        json.dumps(pm.get("key_positions", []), ensure_ascii=False),
                        float(pm.get("avg_utility_dmg", 0.0)),
                        float(pm.get("avg_flash_assists", 0.0)),
                        float(pm.get("win_rate_pct", 50.0)),
                        int(pm.get("sample_matches", 0)),
                        pm.get("source", "faceit_challenger_meta"),
                        pm.get("notes_pt", ""),
                    ),
                )
                pro_meta_seeded += 1

    return {
        "maps": maps_seeded,
        "callouts": callouts_seeded,
        "lineups": lineups_seeded,
        "pro_meta": pro_meta_seeded,
    }


if __name__ == "__main__":
    summary = seed_database()
    print(f"Seed complete: {summary}")
