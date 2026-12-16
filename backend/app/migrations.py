import sqlite3
from typing import Callable


MigrationFn = Callable[[sqlite3.Connection], None]


def _has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == column for r in rows)


def _m001_initial_schema(conn: sqlite3.Connection) -> None:
    """Baseline schema ensured by SCHEMA_SQL; recorded for version tracking."""
    conn.execute("SELECT 1")


def _m002_performance_indexes(conn: sqlite3.Connection) -> None:
    """Adds query-critical composite indexes for lineups, matches, and weapon stats."""
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_lineups_from_to
            ON lineups(map_id, from_callout, to_callout);
        CREATE INDEX IF NOT EXISTS idx_matches_map_parsed
            ON matches(map_slug, parsed_at DESC);
        CREATE INDEX IF NOT EXISTS idx_weapon_stats_buys
            ON player_weapon_stats(buys_count DESC, kills DESC);
        """
    )


def _m003_match_metadata_and_jobs_table(conn: sqlite3.Connection) -> None:
    """Extends matches with metadata columns and adds background_jobs table."""
    if not _has_column(conn, "matches", "total_rounds"):
        conn.execute("ALTER TABLE matches ADD COLUMN total_rounds INTEGER NOT NULL DEFAULT 0")
    if not _has_column(conn, "matches", "source"):
        conn.execute("ALTER TABLE matches ADD COLUMN source TEXT NOT NULL DEFAULT 'local'")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS background_jobs (
            id TEXT PRIMARY KEY,
            job_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
            payload TEXT NOT NULL DEFAULT '{}',
            result TEXT NOT NULL DEFAULT '{}',
            error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            started_at TEXT,
            finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_background_jobs_status
            ON background_jobs(status, created_at DESC);
        """
    )


def _m004_match_history_tables(conn: sqlite3.Connection) -> None:
    """Adds normalized match_players and match_rounds tables for full match history analytics."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS match_players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            steamid TEXT NOT NULL,
            player_name TEXT NOT NULL,
            team TEXT NOT NULL DEFAULT 'UNKNOWN',
            kills INTEGER NOT NULL DEFAULT 0,
            deaths INTEGER NOT NULL DEFAULT 0,
            assists INTEGER NOT NULL DEFAULT 0,
            headshots INTEGER NOT NULL DEFAULT 0,
            damage INTEGER NOT NULL DEFAULT 0,
            adr REAL NOT NULL DEFAULT 0.0,
            hs_pct REAL NOT NULL DEFAULT 0.0,
            kd_ratio REAL NOT NULL DEFAULT 0.0,
            opening_kills INTEGER NOT NULL DEFAULT 0,
            opening_deaths INTEGER NOT NULL DEFAULT 0,
            trade_kills INTEGER NOT NULL DEFAULT 0,
            clutches_won INTEGER NOT NULL DEFAULT 0,
            clutches_attempted INTEGER NOT NULL DEFAULT 0,
            flash_assists INTEGER NOT NULL DEFAULT 0,
            utility_thrown INTEGER NOT NULL DEFAULT 0,
            UNIQUE(match_id, steamid),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_match_players_match_id ON match_players(match_id);
        CREATE INDEX IF NOT EXISTS idx_match_players_name ON match_players(player_name);

        CREATE TABLE IF NOT EXISTS match_rounds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            winner_side TEXT NOT NULL DEFAULT 'UNKNOWN',
            reason TEXT NOT NULL DEFAULT '',
            bomb_planted INTEGER NOT NULL DEFAULT 0,
            bomb_defused INTEGER NOT NULL DEFAULT 0,
            ct_score INTEGER NOT NULL DEFAULT 0,
            t_score INTEGER NOT NULL DEFAULT 0,
            opening_killer TEXT NOT NULL DEFAULT '',
            opening_victim TEXT NOT NULL DEFAULT '',
            UNIQUE(match_id, round_num),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_match_rounds_match_id ON match_rounds(match_id);
        """
    )


