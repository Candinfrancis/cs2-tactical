from contextlib import contextmanager
import gzip
import json
import shutil
import tempfile
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from app.config import BASE_DIR


DEMOS_DIR = BASE_DIR / "data" / "demos"

WEAPON_NORMALIZE: dict[str, str] = {
    "AK47": "AK-47",
    "M4A1_SILENCER": "M4A1-S",
    "M4A1": "M4A4",
    "AWP": "AWP",
    "GALILAR": "Galil AR",
    "FAMAS": "FAMAS",
    "MP9": "MP9",
    "MAC10": "MAC-10",
    "DEAGLE": "Desert Eagle",
    "USP_SILENCER": "USP-S",
    "GLOCK": "Glock-18",
    "P250": "P250",
    "FIVESEVEN": "Five-SeveN",
    "TEC9": "Tec-9",
}


def _clean_weapon_name(raw: str) -> str:
    key = raw.upper().replace("WEAPON_", "").strip()
    return WEAPON_NORMALIZE.get(key, key)


def list_local_demos() -> list[dict[str, Any]]:
    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    pro_dir = DEMOS_DIR / "pro"
    pro_dir.mkdir(parents=True, exist_ok=True)
    demos = []
    for folder, demo_type in ((DEMOS_DIR, "mine"), (pro_dir, "pro")):
        seen: set[Path] = set()
        for pattern in ("*.dem", "*.dem.gz", "*.dem.zst", "*.zst"):
            for p in sorted(folder.glob(pattern)):
                if p in seen:
                    continue
                seen.add(p)
                demos.append(
                    {
                        "filename": p.name,
                        "demo_type": demo_type,
                        "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                        "path": str(p),
                    }
                )
    return demos


def _ensure_decompressed(path: Path, target_dir: Path | None = None) -> Path:
    suffix = path.suffix.lower()
    if suffix == ".gz":
        base = path.with_suffix("")  # foo.dem.gz -> foo.dem
        if base.suffix.lower() != ".dem":
            base = base.with_suffix(".dem")
        target = (target_dir / base.name) if target_dir else base
        if not target.exists():
            with gzip.open(path, "rb") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        return target
    if suffix == ".zst":
        base = path.with_suffix("")  # foo.dem.zst -> foo.dem
        if base.suffix.lower() != ".dem":
            base = base.with_suffix(".dem")
        target = (target_dir / base.name) if target_dir else base
        if not target.exists():
            from compression import zstd  # Python 3.14+ stdlib

            with zstd.open(path, "rb") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        return target
    return path


@contextmanager
def decompressed_demo_context(path: Path) -> Iterator[Path]:
    """Decompresses .gz/.zst demos into a temporary directory and cleans up automatically after parsing."""
    if path.suffix.lower() in (".gz", ".zst"):
        with tempfile.TemporaryDirectory(prefix="cs2_dem_") as tmp_dir:
            yield _ensure_decompressed(path, target_dir=Path(tmp_dir))
    else:
        yield path


def parse_demo_file(
    conn: sqlite3.Connection,
    filename: str,
    target_player_name: str | None = None,
    mode: str = "player_profile",
) -> dict[str, Any]:
    """
    Parses a local CS2/FACEIT/HLTV `.dem` or `.dem.gz` file using `demoparser2` (Rust-backed):
      - `player_profile`: extracts your weapon kills/deaths/HS% and utility count -> `player_weapon_stats`, `matches`, `utility_efficiency`.
      - `pro_benchmark`: extracts top weapons, utility volume (smokes/molotovs/flashes), and top performers -> updates `pro_meta_benchmarks`.
    """
    fname = Path(filename).name
    if mode == "pro_benchmark":
        raw_path = (DEMOS_DIR / "pro" / fname).resolve()
        if not raw_path.exists():
            raw_path = (DEMOS_DIR / fname).resolve()
    else:
        raw_path = (DEMOS_DIR / fname).resolve()
        if not raw_path.exists():
            raw_path = (DEMOS_DIR / "pro" / fname).resolve()
    if not raw_path.exists():
        return {
            "status": "not_found",
            "message_pt": f"Ficheiro '{filename}' não encontrado em data/demos/.",
        }

    try:
        from demoparser2 import DemoParser  # type: ignore[import-not-found]
    except ImportError:
        return {
            "status": "missing_dependency",
            "message_pt": (
                "A biblioteca `demoparser2` não está instalada no virtualenv. "
                "Instala com `backend\\.venv\\Scripts\\pip.exe install demoparser2`."
            ),
        }

    with decompressed_demo_context(raw_path) as demo_path:
        result = _parse_decompressed_demo(
            conn=conn,
            raw_path=raw_path,
            demo_path=demo_path,
            target_player_name=target_player_name,
            mode=mode,
            DemoParser=DemoParser,
        )
    if result.get("status") == "parsed":
        from app.services.demo_storage import apply_storage_policy

        result["storage_policy"] = apply_storage_policy(raw_path)
    return result


