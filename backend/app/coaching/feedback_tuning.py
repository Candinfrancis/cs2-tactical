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


def build_few_shot_examples_block(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
    limit: int = 2,
) -> str:
    """Selects up to 2 positive-rated coaching snippets as few-shot style examples."""
    clauses = ["rating = 1", "TRIM(context_snippet) != ''", "target_type = 'match_review'"]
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
        SELECT map_slug, comment_pt, context_snippet
        FROM ai_coaching_feedback
        WHERE {' AND '.join(clauses)}
        ORDER BY CASE WHEN LOWER(map_slug) = LOWER(?) THEN 0 ELSE 1 END, id DESC
        LIMIT ?
        """,
        tuple(params[:-1] + [map_slug or "", params[-1]]),
    ).fetchall()
    if not rows:
        return ""

    examples: list[str] = []
    for idx, r in enumerate(rows, start=1):
        snippet = str(r["context_snippet"]).strip()[:320]
        examples.append(f"Exemplo {idx} ({str(r['map_slug'] or 'geral').upper()}): {snippet}")

    return (
        "\n\nEXEMPLOS APROVADOS PELO UTILIZADOR (segue este estilo objetivo e numérico):\n"
        + "\n".join(examples)
    )


def export_feedback_jsonl(conn: sqlite3.Connection, player_name: str | None = None) -> str:
    """Exports positive-rated coaching pairs (full dossier -> approved JSON analysis) for Gemini SFT."""
    from app.coaching.dossier import build_match_ai_dossier
    from app.coaching.match_coach import SYSTEM_PROMPT

    params: list[Any] = []
    pfilter = ""
    if player_name and player_name.strip():
        pfilter = "AND LOWER(f.player_name) = LOWER(?)"
        params.append(player_name.strip())

    rows = conn.execute(
        f"""
        SELECT f.match_id, f.player_name, f.map_slug, f.target_type, f.comment_pt, f.context_snippet,
               a.payload_json
        FROM ai_coaching_feedback f
        LEFT JOIN match_ai_analyses a
            ON a.match_id = f.match_id AND LOWER(a.player_name) = LOWER(f.player_name)
        WHERE f.rating = 1 AND (TRIM(f.context_snippet) != '' OR a.payload_json IS NOT NULL) {pfilter}
        ORDER BY f.id DESC
        LIMIT 200
        """,
        tuple(params),
    ).fetchall()

    lines: list[str] = []
    for r in rows:
        mid = r["match_id"]
        pname = str(r["player_name"] or "").strip() or None
        payload_json = r["payload_json"]
        if mid is not None and payload_json and r["target_type"] == "match_review":
            dossier = build_match_ai_dossier(conn, int(mid), player_name=pname)
            if dossier:
                user_text = f"{SYSTEM_PROMPT}\n\nDOSSIÊ:\n{json.dumps(dossier, ensure_ascii=False)}"
                model_text = str(payload_json)
            else:
                user_text = f"Mapa: {r['map_slug']} | Tipo: {r['target_type']} | Nota: {r['comment_pt']}"
                model_text = str(r["context_snippet"])
        else:
            user_text = f"Mapa: {r['map_slug']} | Tipo: {r['target_type']} | Nota: {r['comment_pt']}"
            model_text = str(r["context_snippet"])

        if not model_text.strip():
            continue
        record = {
            "contents": [
                {"role": "user", "parts": [{"text": user_text}]},
                {"role": "model", "parts": [{"text": model_text}]},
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
