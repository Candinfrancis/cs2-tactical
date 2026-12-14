import json
import sqlite3
from typing import Any


def list_tactical_setups(
    conn: sqlite3.Connection,
    map_slug: str | None = None,
    side: str | None = None,
) -> list[dict[str, Any]]:
    sql = "SELECT id, map_slug, side, name, roles_json, created_at FROM tactical_setups WHERE 1=1"
    params: list[Any] = []
    if map_slug:
        sql += " AND map_slug = ?"
        params.append(map_slug.lower())
    if side:
        sql += " AND side = ?"
        params.append(side.upper())
    sql += " ORDER BY id DESC"

    rows = conn.execute(sql, tuple(params)).fetchall()
    result: list[dict[str, Any]] = []
    for r in rows:
        try:
            roles = json.loads(r["roles_json"] or "[]")
        except json.JSONDecodeError:
            roles = []
        result.append(
            {
                "id": int(r["id"]),
                "map_slug": r["map_slug"],
                "side": r["side"],
                "name": r["name"],
                "roles": roles,
                "created_at": r["created_at"],
            }
        )
    return result


def create_tactical_setup(
    conn: sqlite3.Connection,
    payload: dict[str, Any],
) -> dict[str, Any]:
    map_slug = str(payload.get("map_slug", "mirage")).lower()
    side = str(payload.get("side", "TR")).upper()
    if side not in ("CT", "TR"):
        side = "TR"
    name = str(payload.get("name", "Untitled Setup")).strip() or "Untitled Setup"
    roles = list(payload.get("roles", []))
    roles_json = json.dumps(roles, ensure_ascii=False)

    cur = conn.execute(
        """
        INSERT INTO tactical_setups (map_slug, side, name, roles_json)
        VALUES (?, ?, ?, ?)
        """,
        (map_slug, side, name, roles_json),
    )
    row = conn.execute(
        "SELECT id, map_slug, side, name, roles_json, created_at FROM tactical_setups WHERE id = ?",
        (cur.lastrowid,),
    ).fetchone()
    return {
        "id": int(row["id"]),
        "map_slug": row["map_slug"],
        "side": row["side"],
        "name": row["name"],
        "roles": roles,
        "created_at": row["created_at"],
    }


def get_combined_grenade_lineups(map_slug: str, site: str = "A") -> dict[str, Any]:
    """Returns synchronized multi-player grenade execute combos for a site."""
    slug = map_slug.lower()
    site_u = site.upper()
    combos = [
        {
            "combo_name": f"{slug.title()} {site_u} Full Execute",
            "sync_window_sec": 3.0,
            "grenades": [
                {"order": 1, "type": "SMOKE", "target": f"{site_u} Main Cross / CT"},
                {"order": 2, "type": "SMOKE", "target": f"{site_u} Connector / Jungle"},
                {"order": 3, "type": "MOLOTOV", "target": f"{site_u} Default Plant / Anchor"},
                {"order": 4, "type": "FLASH", "target": f"{site_u} Entry Pop-Flash"},
            ],
        }
    ]
    return {"map_slug": slug, "site": site_u, "combos": combos}