def _parse_decompressed_demo(
    *,
    conn: sqlite3.Connection,
    raw_path: Path,
    demo_path: Path,
    target_player_name: str | None,
    mode: str,
    DemoParser: Any,
) -> dict[str, Any]:
    parser = DemoParser(str(demo_path))
    header = parser.parse_header()
    raw_map = str(header.get("map_name", "unknown")).lower()
    map_slug = raw_map[3:] if raw_map.startswith("de_") else raw_map

    deaths_df = parser.parse_event("player_death", player=["X", "Y", "team_name"])
    smokes_df = parser.parse_event("smokegrenade_detonate")
    flashes_df = parser.parse_event("flashbang_detonate")
    inferno_df = parser.parse_event("inferno_startburn")

    weapon_kills: dict[str, int] = {}
    weapon_hs: dict[str, int] = {}
    weapon_deaths: dict[str, int] = {}
    player_kills: dict[str, int] = {}

    if deaths_df is not None and not deaths_df.empty:
        for _, row in deaths_df.iterrows():
            attacker = str(row.get("attacker_name", "") or "")
            victim = str(row.get("user_name", "") or "")
            weapon = _clean_weapon_name(str(row.get("weapon", "") or ""))
            is_hs = bool(row.get("headshot", False))

            if attacker:
                player_kills[attacker] = player_kills.get(attacker, 0) + 1

            if mode == "player_profile" and target_player_name:
                if attacker.lower() == target_player_name.lower() and weapon:
                    weapon_kills[weapon] = weapon_kills.get(weapon, 0) + 1
                    if is_hs:
                        weapon_hs[weapon] = weapon_hs.get(weapon, 0) + 1
                if victim.lower() == target_player_name.lower() and weapon:
                    weapon_deaths[weapon] = weapon_deaths.get(weapon, 0) + 1
            else:
                if weapon:
                    weapon_kills[weapon] = weapon_kills.get(weapon, 0) + 1
                    if is_hs:
                        weapon_hs[weapon] = weapon_hs.get(weapon, 0) + 1

    smokes_count = len(smokes_df) if smokes_df is not None else 0
    flashes_count = len(flashes_df) if flashes_df is not None else 0
    molos_count = len(inferno_df) if inferno_df is not None else 0
    top_performers = sorted(player_kills.items(), key=lambda x: x[1], reverse=True)[:5]
    persisted_match_id: int | None = None

    if mode == "player_profile":
        from app.analytics.mistake_detector import persist_demo_mistakes_and_xy
        from app.analytics.normalizer import extract_normalized_demo
        from app.analytics.persistence import persist_normalized_demo
        from app.analytics.weapon_stats import upsert_demo_weapon_stats

        norm_demo = extract_normalized_demo(demo_path)
        match_id = persist_normalized_demo(
            conn,
            norm_demo,
            target_player_name=target_player_name,
            source="local_demo",
            demo_type="mine",
            analyzed_player=target_player_name,
        )
        persisted_match_id = match_id
        upsert_demo_weapon_stats(conn, norm_demo, player_name=target_player_name)
        persist_demo_mistakes_and_xy(conn, match_id, norm_demo, target_player_name=None)
        try:
            from app.analytics.round_economy import persist_round_economy

            persist_round_economy(conn, match_id, norm_demo)
        except Exception:
            pass
        try:
            from app.analytics.round_replay import extract_round_frames_from_demo, persist_round_frames
            from app.analytics.team_spacing import compute_and_persist_team_spacing

            frames = extract_round_frames_from_demo(demo_path, norm_demo.map_slug)
            persist_round_frames(conn, match_id, frames)
            compute_and_persist_team_spacing(conn, match_id)
        except Exception:
            pass
        try:
            from app.analytics.aim_mechanics import extract_aim_mechanics_from_demo, persist_aim_mechanics

            mech = extract_aim_mechanics_from_demo(demo_path)
            if mech:
                persist_aim_mechanics(conn, match_id, mech)
        except Exception:
            pass

        # Also update utility_efficiency for the map
        conn.execute(
            """
            INSERT INTO utility_efficiency (
                map_slug, bought_count, thrown_count, wasted_on_death_count, flash_assists
            )
            VALUES (?, ?, ?, 0, ?)
            ON CONFLICT(map_slug) DO UPDATE SET
                bought_count = utility_efficiency.bought_count + excluded.bought_count,
                thrown_count = utility_efficiency.thrown_count + excluded.thrown_count,
                flash_assists = utility_efficiency.flash_assists + excluded.flash_assists,
                updated_at = datetime('now')
            """,
            (
                map_slug,
                smokes_count + molos_count + flashes_count,
                smokes_count + molos_count + flashes_count,
                sum(1 for k in norm_demo.kills if k.assisted_flash),
            ),
        )
    else:
        # Pro / Top Performer Benchmark Mode -> update pro_benchmarks_v2 & pro_meta_benchmarks
        from app.analytics.mistake_detector import persist_demo_mistakes_and_xy
        from app.analytics.normalizer import extract_normalized_demo
        from app.analytics.persistence import persist_normalized_demo
        from app.analytics.pro_benchmarks import aggregate_pro_demo_to_benchmarks

        norm_demo = extract_normalized_demo(demo_path)
        norm_demo.match_id = f"pro:{norm_demo.match_id}"
        pro_match_id = persist_normalized_demo(
            conn,
            norm_demo,
            target_player_name=target_player_name,
            source="pro_demo_parsed",
            demo_type="pro",
            analyzed_player=target_player_name,
        )
        persisted_match_id = pro_match_id
        persist_demo_mistakes_and_xy(conn, pro_match_id, norm_demo, target_player_name=None)
        aggregate_pro_demo_to_benchmarks(conn, norm_demo)
        try:
            from app.analytics.round_economy import aggregate_pro_economy_patterns, persist_round_economy

            persist_round_economy(conn, pro_match_id, norm_demo)
            aggregate_pro_economy_patterns(conn, norm_demo)
        except Exception:
            pass
        try:
            from app.analytics.pro_utilities import extract_pro_utilities_from_demo

            extract_pro_utilities_from_demo(conn, demo_path)
        except Exception:
            pass
        try:
            from app.analytics.pro_positions import aggregate_pro_positions_from_demo

            aggregate_pro_positions_from_demo(conn, demo_path, map_slug)
        except Exception:
            pass

        top_w = [w for w, _ in sorted(weapon_kills.items(), key=lambda x: x[1], reverse=True)[:4]]
        top_names = ", ".join(f"{name} ({k}K)" for name, k in top_performers[:3])
        note = (
            f"Demo Pro analisada ({demo_path.name}): {smokes_count} smokes, {molos_count} molotovs, "
            f"{flashes_count} flashes. Top performers: {top_names}."
        )
        for side in ("CT", "TR"):
            existing = conn.execute(
                "SELECT id, sample_matches FROM pro_meta_benchmarks WHERE map_slug = ? AND side = ? AND buy_tier = 'FULL_BUY'",
                (map_slug, side),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE pro_meta_benchmarks
                    SET top_weapons = ?, sample_matches = sample_matches + 1,
                        source = 'pro_demo_parsed', notes_pt = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (json.dumps(top_w, ensure_ascii=False), note, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO pro_meta_benchmarks (
                        map_slug, side, buy_tier, top_weapons, priority_smokes, key_positions,
                        avg_utility_dmg, avg_flash_assists, win_rate_pct, sample_matches, source, notes_pt
                    )
                    VALUES (?, ?, 'FULL_BUY', ?, '[]', '[]', 30.0, 4.0, 50.0, 1, 'pro_demo_parsed', ?)
                    """,
                    (map_slug, side, json.dumps(top_w, ensure_ascii=False), note),
                )

    return {
        "status": "parsed",
        "match_id": persisted_match_id,
        "map_slug": map_slug,
        "mode": mode,
        "weapons_extracted": len(weapon_kills),
        "smokes_detected": smokes_count,
        "molotovs_detected": molos_count,
        "flashes_detected": flashes_count,
        "top_performers": [{"name": n, "kills": k} for n, k in top_performers],
        "message_pt": (
            f"Demo '{demo_path.name}' ({map_slug.upper()}) analisada em modo "
            f"{'Pro/Top Meta' if mode == 'pro_benchmark' else 'Perfil Pessoal'}: "
            f"{smokes_count} smokes, {molos_count} molotovs, {flashes_count} flashes e {len(weapon_kills)} armas."
        ),
    }
