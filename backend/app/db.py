import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import settings


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS maps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    active_duty INTEGER NOT NULL DEFAULT 1,
    radar_image_url TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS callouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id INTEGER NOT NULL,
    name_en TEXT NOT NULL,
    aliases_en TEXT NOT NULL DEFAULT '[]',
    name_pt TEXT NOT NULL,
    description_pt TEXT NOT NULL DEFAULT '',
    radar_x REAL NOT NULL,
    radar_y REAL NOT NULL,
    side_relevance TEXT NOT NULL DEFAULT 'BOTH' CHECK (side_relevance IN ('CT', 'TR', 'BOTH')),
    tip_pt TEXT NOT NULL DEFAULT '',
    UNIQUE(map_id, name_en),
    FOREIGN KEY (map_id) REFERENCES maps(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_callouts_map_id ON callouts(map_id);
CREATE INDEX IF NOT EXISTS idx_callouts_name_en ON callouts(name_en);

CREATE TABLE IF NOT EXISTS lineups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
    utility_type TEXT NOT NULL CHECK (utility_type IN ('SMOKE', 'MOLOTOV', 'FLASH', 'HE')),
    from_callout TEXT NOT NULL,
    to_callout TEXT NOT NULL,
    throw_type TEXT NOT NULL CHECK (
        throw_type IN (
            'JUMPTHROW',
            'W_JUMPTHROW',
            'LEFT_CLICK',
            'RIGHT_CLICK',
            'LEFT_RIGHT_CLICK',
            'RUNNING',
            'WALK_JUMPTHROW'
        )
    ),
    difficulty TEXT NOT NULL DEFAULT 'EASY' CHECK (difficulty IN ('EASY', 'MEDIUM', 'HARD')),
    instructions_pt TEXT NOT NULL,
    position_image_url TEXT NOT NULL DEFAULT '',
    aim_image_url TEXT NOT NULL DEFAULT '',
    result_image_url TEXT NOT NULL DEFAULT '',
    video_url TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(map_id, title),
    FOREIGN KEY (map_id) REFERENCES maps(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_lineups_map_side_type ON lineups(map_id, side, utility_type);

CREATE TABLE IF NOT EXISTS player_weapon_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    weapon_name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'RIFLE' CHECK (category IN ('PISTOL', 'SMG', 'RIFLE', 'SNIPER', 'SHOTGUN', 'LMG')),
    matches_played INTEGER NOT NULL DEFAULT 0,
    buys_count INTEGER NOT NULL DEFAULT 0,
    kills INTEGER NOT NULL DEFAULT 0,
    deaths INTEGER NOT NULL DEFAULT 0,
    adr REAL NOT NULL DEFAULT 0.0,
    hs_pct REAL NOT NULL DEFAULT 0.0,
    win_rate_pct REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS player_zone_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug TEXT NOT NULL,
    callout_name TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
    engagements INTEGER NOT NULL DEFAULT 0,
    kills INTEGER NOT NULL DEFAULT 0,
    deaths INTEGER NOT NULL DEFAULT 0,
    opening_kills INTEGER NOT NULL DEFAULT 0,
    opening_deaths INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(map_slug, callout_name, side)
);

CREATE INDEX IF NOT EXISTS idx_zone_stats_map ON player_zone_stats(map_slug);

CREATE TABLE IF NOT EXISTS utility_efficiency (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug TEXT NOT NULL UNIQUE,
    bought_count INTEGER NOT NULL DEFAULT 0,
    thrown_count INTEGER NOT NULL DEFAULT 0,
    wasted_on_death_count INTEGER NOT NULL DEFAULT 0,
    flash_assists INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id_external TEXT NOT NULL UNIQUE,
    map_slug TEXT NOT NULL,
    demo_path TEXT NOT NULL DEFAULT '',
    played_at TEXT NOT NULL DEFAULT (datetime('now')),
    result TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (result IN ('WIN', 'LOSS', 'DRAW', 'UNKNOWN')),
    score_us INTEGER NOT NULL DEFAULT 0,
    score_them INTEGER NOT NULL DEFAULT 0,
    parsed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pro_meta_benchmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_slug TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('CT', 'TR')),
    buy_tier TEXT NOT NULL CHECK (buy_tier IN ('ECO', 'FORCE_BUY', 'HALF_BUY', 'FULL_BUY')),
    top_weapons TEXT NOT NULL DEFAULT '[]',
    priority_smokes TEXT NOT NULL DEFAULT '[]',
    key_positions TEXT NOT NULL DEFAULT '[]',
    avg_utility_dmg REAL NOT NULL DEFAULT 0.0,
    avg_flash_assists REAL NOT NULL DEFAULT 0.0,
    win_rate_pct REAL NOT NULL DEFAULT 50.0,
    sample_matches INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'faceit_challenger_seed',
    notes_pt TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(map_slug, side, buy_tier)
);

CREATE INDEX IF NOT EXISTS idx_pro_meta_map_side ON pro_meta_benchmarks(map_slug, side);
"""


def get_db_path() -> Path:
    db_path = settings.resolved_db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA cache_size = -32000;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA mmap_size = 268435456;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> int:
    from app.migrations import run_migrations

    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        return run_migrations(conn)
