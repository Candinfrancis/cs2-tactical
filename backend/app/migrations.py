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


MIGRATIONS: list[tuple[int, str, MigrationFn]] = [
    (1, "001_initial_schema", _m001_initial_schema),
    (2, "002_performance_indexes", _m002_performance_indexes),
    (3, "003_match_metadata_and_jobs_table", _m003_match_metadata_and_jobs_table),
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
