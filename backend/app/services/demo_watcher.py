import asyncio
from pathlib import Path

from app.config import settings
from app.db import get_db
from app.models import WsEvent
from app.services.demo_parser import DEMOS_DIR, parse_demo_file
from app.ws import ws_manager


PRO_DEMOS_DIR = DEMOS_DIR / "pro"
_seen_files: set[tuple[str, int]] = set()


def _scan_and_parse_once() -> list[dict[str, object]]:
    """Checks data/demos/, data/demos/pro/, and optional DEMOS_WATCH_DIR for new .dem/.dem.gz files."""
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
        for pattern in ("*.dem", "*.dem.gz"):
            for fpath in folder.glob(pattern):
                if not fpath.is_file():
                    continue
                sig = (str(fpath.resolve()), fpath.stat().st_size)
                if sig in _seen_files:
                    continue
                _seen_files.add(sig)

                # Ensure file is inside DEMOS_DIR or pass full path via copy if external
                target_name = fpath.name
                if fpath.parent != DEMOS_DIR:
                    dest = DEMOS_DIR / fpath.name
                    if not dest.exists():
                        dest.write_bytes(fpath.read_bytes())

                with get_db() as conn:
                    res = parse_demo_file(
                        conn,
                        filename=target_name,
                        target_player_name=settings.faceit_nickname or None,
                        mode=mode,
                    )
                if res.get("status") == "parsed":
                    results.append(res)
    return results


async def demo_watcher_loop(interval_seconds: int = 15) -> None:
    """Background loop that auto-parses any newly dropped .dem/.dem.gz files."""
    while True:
        try:
            parsed_items = await asyncio.to_thread(_scan_and_parse_once)
            for item in parsed_items:
                await ws_manager.broadcast(
                    WsEvent(
                        type="COMMAND_RESULT",
                        payload={
                            "intent": "UNKNOWN",
                            "message_pt": f"[Auto-Watcher] {item.get('message_pt', 'Demo analisada!')}",
                        },
                    )
                )
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(interval_seconds)
