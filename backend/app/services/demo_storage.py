import shutil
import sqlite3
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.demo_parser import DEMOS_DIR


def compress_demo_to_zst(
    raw_dem: Path,
    level: int = 12,
    delete_source: bool = True,
) -> Path:
    """Compresses a raw `.dem` file into `.dem.zst` using Python 3.14 stdlib zstd."""
    if raw_dem.suffix.lower() != ".dem":
        return raw_dem
    from compression import zstd  # Python 3.14+ stdlib

    target = raw_dem.with_suffix(".dem.zst")
    if not target.exists():
        tmp_target = raw_dem.with_suffix(".dem.zst.tmp")
        with raw_dem.open("rb") as src, zstd.open(tmp_target, "wb", level=level) as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        tmp_target.replace(target)
    if delete_source and target.exists() and target.stat().st_size > 0:
        raw_dem.unlink(missing_ok=True)
    return target


def apply_storage_policy(
    raw_path: Path,
    mode: str | None = None,
    is_pro: bool = False,
) -> dict[str, Any]:
    """Applies retention/compression policy (`compress_zst`, `db_only`, `keep_raw`) after a successful parse."""
    if mode:
        policy = mode.lower().strip()
    elif is_pro:
        policy = "db_only"
    else:
        policy = (settings.demo_storage_mode or "compress_zst").lower().strip()
    if not raw_path.exists():
        return {"policy": policy, "saved_mb": 0.0, "final_path": str(raw_path)}

    orig_bytes = raw_path.stat().st_size
    if policy == "db_only":
        raw_path.unlink(missing_ok=True)
        return {
            "policy": policy,
            "saved_mb": round(orig_bytes / (1024 * 1024), 2),
            "final_path": "",
        }
    if policy == "compress_zst" and raw_path.suffix.lower() == ".dem":
        compressed = compress_demo_to_zst(raw_path, level=12, delete_source=True)
        new_bytes = compressed.stat().st_size if compressed.exists() else orig_bytes
        return {
            "policy": policy,
            "saved_mb": round(max(0, orig_bytes - new_bytes) / (1024 * 1024), 2),
            "final_path": str(compressed),
        }
    return {"policy": policy, "saved_mb": 0.0, "final_path": str(raw_path)}


def get_demos_storage_summary() -> dict[str, Any]:
    """Reports disk usage across data/demos/ and data/demos/pro/."""
    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    pro_dir = DEMOS_DIR / "pro"
    pro_dir.mkdir(parents=True, exist_ok=True)

    raw_bytes = 0
    compressed_bytes = 0
    raw_count = 0
    compressed_count = 0
    mine_bytes = 0
    pro_bytes = 0

    for folder, is_pro in ((DEMOS_DIR, False), (pro_dir, True)):
        for p in folder.iterdir():
            if not p.is_file() or p.name.startswith("."):
                continue
            sz = p.stat().st_size
            if is_pro:
                pro_bytes += sz
            else:
                mine_bytes += sz
            if p.suffix.lower() == ".dem":
                raw_bytes += sz
                raw_count += 1
            elif p.suffix.lower() in (".zst", ".gz"):
                compressed_bytes += sz
                compressed_count += 1

    total_bytes = raw_bytes + compressed_bytes
    return {
        "storage_mode": settings.demo_storage_mode,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "mine_mb": round(mine_bytes / (1024 * 1024), 2),
        "pro_mb": round(pro_bytes / (1024 * 1024), 2),
        "raw_dem_count": raw_count,
        "raw_dem_mb": round(raw_bytes / (1024 * 1024), 2),
        "compressed_count": compressed_count,
        "compressed_mb": round(compressed_bytes / (1024 * 1024), 2),
        "estimated_reclaimable_mb": round((raw_bytes * 0.65) / (1024 * 1024), 2),
    }


def optimize_demos_storage(
    conn: sqlite3.Connection,
    action: str = "compress_zst",
) -> dict[str, Any]:
    """Batch-compresses raw `.dem` files, removes parsed `.dem` files (`db_only`), or compacts DB (`compact_db`)."""
    if action == "compact_db":
        from app.analytics.round_replay import compact_legacy_round_frames

        comp_res = compact_legacy_round_frames(conn)
        conn.commit()
        try:
            conn.execute("VACUUM")
        except Exception:
            pass
        return {
            "action": action,
            "processed_files": comp_res.get("compacted_rounds", 0),
            "compacted_rows": comp_res.get("compacted_rows", 0),
            "freed_mb": 0.0,
            "summary": get_demos_storage_summary(),
        }

    pro_dir = DEMOS_DIR / "pro"
    parsed_paths = {
        Path(str(r[0])).name
        for r in conn.execute("SELECT demo_path FROM matches WHERE demo_path != ''").fetchall()
    }
    freed_bytes = 0
    processed = 0

    for folder in (DEMOS_DIR, pro_dir):
        if not folder.exists():
            continue
        for p in list(folder.glob("*.dem")):
            orig = p.stat().st_size
            if action == "db_only":
                if p.name in parsed_paths or p.with_suffix(".dem.zst").exists():
                    p.unlink(missing_ok=True)
                    freed_bytes += orig
                    processed += 1
            else:
                out = compress_demo_to_zst(p, level=12, delete_source=True)
                new_sz = out.stat().st_size if out.exists() else orig
                freed_bytes += max(0, orig - new_sz)
                processed += 1

    return {
        "action": action,
        "processed_files": processed,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "summary": get_demos_storage_summary(),
    }
