import json
import sqlite3
import unicodedata

from app.models import CalloutOut, CommandRequest, CommandResponse, LineupOut, UtilityType


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).strip()


UTILITY_KEYWORDS: dict[UtilityType, tuple[str, ...]] = {
    "SMOKE": ("smoke", "fumaca", "fumo", "smokar"),
    "MOLOTOV": ("molotov", "molly", "molo", "fogo", "incendiaria", "queimar"),
    "FLASH": ("flash", "bang", "cegar", "popflash", "pop-flash"),
    "HE": ("he", "granada", "nade", "explosiva"),
}

SIDE_KEYWORDS = {
    "TR": ("base tr", "tr", "terrorista", "t spawn", "lado t", "ataque"),
    "CT": ("base ct", "ct", "contra", "ct spawn", "defesa"),
}


def _row_to_callout(row: sqlite3.Row, map_slug: str) -> CalloutOut:
    return CalloutOut(
        id=row["id"],
        map_id=row["map_id"],
        map_slug=map_slug,
        name_en=row["name_en"],
        aliases_en=json.loads(row["aliases_en"]),
        name_pt=row["name_pt"],
        description_pt=row["description_pt"],
        radar_x=row["radar_x"],
        radar_y=row["radar_y"],
        side_relevance=row["side_relevance"],
        tip_pt=row["tip_pt"],
    )


def _row_to_lineup(row: sqlite3.Row, map_slug: str) -> LineupOut:
    return LineupOut(
        id=row["id"],
        map_id=row["map_id"],
        map_slug=map_slug,
        title=row["title"],
        side=row["side"],
        utility_type=row["utility_type"],
        from_callout=row["from_callout"],
        to_callout=row["to_callout"],
        throw_type=row["throw_type"],
        difficulty=row["difficulty"],
        instructions_pt=row["instructions_pt"],
        position_image_url=row["position_image_url"],
        aim_image_url=row["aim_image_url"],
        result_image_url=row["result_image_url"],
        video_url=row["video_url"],
        tags=json.loads(row["tags"]),
        created_at=row["created_at"],
    )


