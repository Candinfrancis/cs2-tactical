import asyncio
from pathlib import Path

from app.config import settings
from app.db import get_db
from app.models import WsEvent
from app.services.demo_parser import DEMOS_DIR, parse_demo_file
from app.ws import ws_manager


PRO_DEMOS_DIR = DEMOS_DIR / "pro"
_seen_files: set[tuple[str, int]] = set()
SUPPORTED_DEMO_PATTERNS = ("*.dem", "*.dem.gz", "*.dem.zst")


def get_watcher_status() -> dict[str, object]:
    dirs = [str(DEMOS_DIR), str(PRO_DEMOS_DIR)]
    if settings.demos_watch_dir:
        dirs.append(settings.demos_watch_dir)
    return {
        "active": True,
        "watch_dirs": dirs,
        "supported_extensions": [".dem", ".dem.gz", ".dem.zst"],
        "seen_files_count": len(_seen_files),
    }


def _strip_compressed_ext(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".zst"):
        return filename[:-4]
    if lower.endswith(".gz"):
        return filename[:-3]
    return filename


def get_parsed_demo_names(conn: object) -> set[str]:
    """Returns a set of lowercased demo filenames (and base .dem names) already stored in matches."""
    rows = conn.execute(  # type: ignore[attr-defined]
        "SELECT demo_path FROM matches WHERE demo_path IS NOT NULL AND demo_path != ''"
    ).fetchall()
    parsed: set[str] = set()
    for r in rows:
        raw = str(r["demo_path"]).replace("\\", "/").strip()
        if not raw:
            continue
        name = raw.rsplit("/", 1)[-1].lower()
        parsed.add(name)
        parsed.add(_strip_compressed_ext(name))
    return parsed


def is_demo_already_in_db(conn: object, filename: str) -> bool:
    base_dem = _strip_compressed_ext(filename)
    row = conn.execute(  # type: ignore[attr-defined]
        "SELECT id FROM matches WHERE demo_path LIKE ? OR demo_path LIKE ? LIMIT 1",
        (f"%{filename}", f"%{base_dem}"),
    ).fetchone()
    return row is not None


_is_already_in_db = is_demo_already_in_db


def _scan_and_parse_once() -> list[dict[str, object]]:
    """Checks data/demos/, data/demos/pro/, and optional DEMOS_WATCH_DIR for new .dem/.dem.gz/.dem.zst files."""
    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    PRO_DEMOS_DIR.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, object]] = []
    targets: list[tuple[Path, str]] = [
        (DEMOS_DIR, "player_profile"),
        (PRO_DEMOS_DIR, "pro_benchmark"),
    ]
    if settings.demos_watch_dir:
        extra = Path(settings.demos_watch_dir)
        if extra.exists() and extra.is_dir():
            targets.append((extra, "player_profile"))

    for folder, mode in targets:
        for pattern in SUPPORTED_DEMO_PATTERNS:
            for fpath in folder.glob(pattern):
                if not fpath.is_file():
                    continue
                sig = (str(fpath.resolve()), fpath.stat().st_size)
                if sig in _seen_files:
                    continue
                _seen_files.add(sig)

                # Check DB deduplication BEFORE copying bytes from external DEMOS_WATCH_DIR
                target_name = fpath.name
                with get_db() as conn:
                    if _is_already_in_db(conn, target_name):
                        continue
                    if fpath.parent not in (DEMOS_DIR, PRO_DEMOS_DIR):
                        dest = DEMOS_DIR / fpath.name
                        if not dest.exists():
                            dest.write_bytes(fpath.read_bytes())
                    res = parse_demo_file(
                        conn,
                        filename=target_name,
                        target_player_name=settings.player_nickname or None,
                        mode=mode,
                    )
                    if res.get("status") == "parsed" and mode == "player_profile" and res.get("match_id"):
                        try:
                            from app.coaching.match_coach import analyze_match_with_ai

                            coach_report = asyncio.run(
                                analyze_match_with_ai(
                                    conn,
                                    int(res["match_id"]),
                                    player_name=settings.player_nickname or None,
                                )
                            )
                            if coach_report:
                                res["auto_coach"] = {
                                    "match_id": coach_report["match_id"],
                                    "map_slug": coach_report["map_slug"],
                                    "player_name": coach_report["player_name"],
                                    "overall_gap_score": coach_report["overall_gap_score"],
                                    "summary_pt": coach_report["summary_pt"],
                                    "categories": coach_report.get("categories", []),
                                }
                        except Exception:
                            pass
                if res.get("status") == "parsed":
                    results.append(res)
    return results


async def _broadcast_parsed_items(parsed_items: list[dict[str, object]]) -> None:
    for item in parsed_items:
        if item.get("auto_coach"):
            await ws_manager.broadcast(
                WsEvent(
                    type="JOB_UPDATED",
                    payload={
                        "id": f"watcher-{item.get('match_id')}",
                        "status": "COMPLETED",
                        "result": item,
                    },
                )
            )
        else:
            await ws_manager.broadcast(
                WsEvent(
                    type="COMMAND_RESULT",
                    payload={
                        "intent": "UNKNOWN",
                        "message_pt": f"[Auto-Watcher] {item.get('message_pt', 'Demo analisada!')}",
                    },
                )
            )


async def demo_watcher_loop(interval_seconds: int = 15) -> None:
    """Event-driven watcher (Rust watchfiles) with polling fallback for new .dem/.dem.gz/.dem.zst files."""
    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    PRO_DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    watch_dirs = [DEMOS_DIR, PRO_DEMOS_DIR]
    if settings.demos_watch_dir:
        extra = Path(settings.demos_watch_dir)
        if extra.exists() and extra.is_dir():
            watch_dirs.append(extra)

    try:
        parsed_items = await asyncio.to_thread(_scan_and_parse_once)
        await _broadcast_parsed_items(parsed_items)
    except asyncio.CancelledError:
        return
    except Exception:
        pass

    try:
        from watchfiles import awatch

        async for _changes in awatch(*watch_dirs, debounce=1500, recursive=False):
            try:
                parsed_items = await asyncio.to_thread(_scan_and_parse_once)
                await _broadcast_parsed_items(parsed_items)
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
    except asyncio.CancelledError:
        return
    except ImportError:
        while True:
            try:
                await asyncio.sleep(interval_seconds)
                parsed_items = await asyncio.to_thread(_scan_and_parse_once)
                await _broadcast_parsed_items(parsed_items)
            except asyncio.CancelledError:
                break
            except Exception:
                pass
