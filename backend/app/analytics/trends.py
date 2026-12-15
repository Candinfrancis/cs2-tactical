"""Multi-match chronological trend analytics across coaching categories."""

import sqlite3
from typing import Any


def _build_category(
    key: str,
    label_pt: str,
    unit: str,
    series: list[dict[str, Any]],
) -> dict[str, Any]:
    values = [float(p["value"]) for p in series]
    if not values:
        return {
            "key": key,
            "label_pt": label_pt,
            "unit": unit,
            "current_avg": 0.0,
            "previous_avg": 0.0,
            "delta": 0.0,
            "direction": "flat",
            "points": [],
        }

    split_idx = max(1, len(values) // 2)
    if len(values) >= 6:
        prev_vals = values[:-5]
        curr_vals = values[-5:]
    else:
        prev_vals = values[:split_idx]
        curr_vals = values[split_idx:] or values

    prev_avg = round(sum(prev_vals) / len(prev_vals), 2)
    curr_avg = round(sum(curr_vals) / len(curr_vals), 2)
    delta = round(curr_avg - prev_avg, 2)
    direction = "up" if delta > 0.2 else ("down" if delta < -0.2 else "flat")

    return {
        "key": key,
        "label_pt": label_pt,
        "unit": unit,
        "current_avg": curr_avg,
        "previous_avg": prev_avg,
        "delta": delta,
        "direction": direction,
        "points": series,
    }


def compute_player_trends(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    params: list[Any] = []
    player_filter = ""
    if player_name and player_name.strip():
        player_filter = "AND LOWER(mps.player_name) = LOWER(?)"
        params.append(player_name.strip())
    params.append(limit)

    rows = conn.execute(
        f"""
        SELECT
            m.id AS match_id,
            m.map_slug,
            m.total_rounds,
            mps.player_name,
            mps.adr,
            mps.kd_ratio,
            mps.hs_pct,
            mps.opening_kills,
            mps.opening_deaths,
            mps.utility_thrown
        FROM matches m
        JOIN match_players mps ON mps.match_id = m.id
        WHERE COALESCE(m.demo_type, 'mine') = 'mine'
          {player_filter}
        ORDER BY m.id DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()

    ordered = list(reversed(rows))
    if not ordered:
        return {"player_name": player_name or "", "matches_count": 0, "categories": []}

    resolved_player = str(ordered[-1]["player_name"])
    mira_pts: list[dict[str, Any]] = []
    adr_pts: list[dict[str, Any]] = []
    open_pts: list[dict[str, Any]] = []
    util_pts: list[dict[str, Any]] = []
    kd_pts: list[dict[str, Any]] = []

    for r in ordered:
        mid = int(r["match_id"])
        mslug = str(r["map_slug"])
        rounds = max(1, int(r["total_rounds"] or 1))
        ok = int(r["opening_kills"] or 0)
        od = int(r["opening_deaths"] or 0)
        open_pct = round((ok / max(1, ok + od)) * 100.0, 1) if (ok + od) > 0 else 50.0
        util_pr = round(int(r["utility_thrown"] or 0) / float(rounds), 2)

        mira_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["hs_pct"] or 0.0), 1)})
        adr_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["adr"] or 0.0), 1)})
        open_pts.append({"match_id": mid, "map_slug": mslug, "value": open_pct})
        util_pts.append({"match_id": mid, "map_slug": mslug, "value": util_pr})
        kd_pts.append({"match_id": mid, "map_slug": mslug, "value": round(float(r["kd_ratio"] or 0.0), 2)})

    return {
        "player_name": resolved_player,
        "matches_count": len(ordered),
        "categories": [
            _build_category("mira", "Mira (HS%)", "%", mira_pts),
            _build_category("adr", "Impacto (ADR)", "", adr_pts),
            _build_category("openings", "Openings", "%", open_pts),
            _build_category("utility", "Utilitários/Ronda", "", util_pts),
            _build_category("kd", "Trocas & K/D", "", kd_pts),
        ],
    }


def build_longitudinal_memory_block(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
    window: int = 5,
) -> dict[str, Any]:
    """Computes up to 3 factual longitudinal regressions/improvements for AI Coach context."""
    if not player_name or not player_name.strip():
        return {"highlights_pt": [], "prompt_block": ""}

    def _fetch_rows(use_map: bool) -> list[sqlite3.Row]:
        clauses = ["COALESCE(m.demo_type, 'mine') = 'mine'", "LOWER(mp.player_name) = LOWER(?)"]
        params: list[Any] = [player_name.strip()]
        if use_map and map_slug:
            clauses.append("LOWER(m.map_slug) = LOWER(?)")
            params.append(map_slug.strip())
        params.append(window * 2)
        return conn.execute(
            f"""
            SELECT
                m.id AS match_id,
                m.map_slug,
                mp.adr,
                mp.hs_pct,
                COALESCE(aim.avg_ttd_ms, 0.0) AS avg_ttd_ms,
                COALESCE(aim.counter_strafe_pct, 0.0) AS counter_strafe_pct,
                COALESCE(aim.isolated_peeks_count, 0) AS isolated_peeks_count
            FROM matches m
            JOIN match_players mp ON mp.match_id = m.id
            LEFT JOIN player_aim_mechanics aim
                ON aim.match_id = m.id AND LOWER(aim.player_name) = LOWER(mp.player_name)
            WHERE {' AND '.join(clauses)}
            ORDER BY COALESCE(m.played_at, m.parsed_at) DESC, m.id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()

    rows = _fetch_rows(use_map=bool(map_slug))
    scope_label = f"em {map_slug.upper()}" if (map_slug and len(rows) >= 3) else "global"
    if len(rows) < 3 and map_slug:
        rows = _fetch_rows(use_map=False)

    if len(rows) < 3:
        return {"highlights_pt": [], "prompt_block": ""}

    # rows are newest-first
    recent = rows[: min(window, len(rows) // 2 or 1)]
    previous = rows[len(recent) :]
    if not previous:
        return {"highlights_pt": [], "prompt_block": ""}

    def _avg(items: list[sqlite3.Row], col: str, nonzero: bool = False) -> float:
        vals = [float(r[col] or 0.0) for r in items if (not nonzero or float(r[col] or 0.0) > 0.0)]
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    candidates: list[tuple[float, str]] = []

    ttd_rec, ttd_prev = _avg(recent, "avg_ttd_ms", True), _avg(previous, "avg_ttd_ms", True)
    if ttd_rec > 0 and ttd_prev > 0 and abs(ttd_rec - ttd_prev) >= 15.0:
        diff = round(ttd_rec - ttd_prev, 1)
        verb = "subiu" if diff > 0 else "melhorou (desceu)"
        candidates.append((abs(diff) / 10.0, f"Nos últimos {len(recent)} jogos ({scope_label}), o teu TTD {verb} {abs(diff)}ms ({ttd_prev}ms → {ttd_rec}ms)."))

    cs_rec, cs_prev = _avg(recent, "counter_strafe_pct", True), _avg(previous, "counter_strafe_pct", True)
    if cs_rec > 0 and cs_prev > 0 and abs(cs_rec - cs_prev) >= 2.5:
        diff = round(cs_rec - cs_prev, 1)
        verb = "subiu" if diff > 0 else "caiu"
        candidates.append((abs(diff), f"Nos últimos {len(recent)} jogos ({scope_label}), o Counter-Strafe {verb} {abs(diff)}% ({cs_prev}% → {cs_rec}%)."))

    adr_rec, adr_prev = _avg(recent, "adr"), _avg(previous, "adr")
    if abs(adr_rec - adr_prev) >= 4.0:
        diff = round(adr_rec - adr_prev, 1)
        verb = "subiu" if diff > 0 else "caiu"
        candidates.append((abs(diff) * 0.6, f"Nos últimos {len(recent)} jogos ({scope_label}), o teu ADR {verb} {abs(diff)} ({adr_prev} → {adr_rec})."))

    hs_rec, hs_prev = _avg(recent, "hs_pct"), _avg(previous, "hs_pct")
    if abs(hs_rec - hs_prev) >= 3.0:
        diff = round(hs_rec - hs_prev, 1)
        verb = "subiu" if diff > 0 else "caiu"
        candidates.append((abs(diff) * 0.5, f"Nos últimos {len(recent)} jogos ({scope_label}), o HS% {verb} {abs(diff)}% ({hs_prev}% → {hs_rec}%)."))

    iso_rec, iso_prev = _avg(recent, "isolated_peeks_count"), _avg(previous, "isolated_peeks_count")
    if abs(iso_rec - iso_prev) >= 1.0:
        diff = round(iso_rec - iso_prev, 1)
        verb = "aumentaram" if diff > 0 else "reduziram"
        candidates.append((abs(diff) * 2.0, f"Nos últimos {len(recent)} jogos ({scope_label}), os peeks isolados {verb} ({iso_prev} → {iso_rec}/jogo)."))

    candidates.sort(key=lambda item: item[0], reverse=True)
    highlights = [txt for _, txt in candidates[:3]]
    if not highlights:
        return {"highlights_pt": [], "prompt_block": ""}

    prompt_block = "\n\nEVOLUÇÃO LONGITUDINAL DO JOGADOR (referencia quando relevante):\n" + "\n".join(
        f"- {h}" for h in highlights
    )
    return {"highlights_pt": highlights, "prompt_block": prompt_block}