def resolve_local_command(conn: sqlite3.Connection, req: CommandRequest) -> CommandResponse:
    """
    Fast local PT/EN intent resolver for Phase 1.
    In Phase 3 this will be augmented with LLM Structured Outputs & Whisper voice transcription.
    """
    norm_text = _normalize(req.text)
    tokens = set(norm_text.replace(",", " ").replace("?", " ").split())

    # 1. Detect map from text or fallback to current_map_slug
    maps = conn.execute("SELECT id, slug, name FROM maps").fetchall()
    resolved_map = None
    for m in maps:
        if m["slug"] in norm_text or _normalize(m["name"]) in norm_text:
            resolved_map = m
            break
    if resolved_map is None and req.current_map_slug:
        resolved_map = conn.execute(
            "SELECT id, slug, name FROM maps WHERE slug = ?", (req.current_map_slug.lower(),)
        ).fetchone()

    # 2. Detect utility type
    detected_utility: UtilityType | None = None
    for util_type, kws in UTILITY_KEYWORDS.items():
        if any(kw in tokens or kw in norm_text for kw in kws):
            detected_utility = util_type
            break

    # 3. Detect side
    detected_side = req.current_side
    for side, kws in SIDE_KEYWORDS.items():
        if any(kw in norm_text for kw in kws):
            detected_side = side  # type: ignore[assignment]
            break

    # 4. Search matching callouts (across resolved map or all maps)
    if resolved_map:
        callout_rows = conn.execute(
            """
            SELECT c.*, m.slug as map_slug
            FROM callouts c JOIN maps m ON c.map_id = m.id
            WHERE m.id = ?
            """,
            (resolved_map["id"],),
        ).fetchall()
    else:
        callout_rows = conn.execute(
            """
            SELECT c.*, m.slug as map_slug
            FROM callouts c JOIN maps m ON c.map_id = m.id
            """
        ).fetchall()

    matched_callouts: list[tuple[int, sqlite3.Row]] = []
    for row in callout_rows:
        candidates = [row["name_en"], row["name_pt"], *json.loads(row["aliases_en"])]
        best_score = 0
        for cand in candidates:
            nc = _normalize(cand)
            if not nc:
                continue
            if nc in norm_text:
                best_score = max(best_score, len(nc) * 2)
            else:
                # Match individual words of length >= 3 (e.g., "janela" in "Janela")
                for part in nc.replace("/", " ").split():
                    if len(part) >= 3 and part in tokens:
                        best_score = max(best_score, len(part))
        if best_score > 0:
            matched_callouts.append((best_score, row))

    matched_callouts.sort(key=lambda item: item[0], reverse=True)

    # If map wasn't specified, infer it from the best matched callout
    if resolved_map is None and matched_callouts:
        top_row = matched_callouts[0][1]
        resolved_map = conn.execute(
            "SELECT id, slug, name FROM maps WHERE id = ?", (top_row["map_id"],)
        ).fetchone()

    resolved_slug = resolved_map["slug"] if resolved_map else None

    # 5. If utility keyword detected -> search lineups
    if detected_utility:
        query = """
            SELECT l.*, m.slug as map_slug
            FROM lineups l JOIN maps m ON l.map_id = m.id
            WHERE l.utility_type = ?
        """
        params: list[object] = [detected_utility]
        if resolved_map:
            query += " AND l.map_id = ?"
            params.append(resolved_map["id"])
        if detected_side:
            query += " AND l.side = ?"
            params.append(detected_side)

        lineup_rows = conn.execute(query, params).fetchall()

        # Score lineups by callout/title matches
        matched_names = {_normalize(r["name_en"]) for _, r in matched_callouts}
        scored_lineups: list[tuple[int, sqlite3.Row]] = []
        for lr in lineup_rows:
            s = 0
            title_n = _normalize(lr["title"])
            from_n = _normalize(lr["from_callout"])
            to_n = _normalize(lr["to_callout"])
            if to_n in matched_names or to_n in norm_text:
                s += 10
            if from_n in matched_names or from_n in norm_text:
                s += 6
            for tok in tokens:
                if len(tok) >= 3 and tok in title_n:
                    s += 3
            scored_lineups.append((s, lr))

        scored_lineups.sort(key=lambda x: x[0], reverse=True)
        top_lineups = [
            _row_to_lineup(r, r["map_slug"])
            for s, r in scored_lineups
            if s > 0
        ][:5]
        if not top_lineups and scored_lineups:
            top_lineups = [_row_to_lineup(r, r["map_slug"]) for _, r in scored_lineups[:3]]

        if top_lineups:
            first = top_lineups[0]
            return CommandResponse(
                intent="SHOW_LINEUP",
                resolved_map_slug=first.map_slug,
                lineups=top_lineups,
                message_pt=f"Encontrada lineup: {first.title} ({first.map_slug.upper()}).",
            )

    # 6. If callout matched (e.g., "onde é firebox")
    if matched_callouts:
        best_row = matched_callouts[0][1]
        callout_obj = _row_to_callout(best_row, best_row["map_slug"])
        return CommandResponse(
            intent="HIGHLIGHT_CALLOUT",
            resolved_map_slug=callout_obj.map_slug,
            callout=callout_obj,
            message_pt=f"{callout_obj.name_en} ({callout_obj.name_pt}) em {callout_obj.map_slug.upper()}: {callout_obj.description_pt}",
        )

    # 7. If only map name mentioned -> switch map
    if resolved_map:
        return CommandResponse(
            intent="SWITCH_MAP",
            resolved_map_slug=resolved_map["slug"],
            message_pt=f"Mapa alterado para {resolved_map['name']}.",
        )

    return CommandResponse(
        intent="UNKNOWN",
        resolved_map_slug=resolved_slug,
        message_pt="Não consegui identificar o mapa, callout ou lineup. Experimenta ex: 'smoke janela mirage' ou 'onde é firebox'.",
    )
