import json
import sqlite3
from fastapi import APIRouter, HTTPException, Query, status

from app.db import get_db
from app.models import CalloutCreate, CalloutOut, MapSummaryOut, SideRelevanceType, WsEvent
from app.ws import ws_manager


router = APIRouter(prefix="/api/maps", tags=["Maps & Callouts"])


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


@router.get("", response_model=list[MapSummaryOut])
def list_maps() -> list[MapSummaryOut]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT
                m.id, m.slug, m.name, m.active_duty, m.radar_image_url,
                m.tactical_focus, m.meta_note,
                (SELECT COUNT(*) FROM callouts c WHERE c.map_id = m.id) AS callouts_count,
                (SELECT COUNT(*) FROM lineups l WHERE l.map_id = m.id) AS lineups_count
            FROM maps m
            ORDER BY m.active_duty DESC, m.name ASC
            """
        ).fetchall()
    return [
        MapSummaryOut(
            id=r["id"],
            slug=r["slug"],
            name=r["name"],
            active_duty=bool(r["active_duty"]),
            radar_image_url=r["radar_image_url"],
            tactical_focus=r["tactical_focus"],
            meta_note=r["meta_note"],
            callouts_count=r["callouts_count"],
            lineups_count=r["lineups_count"],
        )
        for r in rows
    ]


@router.get("/{map_slug}", response_model=MapSummaryOut)
def get_map(map_slug: str) -> MapSummaryOut:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT
                m.id, m.slug, m.name, m.active_duty, m.radar_image_url,
                m.tactical_focus, m.meta_note,
                (SELECT COUNT(*) FROM callouts c WHERE c.map_id = m.id) AS callouts_count,
                (SELECT COUNT(*) FROM lineups l WHERE l.map_id = m.id) AS lineups_count
            FROM maps m
            WHERE m.slug = ?
            """,
            (map_slug.lower(),),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Map '{map_slug}' not found")
    return MapSummaryOut(
        id=row["id"],
        slug=row["slug"],
        name=row["name"],
        active_duty=bool(row["active_duty"]),
        radar_image_url=row["radar_image_url"],
        tactical_focus=row["tactical_focus"],
        meta_note=row["meta_note"],
        callouts_count=row["callouts_count"],
        lineups_count=row["lineups_count"],
    )


@router.get("/{map_slug}/callouts", response_model=list[CalloutOut])
def list_callouts(
    map_slug: str,
    q: str | None = Query(default=None, description="Search EN/PT callout name, alias, or description"),
    side: SideRelevanceType | None = Query(default=None),
) -> list[CalloutOut]:
    slug = map_slug.lower()
    with get_db() as conn:
        map_row = conn.execute("SELECT id FROM maps WHERE slug = ?", (slug,)).fetchone()
        if not map_row:
            raise HTTPException(status_code=404, detail=f"Map '{map_slug}' not found")

        sql = "SELECT * FROM callouts WHERE map_id = ?"
        params: list[object] = [map_row["id"]]

        if side:
            sql += " AND (side_relevance = ? OR side_relevance = 'BOTH')"
            params.append(side)

        if q:
            like = f"%{q.strip()}%"
            sql += " AND (name_en LIKE ? OR aliases_en LIKE ? OR name_pt LIKE ? OR description_pt LIKE ?)"
            params.extend([like, like, like, like])

        sql += " ORDER BY name_en ASC"
        rows = conn.execute(sql, params).fetchall()

    return [_row_to_callout(r, slug) for r in rows]


@router.post("/{map_slug}/callouts", response_model=CalloutOut, status_code=status.HTTP_201_CREATED)
def create_callout(map_slug: str, payload: CalloutCreate) -> CalloutOut:
    slug = map_slug.lower()
    with get_db() as conn:
        map_row = conn.execute("SELECT id FROM maps WHERE slug = ?", (slug,)).fetchone()
        if not map_row:
            raise HTTPException(status_code=404, detail=f"Map '{map_slug}' not found")

        try:
            cur = conn.execute(
                """
                INSERT INTO callouts (
                    map_id, name_en, aliases_en, name_pt, description_pt,
                    radar_x, radar_y, side_relevance, tip_pt
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    map_row["id"],
                    payload.name_en,
                    json.dumps(payload.aliases_en, ensure_ascii=False),
                    payload.name_pt,
                    payload.description_pt,
                    payload.radar_x,
                    payload.radar_y,
                    payload.side_relevance,
                    payload.tip_pt,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail=f"Callout '{payload.name_en}' already exists on '{slug}'",
            )

        row = conn.execute("SELECT * FROM callouts WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_callout(row, slug)


@router.post("/{map_slug}/callouts/{callout_id}/highlight")
async def highlight_callout(map_slug: str, callout_id: int) -> dict[str, object]:
    slug = map_slug.lower()
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT c.*, m.slug as map_slug
            FROM callouts c JOIN maps m ON c.map_id = m.id
            WHERE c.id = ? AND m.slug = ?
            """,
            (callout_id, slug),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Callout not found")

    callout = _row_to_callout(row, slug)
    sent = await ws_manager.broadcast(
        WsEvent(type="CALLOUT_HIGHLIGHTED", payload=callout.model_dump())
    )
    return {"highlighted": callout.name_en, "clients_notified": sent}
