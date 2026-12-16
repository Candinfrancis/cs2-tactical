"""Pure-Python PNG radar collision mask for checking line-of-sight (no flashes through solid walls)."""

import struct
import zlib
from pathlib import Path
from typing import Optional

from app.tactical.radar import MAP_RADAR_META, resolve_radar_layer

RADARS_DIR = Path(__file__).resolve().parents[3] / "frontend" / "public" / "radars"

# Cached per map_slug: (width, height, bytearray of 0=solid/void, 1=open/walkable)
_WALKABLE_CACHE: dict[str, tuple[int, int, bytearray]] = {}


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _load_radar_mask(map_slug: str) -> Optional[tuple[int, int, bytearray]]:
    slug = map_slug.lower().strip()
    if slug in _WALKABLE_CACHE:
        return _WALKABLE_CACHE[slug]

    png_path = RADARS_DIR / f"{slug}.png"
    if not png_path.exists() and slug.endswith("_lower"):
        base_slug = slug[: -len("_lower")]
        png_path = RADARS_DIR / f"{base_slug}.png"
    if not png_path.exists():
        return None

    data = png_path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None

    pos = 8
    ihdr = b""
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = chunk
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break

    if len(ihdr) < 13:
        return None
    w, h, bit_depth, color_type = struct.unpack(">IIBB", ihdr[:10])
    if bit_depth != 8 or color_type not in (2, 6):
        return None

    bpp = 4 if color_type == 6 else 3
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    mask = bytearray(w * h)
    prev_row = bytearray(stride)
    idx = 0

    for y in range(h):
        ftype = raw[idx]
        idx += 1
        row = bytearray(raw[idx : idx + stride])
        idx += stride

        if ftype == 1:  # Sub
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:  # Up
            for i in range(stride):
                row[i] = (row[i] + prev_row[i]) & 0xFF
        elif ftype == 3:  # Average
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                up_left = prev_row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, up, up_left)) & 0xFF

        prev_row = row
        row_off = y * w
        try:
            import numpy as np

            arr = np.frombuffer(row, dtype=np.uint8).reshape(w, bpp)
            rgb_sum = arr[:, 0].astype(np.uint16) + arr[:, 1].astype(np.uint16) + arr[:, 2].astype(np.uint16)
            if bpp == 4:
                is_open_arr = ((arr[:, 3] > 40) & (rgb_sum > 55)).astype(np.uint8)
            else:
                is_open_arr = (rgb_sum > 55).astype(np.uint8)
            mask[row_off : row_off + w] = is_open_arr.tobytes()
        except Exception:
            for x in range(w):
                px = x * bpp
                r, g, b = row[px], row[px + 1], row[px + 2]
                a = row[px + 3] if bpp == 4 else 255
                is_open = 1 if (a > 40 and (r + g + b) > 55) else 0
                mask[row_off + x] = is_open

    _WALKABLE_CACHE[slug] = (w, h, mask)
    return _WALKABLE_CACHE[slug]


def is_line_clear_of_solids(
    map_slug: str,
    from_x: float,
    from_y: float,
    to_x: float,
    to_y: float,
    max_solid_ratio: float = 0.08,
    from_z: float | None = None,
    to_z: float | None = None,
) -> bool:
    """Checks if a 2D line (0..100% radar coords) avoids solid walls/void on the radar PNG."""
    if from_z is not None and to_z is not None:
        # Cross-level throw (e.g., Nuke Upper <-> Lower via vent/ramp) or large elevation delta
        lower_cfg = MAP_RADAR_META.get(map_slug.lower().strip(), {}).get("lower_level")
        if lower_cfg:
            thresh = float(lower_cfg["z_threshold"])
            if (from_z < thresh) != (to_z < thresh):
                return True
        if abs(float(from_z) - float(to_z)) > 220.0:
            return True

    layer_slug = resolve_radar_layer(map_slug, from_z)
    loaded = _load_radar_mask(layer_slug)
    if loaded is None:
        return True
    w, h, mask = loaded

    steps = max(12, int(max(abs(to_x - from_x), abs(to_y - from_y)) * 2.0))
    solid_hits = 0
    checked = 0
    # Skip the very first/last 5% endpoint pixels (thrower/target near wall edge)
    for s in range(1, steps):
        t = s / float(steps)
        if t < 0.06 or t > 0.94:
            continue
        rx = from_x + (to_x - from_x) * t
        ry = from_y + (to_y - from_y) * t
        px = max(0, min(w - 1, int((rx / 100.0) * (w - 1))))
        py = max(0, min(h - 1, int((ry / 100.0) * (h - 1))))
        checked += 1
        if mask[py * w + px] == 0:
            solid_hits += 1

    if checked == 0:
        return True
    return (solid_hits / float(checked)) <= max_solid_ratio
