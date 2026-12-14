import json
import sqlite3
from fastapi import APIRouter, HTTPException, Query, status

from app.db import get_db
from app.models import LineupCreate, LineupOut, LineupUpdate, SideType, UtilityType, WsEvent
from app.ws import ws_manager


router = APIRouter(prefix="/api/lineups", tags=["Lineups & Utilities"])


def _row_to_lineup(row: sqlite3.Row) -> LineupOut:
    return LineupOut(
        id=row["id"],
        map_id=row["map_id"],
        map_slug=row["map_slug"],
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


@router.get("", response_model=list[LineupOut])
def list_lineups(
    map_slug: str | None = Query(default=None),
    side: SideType | None = Query(default=None),
    utility_type: UtilityType | None = Query(default=None),
    from_callout: str | None = Query(default=None),
    to_callout: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[LineupOut]:
    sql = """
        SELECT l.*, m.slug AS map_slug
        FROM lineups l
        JOIN maps m ON l.map_id = m.id
        WHERE 1=1
    """
    params: list[object] = []

    if map_slug:
        sql += " AND m.slug = ?"
        params.append(map_slug.lower())
    if side:
        sql += " AND l.side = ?"
        params.append(side)
    if utility_type:
        sql += " AND l.utility_type = ?"
        params.append(utility_type)
    if from_callout:
        sql += " AND l.from_callout LIKE ?"
        params.append(f"%{from_callout.strip()}%")
    if to_callout:
        sql += " AND l.to_callout LIKE ?"
        params.append(f"%{to_callout.strip()}%")
    if q:
        like = f"%{q.strip()}%"
        sql += " AND (l.title LIKE ? OR l.from_callout LIKE ? OR l.to_callout LIKE ? OR l.instructions_pt LIKE ? OR l.tags LIKE ?)"
        params.extend([like, like, like, like, like])

    sql += " ORDER BY m.slug ASC, l.utility_type ASC, l.title ASC"

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_lineup(r) for r in rows]


@router.get("/{lineup_id}", response_model=LineupOut)
def get_lineup(lineup_id: int) -> LineupOut:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT l.*, m.slug AS map_slug
            FROM lineups l JOIN maps m ON l.map_id = m.id
            WHERE l.id = ?
            """,
            (lineup_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Lineup not found")
    return _row_to_lineup(row)


@router.post("", response_model=LineupOut, status_code=status.HTTP_201_CREATED)
def create_lineup(payload: LineupCreate) -> LineupOut:
    slug = payload.map_slug.lower()
    with get_db() as conn:
        map_row = conn.execute("SELECT id FROM maps WHERE slug = ?", (slug,)).fetchone()
        if not map_row:
            raise HTTPException(status_code=404, detail=f"Map '{payload.map_slug}' not found")

        try:
            cur = conn.execute(
                """
                INSERT INTO lineups (
                    map_id, title, side, utility_type, from_callout, to_callout,
                    throw_type, difficulty, instructions_pt,
                    position_image_url, aim_image_url, result_image_url, video_url, tags
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    map_row["id"],
                    payload.title,
                    payload.side,
                    payload.utility_type,
                    payload.from_callout,
                    payload.to_callout,
                    payload.throw_type,
                    payload.difficulty,
                    payload.instructions_pt,
                    payload.position_image_url,
                    payload.aim_image_url,
                    payload.result_image_url,
                    payload.video_url,
                    json.dumps(payload.tags, ensure_ascii=False),
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail=f"Lineup '{payload.title}' already exists on '{slug}'",
            )

        row = conn.execute(
            """
            SELECT l.*, m.slug AS map_slug
            FROM lineups l JOIN maps m ON l.map_id = m.id
            WHERE l.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return _row_to_lineup(row)


@router.patch("/{lineup_id}", response_model=LineupOut)
def update_lineup(lineup_id: int, payload: LineupUpdate) -> LineupOut:
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        return get_lineup(lineup_id)

    if "tags" in updates:
        updates["tags"] = json.dumps(updates["tags"], ensure_ascii=False)

    set_clause = ", ".join(f"{col} = ?" for col in updates)
    params = list(updates.values()) + [lineup_id]

    with get_db() as conn:
        cur = conn.execute(f"UPDATE lineups SET {set_clause} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Lineup not found")
        row = conn.execute(
            """
            SELECT l.*, m.slug AS map_slug
            FROM lineups l JOIN maps m ON l.map_id = m.id
            WHERE l.id = ?
            """,
            (lineup_id,),
        ).fetchone()
    return _row_to_lineup(row)


@router.delete("/{lineup_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lineup(lineup_id: int) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM lineups WHERE id = ?", (lineup_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Lineup not found")


@router.post("/{lineup_id}/focus")
async def focus_lineup(lineup_id: int) -> dict[str, object]:
    """Broadcasts a lineup to all connected 2nd-monitor WebSocket clients."""
    lineup = get_lineup(lineup_id)
    sent = await ws_manager.broadcast(
        WsEvent(type="LINEUP_FOCUSED", payload=lineup.model_dump())
    )
    return {"focused_lineup_id": lineup.id, "clients_notified": sent}
