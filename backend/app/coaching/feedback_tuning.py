"""Minimal, essential-only user feedback memory and dynamic prompt tuning for CS2 Coach & Simulator."""

import json
import sqlite3
from typing import Any


def save_coaching_feedback(
    conn: sqlite3.Connection,
    *,
    match_id: int | None,
    player_name: str,
    map_slug: str,
    target_type: str,
    rating: int,
    comment_pt: str = "",
    target_ref: str = "",
    context_snippet: str = "",
) -> dict[str, Any]:
    clean_rating = 1 if int(rating) >= 1 else -1
    clean_type = target_type if target_type in ("match_review", "simulation", "mistake") else "match_review"
    clean_comment = comment_pt.strip()[:240]
    clean_snippet = context_snippet.strip()[:600]

    cur = conn.execute(
        """
        INSERT INTO ai_coaching_feedback (
            match_id, player_name, map_slug, target_type, target_ref, rating, comment_pt, context_snippet
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            match_id,
            player_name.strip(),
            map_slug.strip().lower(),
            clean_type,
            target_ref.strip()[:80],
            clean_rating,
            clean_comment,
            clean_snippet,
        ),
    )
    fid = int(cur.lastrowid)

    # If user flagged a bad output (-1), invalidate cached AI report/simulation for this match so next run uses the rule
    cache_cleared = False
    if clean_rating == -1 and match_id is not None:
        if clean_type == "simulation":
            conn.execute("DELETE FROM round_simulations_cache WHERE match_id = ?", (match_id,))
            cache_cleared = True
        elif clean_type == "match_review":
            conn.execute("DELETE FROM match_ai_analyses WHERE match_id = ?", (match_id,))
            cache_cleared = True

    row = conn.execute("SELECT * FROM ai_coaching_feedback WHERE id = ?", (fid,)).fetchone()
    return {**(dict(row) if row else {"id": fid}), "cache_cleared": cache_cleared}


def list_coaching_feedback(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if player_name and player_name.strip():
        clauses.append("LOWER(player_name) = LOWER(?)")
        params.append(player_name.strip())
    if map_slug and map_slug.strip():
        clauses.append("LOWER(map_slug) = LOWER(?)")
        params.append(map_slug.strip())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"SELECT * FROM ai_coaching_feedback {where} ORDER BY id DESC LIMIT ?",
        tuple(params),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_coaching_feedback(conn: sqlite3.Connection, feedback_id: int) -> bool:
    cur = conn.execute("DELETE FROM ai_coaching_feedback WHERE id = ?", (feedback_id,))
    return cur.rowcount > 0


def build_prompt_tuning_block(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
    limit: int = 6,
) -> str:
    """Builds a minimal, essential-only rule block from explicit user comments (returns '' if none)."""
    clauses = ["TRIM(comment_pt) != ''"]
    params: list[Any] = []
    if player_name and player_name.strip():
        clauses.append("(LOWER(player_name) = LOWER(?) OR player_name = '')")
        params.append(player_name.strip())
    if map_slug and map_slug.strip():
        clauses.append("(LOWER(map_slug) = LOWER(?) OR map_slug = '')")
        params.append(map_slug.strip())
    params.append(limit)

    rows = conn.execute(
        f"""
        SELECT rating, comment_pt, map_slug
        FROM ai_coaching_feedback
        WHERE {' AND '.join(clauses)}
        ORDER BY id DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()
    if not rows:
        return ""

    rules: list[str] = []
    for r in rows:
        tag = "EVITAR" if int(r["rating"]) < 0 else "MANTER"
        txt = str(r["comment_pt"]).strip()[:140]
        rules.append(f"- [{tag}] {txt}")

    return (
        "\n\nREGRAS EXPLÍCITAS DO UTILIZADOR (aplica apenas o que for factual aos dados):\n"
        + "\n".join(rules)
    )


def export_feedback_jsonl(conn: sqlite3.Connection, player_name: str | None = None) -> str:
    """Exports positive-rated coaching snippets as JSONL for Supervised Fine-Tuning."""
    params: list[Any] = []
    pfilter = ""
    if player_name and player_name.strip():
        pfilter = "AND LOWER(player_name) = LOWER(?)"
        params.append(player_name.strip())
    rows = conn.execute(
        f"""
        SELECT map_slug, target_type, comment_pt, context_snippet
        FROM ai_coaching_feedback
        WHERE rating = 1 AND TRIM(context_snippet) != '' {pfilter}
        ORDER BY id DESC
        LIMIT 200
        """,
        tuple(params),
    ).fetchall()

    lines: list[str] = []
    for r in rows:
        record = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"Mapa: {r['map_slug']} | Tipo: {r['target_type']} | Nota: {r['comment_pt']}"}],
                },
                {
                    "role": "model",
                    "parts": [{"text": str(r["context_snippet"])}],
                },
            ]
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


def export_negative_golden_cases(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Exports negative-rated (-1) coaching feedback as deterministic regression test cases."""
    params: list[Any] = []
    pfilter = ""
    if player_name and player_name.strip():
        pfilter = "AND LOWER(player_name) = LOWER(?)"
        params.append(player_name.strip())
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT id, match_id, player_name, map_slug, target_type, target_ref, comment_pt, context_snippet, created_at
        FROM ai_coaching_feedback
        WHERE rating = -1 {pfilter}
        ORDER BY id DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()
    return [dict(r) for r in rows]