def _m005_tactical_setups_table(conn: sqlite3.Connection) -> None:
    """Adds persistent tactical_setups table for Tactical Setup Builder (TASK-21)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tactical_setups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_slug TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
            name TEXT NOT NULL,
            roles_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_tactical_setups_map_side
            ON tactical_setups(map_slug, side);
        """
    )
    count = conn.execute("SELECT COUNT(*) FROM tactical_setups").fetchone()[0]
    if count == 0:
        conn.execute(
            """
            INSERT INTO tactical_setups (map_slug, side, name, roles_json)
            VALUES (?, ?, ?, ?)
            """,
            (
                "mirage",
                "TR",
                "A Site Classic Execute",
                '[{"role":"Entry","position":"A Ramp","utility":"Flash"},'
                '{"role":"Support","position":"Tetris","utility":"Stairs Smoke"},'
                '{"role":"Lurker","position":"Palace","utility":"CT Smoke"},'
                '{"role":"IGL","position":"A Main","utility":"Jungle Smoke"},'
                '{"role":"AWP","position":"Top Mid","utility":"Window Smoke"}]',
            ),
        )


def _m006_map_tactical_notes(conn: sqlite3.Connection) -> None:
    """Adds tactical_focus and meta_note columns to maps."""
    if not _has_column(conn, "maps", "tactical_focus"):
        conn.execute("ALTER TABLE maps ADD COLUMN tactical_focus TEXT NOT NULL DEFAULT ''")
    if not _has_column(conn, "maps", "meta_note"):
        conn.execute("ALTER TABLE maps ADD COLUMN meta_note TEXT NOT NULL DEFAULT ''")


def _m007_demo_analytics_v2(conn: sqlite3.Connection) -> None:
    """Adds V2 personal demo vs high-level pro analytics tables (V2-TASK-03)."""
    if not _has_column(conn, "matches", "demo_type"):
        conn.execute("ALTER TABLE matches ADD COLUMN demo_type TEXT NOT NULL DEFAULT 'mine'")
    if not _has_column(conn, "matches", "analyzed_player"):
        conn.execute("ALTER TABLE matches ADD COLUMN analyzed_player TEXT NOT NULL DEFAULT ''")

    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_matches_demo_type
            ON matches(demo_type, map_slug, parsed_at DESC);

        CREATE TABLE IF NOT EXISTS demo_mistakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            tick INTEGER NOT NULL DEFAULT 0,
            player_name TEXT NOT NULL DEFAULT '',
            side TEXT NOT NULL DEFAULT 'UNKNOWN',
            callout TEXT NOT NULL DEFAULT '',
            mistake_type TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH')),
            description_pt TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_demo_mistakes_match_round
            ON demo_mistakes(match_id, round_num);

        CREATE TABLE IF NOT EXISTS demo_events_xy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            tick INTEGER NOT NULL DEFAULT 0,
            event_type TEXT NOT NULL CHECK (event_type IN ('KILL', 'DEATH', 'SMOKE', 'MOLOTOV', 'FLASH', 'HE')),
            player_name TEXT NOT NULL DEFAULT '',
            side TEXT NOT NULL DEFAULT 'UNKNOWN',
            weapon TEXT NOT NULL DEFAULT '',
            callout TEXT NOT NULL DEFAULT '',
            radar_x REAL NOT NULL DEFAULT 50.0,
            radar_y REAL NOT NULL DEFAULT 50.0,
            is_headshot INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_demo_events_xy_match
            ON demo_events_xy(match_id, event_type);

        CREATE TABLE IF NOT EXISTS pro_benchmarks_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_slug TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
            avg_adr REAL NOT NULL DEFAULT 82.0,
            avg_kd REAL NOT NULL DEFAULT 1.15,
            avg_hs_pct REAL NOT NULL DEFAULT 48.0,
            avg_opening_success_pct REAL NOT NULL DEFAULT 54.0,
            avg_trade_pct REAL NOT NULL DEFAULT 26.0,
            avg_util_per_round REAL NOT NULL DEFAULT 2.4,
            avg_flash_assists REAL NOT NULL DEFAULT 0.25,
            sample_demos INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(map_slug, side)
        );
        """
    )


def _m008_aim_spray_stats(conn: sqlite3.Connection) -> None:
    """Adds firearm shot, missed shot, accuracy, and spray accuracy columns to match_players."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(match_players)").fetchall()}
    additions = [
        ("shots_fired", "INTEGER NOT NULL DEFAULT 0"),
        ("shots_hit", "INTEGER NOT NULL DEFAULT 0"),
        ("missed_shots", "INTEGER NOT NULL DEFAULT 0"),
        ("accuracy_pct", "REAL NOT NULL DEFAULT 0.0"),
        ("spray_shots", "INTEGER NOT NULL DEFAULT 0"),
        ("spray_accuracy_pct", "REAL NOT NULL DEFAULT 0.0"),
    ]
    for col_name, col_def in additions:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE match_players ADD COLUMN {col_name} {col_def}")


