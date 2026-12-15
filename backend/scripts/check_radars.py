"""CLI script to verify radar PNGs, callouts, and demo coordinate alignment."""

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import get_db
from app.tactical.radar_validator import validate_demo_file_alignment, validate_radars_from_db


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate CS2 radar overviews and coordinate alignment.")
    parser.add_argument("--demo", type=Path, default=None, help="Optional .dem/.dem.zst file to check raw alignment.")
    args = parser.parse_args()

    if args.demo:
        res = validate_demo_file_alignment(args.demo)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("status") != "MISALIGNED" else 1

    with get_db() as conn:
        report = validate_radars_from_db(conn)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