def _m009_match_ai_cache(conn: sqlite3.Connection) -> None:
    """Caches AI match coaching reports per (match_id, player_name) to avoid redundant token usage."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS match_ai_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            player_name TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'deterministic_engine',
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(match_id, player_name),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        """
    )


def _m010_round_frames_and_simulations(conn: sqlite3.Connection) -> None:
    """Adds round_player_frames for real 2D round replay and round_simulations_cache for AI tactical simulations."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS round_player_frames (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            t_sec REAL NOT NULL,
            player_name TEXT NOT NULL,
            side TEXT NOT NULL DEFAULT 'UNKNOWN',
            radar_x REAL NOT NULL,
            radar_y REAL NOT NULL,
            yaw REAL NOT NULL DEFAULT 0.0,
            is_alive INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_round_frames_match_round_t
            ON round_player_frames(match_id, round_num, t_sec);

        CREATE TABLE IF NOT EXISTS round_simulations_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL DEFAULT 1,
            player_name TEXT NOT NULL DEFAULT '',
            improvement_key TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'deterministic_engine',
            scenario_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(match_id, round_num, player_name, improvement_key),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        """
    )


def _m011_pro_real_utilities(conn: sqlite3.Connection) -> None:
    """Stores real utility lineups (from_xy -> to_xy) extracted from Pro demos."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pro_real_utilities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_slug TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
            utility_type TEXT NOT NULL CHECK (utility_type IN ('SMOKE', 'FLASH', 'MOLOTOV')),
            from_x REAL NOT NULL,
            from_y REAL NOT NULL,
            to_x REAL NOT NULL,
            to_y REAL NOT NULL,
            callout_from TEXT NOT NULL DEFAULT '',
            callout_to TEXT NOT NULL DEFAULT '',
            throw_type TEXT NOT NULL DEFAULT 'Pro Demo',
            usage_count INTEGER NOT NULL DEFAULT 1,
            source_demo TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_pro_real_utilities_map_side
            ON pro_real_utilities(map_slug, side, utility_type);
        """
    )


def _m012_round_economy_and_pro_patterns(conn: sqlite3.Connection) -> None:
    """Adds round_player_economy and pro_economy_patterns for budget-aware coaching and simulation."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS round_player_economy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            player_name TEXT NOT NULL,
            side TEXT NOT NULL DEFAULT 'UNKNOWN',
            primary_weapon TEXT NOT NULL DEFAULT 'Pistol',
            budget_tier TEXT NOT NULL DEFAULT 'ECO' CHECK (budget_tier IN ('ECO', 'FORCE_BUY', 'HALF_BUY', 'FULL_BUY')),
            estimated_spend INTEGER NOT NULL DEFAULT 0,
            utility_bought INTEGER NOT NULL DEFAULT 0,
            won_round INTEGER NOT NULL DEFAULT 0,
            UNIQUE(match_id, round_num, player_name),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_round_econ_match_player
            ON round_player_economy(match_id, player_name);

        CREATE TABLE IF NOT EXISTS pro_economy_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_slug TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
            budget_tier TEXT NOT NULL CHECK (budget_tier IN ('ECO', 'FORCE_BUY', 'HALF_BUY', 'FULL_BUY')),
            top_weapon TEXT NOT NULL DEFAULT 'AK-47',
            avg_spend REAL NOT NULL DEFAULT 4200.0,
            avg_utility REAL NOT NULL DEFAULT 2.5,
            win_rate_pct REAL NOT NULL DEFAULT 50.0,
            sample_rounds INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(map_slug, side, budget_tier)
        );
        """
    )


def _m013_player_aim_mechanics(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS player_aim_mechanics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            player_name TEXT NOT NULL,
            avg_ttd_ms REAL NOT NULL DEFAULT 0.0,
            avg_crosshair_error_deg REAL NOT NULL DEFAULT 0.0,
            counter_strafe_pct REAL NOT NULL DEFAULT 0.0,
            moving_shots_pct REAL NOT NULL DEFAULT 0.0,
            avg_teammate_spacing_units REAL NOT NULL DEFAULT 0.0,
            isolated_peeks_count INTEGER NOT NULL DEFAULT 0,
            tradable_deaths_count INTEGER NOT NULL DEFAULT 0,
            sample_duels INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(match_id, player_name),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_aim_mech_match_player
            ON player_aim_mechanics(match_id, player_name);
        """
    )
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(pro_benchmarks_v2)").fetchall()
    }
    for col, default in (
        ("avg_ttd_ms", 265.0),
        ("avg_crosshair_error_deg", 6.5),
        ("avg_counter_strafe_pct", 86.0),
    ):
        if col not in existing_cols:
            conn.execute(
                f"ALTER TABLE pro_benchmarks_v2 ADD COLUMN {col} REAL NOT NULL DEFAULT {default}"
            )


def _m014_ai_coaching_feedback(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ai_coaching_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER,
            player_name TEXT NOT NULL DEFAULT '',
            map_slug TEXT NOT NULL DEFAULT '',
            target_type TEXT NOT NULL CHECK (target_type IN ('match_review', 'simulation', 'mistake')),
            target_ref TEXT NOT NULL DEFAULT '',
            rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
            comment_pt TEXT NOT NULL DEFAULT '',
            context_snippet TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_ai_feedback_player_map
            ON ai_coaching_feedback(player_name, map_slug);
        """
    )


def _m015_pro_position_anchors(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pro_position_anchors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_slug TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
            time_bucket INTEGER NOT NULL,
            callout TEXT NOT NULL DEFAULT 'Mapa',
            radar_x REAL NOT NULL,
            radar_y REAL NOT NULL,
            yaw REAL NOT NULL DEFAULT 0.0,
            survival_rate_pct REAL NOT NULL DEFAULT 50.0,
            sample_count INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(map_slug, side, time_bucket, callout)
        );
        CREATE INDEX IF NOT EXISTS idx_pro_pos_map_side_time
            ON pro_position_anchors(map_slug, side, time_bucket);
        """
    )


def _m016_events_round_t_sec(conn: sqlite3.Connection) -> None:
    """Adds round_t_sec to demo_events_xy for temporal heatmap filtering."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(demo_events_xy)").fetchall()}
    if "round_t_sec" not in cols:
        conn.execute("ALTER TABLE demo_events_xy ADD COLUMN round_t_sec REAL DEFAULT NULL")


def _m017_z_and_trajectories(conn: sqlite3.Connection) -> None:
    """Adds world_z/yaw to events & frames, and trajectory/world_from/pitch/yaw to pro_real_utilities."""
    ev_cols = {r[1] for r in conn.execute("PRAGMA table_info(demo_events_xy)").fetchall()}
    if "world_z" not in ev_cols:
        conn.execute("ALTER TABLE demo_events_xy ADD COLUMN world_z REAL DEFAULT NULL")
    if "yaw" not in ev_cols:
        conn.execute("ALTER TABLE demo_events_xy ADD COLUMN yaw REAL DEFAULT NULL")

    fr_cols = {r[1] for r in conn.execute("PRAGMA table_info(round_player_frames)").fetchall()}
    if "world_z" not in fr_cols:
        conn.execute("ALTER TABLE round_player_frames ADD COLUMN world_z REAL DEFAULT NULL")

    pu_cols = {r[1] for r in conn.execute("PRAGMA table_info(pro_real_utilities)").fetchall()}
    for col, col_def in (
        ("trajectory_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("world_from_x", "REAL DEFAULT NULL"),
        ("world_from_y", "REAL DEFAULT NULL"),
        ("world_from_z", "REAL DEFAULT NULL"),
        ("pitch", "REAL DEFAULT NULL"),
        ("yaw", "REAL DEFAULT NULL"),
    ):
        if col not in pu_cols:
            conn.execute(f"ALTER TABLE pro_real_utilities ADD COLUMN {col} {col_def}")


def _m018_pro_utility_setpos(conn: sqlite3.Connection) -> None:
    """Idempotently ensures setpos/setang columns exist on pro_real_utilities."""
    pu_cols = {r[1] for r in conn.execute("PRAGMA table_info(pro_real_utilities)").fetchall()}
    for col, col_def in (
        ("world_from_x", "REAL DEFAULT NULL"),
        ("world_from_y", "REAL DEFAULT NULL"),
        ("world_from_z", "REAL DEFAULT NULL"),
        ("pitch", "REAL DEFAULT NULL"),
        ("yaw", "REAL DEFAULT NULL"),
    ):
        if col not in pu_cols:
            conn.execute(f"ALTER TABLE pro_real_utilities ADD COLUMN {col} {col_def}")


def _m019_round_replay_blobs(conn: sqlite3.Connection) -> None:
    """Adds compressed per-round replay blobs to replace ~40k raw frame rows per match."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS round_replay_blobs (
            match_id INTEGER NOT NULL,
            round_num INTEGER NOT NULL,
            payload_z BLOB NOT NULL,
            frames_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (match_id, round_num),
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        );
        """
    )


def _m020_perf_composite_indexes(conn: sqlite3.Connection) -> None:
    """Adds composite indexes for heatmap economy join and session fatigue queries."""
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_demo_events_xy_match_round_player
            ON demo_events_xy(match_id, round_num, player_name);
        CREATE INDEX IF NOT EXISTS idx_matches_type_played
            ON matches(demo_type, played_at);
        """
    )


MIGRATIONS: list[tuple[int, str, MigrationFn]] = [
    (1, "001_initial_schema", _m001_initial_schema),
    (2, "002_performance_indexes", _m002_performance_indexes),
    (3, "003_match_metadata_and_jobs_table", _m003_match_metadata_and_jobs_table),
    (4, "004_match_history_tables", _m004_match_history_tables),
    (5, "005_tactical_setups_table", _m005_tactical_setups_table),
    (6, "006_map_tactical_notes", _m006_map_tactical_notes),
    (7, "007_demo_analytics_v2", _m007_demo_analytics_v2),
    (8, "008_aim_spray_stats", _m008_aim_spray_stats),
    (9, "009_match_ai_cache", _m009_match_ai_cache),
    (10, "010_round_frames_and_simulations", _m010_round_frames_and_simulations),
    (11, "011_pro_real_utilities", _m011_pro_real_utilities),
    (12, "012_round_economy_and_pro_patterns", _m012_round_economy_and_pro_patterns),
    (13, "013_player_aim_mechanics", _m013_player_aim_mechanics),
    (14, "014_ai_coaching_feedback", _m014_ai_coaching_feedback),
    (15, "015_pro_position_anchors", _m015_pro_position_anchors),
    (16, "016_events_round_t_sec", _m016_events_round_t_sec),
    (17, "017_z_and_trajectories", _m017_z_and_trajectories),
    (18, "018_pro_utility_setpos", _m018_pro_utility_setpos),
    (19, "019_round_replay_blobs", _m019_round_replay_blobs),
    (20, "020_perf_composite_indexes", _m020_perf_composite_indexes),
]


def run_migrations(conn: sqlite3.Connection) -> int:
    """Applies any pending numbered migrations idempotently and returns current schema version."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    applied = {
        row[0] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }

    for version, name, fn in MIGRATIONS:
        if version in applied:
            continue
        fn(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
            (version, name),
        )

    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    return int(row[0]) if row else 0


def get_schema_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.OperationalError:
        return 0


def check_db_integrity(conn: sqlite3.Connection) -> dict[str, object]:
    integrity_row = conn.execute("PRAGMA integrity_check").fetchone()
    fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    journal_row = conn.execute("PRAGMA journal_mode").fetchone()
    return {
        "ok": (integrity_row[0] == "ok") and (len(fk_violations) == 0),
        "integrity_check": integrity_row[0] if integrity_row else "unknown",
        "foreign_key_violations": len(fk_violations),
        "journal_mode": journal_row[0] if journal_row else "unknown",
        "schema_version": get_schema_version(conn),
    }
