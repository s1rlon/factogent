"""Stdlib top-down schematic PNG renderer for observe_map payloads (#736).

100% Python stdlib (``zlib`` + ``struct`` + ``base64``) — zero Pillow /
external deps, so the renderer works everywhere ``factorio-mcp/`` runs and
``run-monitor/`` can import ``render_schematic_png`` directly for a live map
image. Consumes the FoW-gated ``observe_map`` payload (#734, #66 3-tier
visibility) — charted-only by construction, no god-view, no duplicate Lua
terrain scanner.

Deterministic: same payload in → same PNG bytes out (fixed zlib level, no
clock / randomness / dict-order dependence in the draw path).
"""

from __future__ import annotations

import base64
import math
import struct
import zlib

__all__ = [
    "TILE_PX",
    "MARGIN_PX",
    "render_schematic_png",
    "encode_png_base64",
]

# Canvas geometry (plan #736): 16 px/tile + 24 px coordinate margin.
# radius=10 -> 21x21 tiles -> 360x360; radius=16 -> 33x33 -> 552x552.
TILE_PX = 16
MARGIN_PX = 24

# --- palette (plan #736 "Color & symbol layers") --------------------------
FOG = (20, 20, 24)  # "uncharted" ?? — solid near-black
WALKABLE = (45, 51, 40)  # ..
WATER = (31, 78, 121)  # ~~
BLOCKED = (38, 38, 43)  # xx (tile_blocks_player; plan lists no color)
CLIFF = (92, 70, 50)  # ##
TREE = (46, 107, 52)  # TT
ROCK = (110, 106, 99)  # RR

ORE_COLORS = {
    "Fe": (70, 130, 180),  # iron-ore — steel blue
    "Cu": (200, 113, 55),  # copper-ore — orange-copper
    "Co": (64, 64, 64),  # coal — dark charcoal
    "St": (210, 180, 140),  # stone — tan
    "Ur": (102, 204, 51),  # uranium-ore — lime green
    "Oi": (176, 63, 176),  # crude-oil — magenta
    "Or": (138, 127, 157),  # other resources — muted violet
}

# Grid codes that are terrain/markers, never entities — their first letter
# must not leak into the single-letter entity palette (Fe -> F furnace,
# Ur -> U underground, ...).
_NON_ENTITY_CODES = frozenset(
    {"??", "..", "~~", "xx", "##", "TT", "RR", "**", "oo", "@@"}
    | set(ORE_COLORS)
)

# Entity fills keyed by observe_map grid code prefix. Two-letter codes are
# checked first (Pi/Pg/Sp/Wa/Bo/Se/Op/Tu/Gh); single letters cover the
# indexed families (M#/F#/A#/C#/L#/P#/E#) plus B/U/I.
ENTITY_COLORS = {
    "Pi": (119, 153, 170),
    "Pg": (102, 136, 153),
    "Sp": (102, 153, 187),
    "Wa": (136, 136, 136),
    "Bo": (119, 119, 119),
    "Se": (153, 153, 153),
    "Op": (34, 170, 170),
    "Tu": (170, 34, 34),
    "Gh": (90, 90, 98),  # ghost: outline-only (no fill)
    "B": (85, 119, 153),  # transport belt — slate blue
    "U": (68, 102, 136),  # underground belt
    "I": (204, 136, 68),  # inserter — amber
    "M": (221, 170, 34),  # mining drill — gold
    "F": (187, 68, 34),  # furnace — rust
    "A": (51, 102, 204),  # assembling machine / silo — blue
    "C": (136, 102, 68),  # container / wagon — brown
    "L": (153, 68, 204),  # lab — purple
    "P": (204, 204, 68),  # electric pole — yellow
    "E": (136, 119, 102),  # everything else — neutral
}
GHOST_OUTLINE = (140, 140, 150)
ENTITY_BORDER = (12, 12, 16)
ARROW_WHITE = (240, 240, 240)

PILE_YELLOW = (255, 210, 63)  # ** ground pile diamond
AGENT_CYAN = (0, 229, 255)  # @@ circle + crosshair ticks
AGENT_TICK_DARK = (0, 120, 140)
PORT_GREEN = (34, 221, 68)  # connected drop_target
PORT_RED = (238, 34, 51)  # uncovered ground spill / oo
PORT_RING = (12, 12, 16)

GRID_LINE = (16, 16, 20)
MARGIN_BG = (16, 16, 20)
LABEL_COLOR = (184, 184, 192)

# --- 3x5 bitmap font: digits 0-9 and "-" (plan #736) ----------------------
FONT = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "011", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "-": ("000", "000", "111", "000", "000"),
}
GLYPH_W = 3
GLYPH_H = 5
GLYPH_GAP = 1

# Factorio cardinal direction names -> grid arrow chars (legend-driven
# miner arrows; non-cardinal facings skip the arrow).
_DIR_CHARS = {"north": "^", "east": ">", "south": "v", "west": "<"}


# --- low-level drawing primitives -----------------------------------------
def _set_px(buf: bytearray, w: int, h: int, x: int, y: int,
           color: tuple[int, int, int]) -> None:
    if 0 <= x < w and 0 <= y < h:
        off = (y * w + x) * 3
        buf[off] = color[0]
        buf[off + 1] = color[1]
        buf[off + 2] = color[2]


def _fill_rect(buf: bytearray, w: int, h: int, x0: int, y0: int,
               x1: int, y1: int, color: tuple[int, int, int]) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            _set_px(buf, w, h, x, y, color)


def _fill_disk(buf: bytearray, w: int, h: int, cx: int, cy: int,
               r: int, color: tuple[int, int, int]) -> None:
    r2 = r * r
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r2:
                _set_px(buf, w, h, cx + dx, cy + dy, color)


def _fill_ring(buf: bytearray, w: int, h: int, cx: int, cy: int,
               r_in: int, r_out: int,
               color: tuple[int, int, int]) -> None:
    ro2 = r_out * r_out
    ri2 = r_in * r_in
    for dy in range(-r_out, r_out + 1):
        for dx in range(-r_out, r_out + 1):
            d2 = dx * dx + dy * dy
            if ri2 < d2 <= ro2:
                _set_px(buf, w, h, cx + dx, cy + dy, color)


def _fill_triangle(buf: bytearray, w: int, h: int,
                   ax: int, ay: int, bx: int, by: int,
                   cx: int, cy: int,
                   color: tuple[int, int, int]) -> None:
    x_lo = max(min(ax, bx, cx), 0)
    x_hi = min(max(ax, bx, cx), w - 1)
    y_lo = max(min(ay, by, cy), 0)
    y_hi = min(max(ay, by, cy), h - 1)
    for py in range(y_lo, y_hi + 1):
        for px in range(x_lo, x_hi + 1):
            d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
            d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
            d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
            if not ((d1 < 0 or d2 < 0 or d3 < 0)
                    and (d1 > 0 or d2 > 0 or d3 > 0)):
                _set_px(buf, w, h, px, py, color)


def _draw_text(buf: bytearray, w: int, h: int, x0: int, y0: int,
               text: str, color: tuple[int, int, int]) -> None:
    x = x0
    for ch in text:
        glyph = FONT.get(ch)
        if glyph is not None:
            for row_i, row in enumerate(glyph):
                for col_i, bit in enumerate(row):
                    if bit == "1":
                        _set_px(buf, w, h, x + col_i, y0 + row_i, color)
        x += GLYPH_W + GLYPH_GAP


def _text_width(text: str) -> int:
    if not text:
        return 0
    return len(text) * (GLYPH_W + GLYPH_GAP) - GLYPH_GAP


def _dim(color: tuple[int, int, int]) -> tuple[int, int, int]:
    """Charted-fog variant: 2/3 color + 1/3 fog (desaturated + darkened)."""
    return tuple((2 * c + f) // 3 for c, f in zip(color, FOG))  # type: ignore


# --- PNG encoding (stdlib struct + zlib; plan #736) ------------------------
def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def _encode_png_rgb(width: int, height: int, raw: bytes) -> bytes:
    """24-bit RGB PNG: IHDR + one zlib IDAT (filter 0 rows) + IEND."""
    stride = width * 3
    scanlines = bytearray()
    for y in range(height):
        scanlines.append(0)  # filter type: none
        scanlines += raw[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 9))
        + _png_chunk(b"IEND", b"")
    )


def encode_png_base64(png: bytes) -> str:
    """Base64 for the MCP image content block (stdlib base64)."""
    return base64.b64encode(png).decode("ascii")


# --- payload parsing --------------------------------------------------------
def _parse_grid(payload: dict) -> tuple[dict[tuple[int, int], str],
                                        int, int, int, int]:
    """{(tx, ty): 2-char code} + bounds from the observe_map payload.

    Data rows are ``<y label>| <cells>`` (cells joined by single spaces);
    x-header rows carry no ``|`` and are skipped. Raises ValueError on a
    shape the renderer cannot honor (fail-closed caller contract).
    """
    bounds = payload.get("bounds")
    if not isinstance(bounds, dict):
        raise ValueError("missing bounds")
    try:
        x_min = int(bounds["x_min"])
        x_max = int(bounds["x_max"])
        y_min = int(bounds["y_min"])
        y_max = int(bounds["y_max"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("malformed bounds") from exc
    if x_max < x_min or y_max < y_min:
        raise ValueError("inverted bounds")
    rows = payload.get("grid")
    if not isinstance(rows, list):
        raise ValueError("missing grid")
    n_x = x_max - x_min + 1
    cells: dict[tuple[int, int], str] = {}
    seen_ys: set[int] = set()
    for row in rows:
        if not isinstance(row, str) or "|" not in row:
            continue  # x-header row(s)
        label, _, rest = row.partition("|")
        try:
            ty = int(label.strip())
        except ValueError as exc:
            raise ValueError("malformed row label") from exc
        if not y_min <= ty <= y_max:
            raise ValueError("row outside bounds")
        if ty in seen_ys:
            raise ValueError("duplicate row label")
        seen_ys.add(ty)
        parts = rest.split()
        if len(parts) != n_x:
            raise ValueError("row width mismatch")
        for i, code in enumerate(parts):
            cells[(x_min + i, ty)] = code[:2]
    if len(seen_ys) != y_max - y_min + 1:
        raise ValueError("row count mismatch")
    return cells, x_min, x_max, y_min, y_max


def _legend_index(legend: object) -> tuple[dict[str, str], dict[str, bool]]:
    """{entity id: direction char} + {entity id: is_charted} from legend."""
    dirs: dict[str, str] = {}
    charted: dict[str, bool] = {}
    if not isinstance(legend, list):
        return dirs, charted
    for row in legend:
        if not isinstance(row, dict):
            continue
        ent_id = row.get("id")
        if not isinstance(ent_id, str) or not ent_id:
            continue
        direction = row.get("direction")
        if isinstance(direction, str) and direction in _DIR_CHARS:
            dirs[ent_id] = _DIR_CHARS[direction]
        charted[ent_id] = row.get("visibility") == "charted"
    return dirs, charted


def _entity_fill(code: str) -> tuple[int, int, int] | None:
    two = code[:2]
    if two in ENTITY_COLORS:
        return ENTITY_COLORS[two]
    if code in _NON_ENTITY_CODES:
        return None
    one = code[:1]
    if one in ENTITY_COLORS:
        return ENTITY_COLORS[one]
    return None


def _arrow_for(code: str, ent_id_dirs: dict[str, str]) -> str | None:
    """Grid-carried arrow (B/U/I + ^>v<) else legend direction (miners)."""
    if code[:1] in "BUI" and code[1:2] in "^>v<":
        return code[1:2]
    if code[:1] == "M":
        return ent_id_dirs.get(code)
    return None


# --- layer draws -------------------------------------------------------------
def _tile_origin(x_min: int, tx: int, y_min: int, ty: int) -> tuple[int, int]:
    return (MARGIN_PX + (tx - x_min) * TILE_PX,
            MARGIN_PX + (ty - y_min) * TILE_PX)


def _draw_terrain(buf: bytearray, w: int, h: int,
                  cells: dict[tuple[int, int], str],
                  x_min: int, y_min: int) -> None:
    for (tx, ty), code in cells.items():
        ox, oy = _tile_origin(x_min, tx, y_min, ty)
        if code == "??":
            color = FOG
        elif code == "..":
            color = WALKABLE
        elif code == "~~":
            color = WATER
        elif code == "xx":
            color = BLOCKED
        elif code == "##":
            color = CLIFF
        elif code == "TT":
            color = TREE
        elif code == "RR":
            color = ROCK
        elif code in ORE_COLORS:
            color = ORE_COLORS[code]
        elif code in ("**", "oo", "@@", "Gh"):
            # Marker/ghost tiles sit on walkable ground — observe_map never
            # emits these codes on uncharted tiles, so paint WALKABLE
            # underneath instead of leaving the FOG canvas showing (review
            # #937 nit 2).
            color = WALKABLE
        else:
            color = None  # entities / unknown: base + overlay
        if color is None:
            continue
        _fill_rect(buf, w, h, ox, oy, ox + TILE_PX - 1,
                   oy + TILE_PX - 1, color)


def _miner_arrow_cells(cells: dict[tuple[int, int], str],
                       ent_dirs: dict[str, str]) -> set[tuple[int, int]]:
    """Cells that carry a white arrow: B/U/I every cell, M# top-left only.

    Legend-direction miners are multi-tile; one arrow per drill reads better
    than one per footprint tile, so keep only the top-left (min y, then x).
    """
    arrow_cells: set[tuple[int, int]] = set()
    by_code: dict[str, list[tuple[int, int]]] = {}
    for (tx, ty), code in cells.items():
        if _arrow_for(code, ent_dirs) is None:
            continue
        if code[:1] == "M":
            by_code.setdefault(code, []).append((tx, ty))
        else:
            arrow_cells.add((tx, ty))
    for tiles in by_code.values():
        tiles.sort(key=lambda t: (t[1], t[0]))
        arrow_cells.add(tiles[0])
    return arrow_cells


def _draw_entity_cells(buf: bytearray, w: int, h: int,
                       cells: dict[tuple[int, int], str],
                       x_min: int, y_min: int,
                       ent_dirs: dict[str, str],
                       ent_charted: dict[str, bool],
                       arrow_cells: set[tuple[int, int]]) -> None:
    """Entity fills + footprint edges + white direction arrows."""
    for (tx, ty), code in sorted(cells.items()):
        fill = _entity_fill(code)
        if fill is None:
            continue
        ox, oy = _tile_origin(x_min, tx, y_min, ty)
        ent_id = code
        if ent_charted.get(ent_id):
            fill = _dim(fill)
        if code[:2] != "Gh":
            _fill_rect(buf, w, h, ox, oy, ox + TILE_PX - 1,
                       oy + TILE_PX - 1, fill)
        # 1px footprint edge wherever the neighbour code differs.
        for dx, dy, x0, y0, x1, y1 in (
            (-1, 0, ox, oy, ox, oy + TILE_PX - 1),
            (1, 0, ox + TILE_PX - 1, oy, ox + TILE_PX - 1,
             oy + TILE_PX - 1),
            (0, -1, ox, oy, ox + TILE_PX - 1, oy),
            (0, 1, ox, oy + TILE_PX - 1, ox + TILE_PX - 1,
             oy + TILE_PX - 1),
        ):
            neighbour = cells.get((tx + dx, ty + dy))
            if neighbour != code:
                _fill_rect(buf, w, h, x0, y0, x1, y1,
                           GHOST_OUTLINE if code[:2] == "Gh"
                           else ENTITY_BORDER)
        if (tx, ty) not in arrow_cells:
            continue
        arrow = _arrow_for(code, ent_dirs)
        if arrow is None:
            continue
        cx, cy = ox + TILE_PX // 2, oy + TILE_PX // 2
        if arrow == ">":
            tri = ((cx + 4, cy), (cx - 3, cy - 4), (cx - 3, cy + 4))
        elif arrow == "<":
            tri = ((cx - 4, cy), (cx + 3, cy - 4), (cx + 3, cy + 4))
        elif arrow == "^":
            tri = ((cx, cy - 4), (cx - 4, cy + 3), (cx + 4, cy + 3))
        else:  # "v"
            tri = ((cx, cy + 4), (cx - 4, cy - 3), (cx + 4, cy - 3))
        _fill_triangle(buf, w, h, tri[0][0], tri[0][1], tri[1][0],
                       tri[1][1], tri[2][0], tri[2][1], ARROW_WHITE)


def _draw_rulers(buf: bytearray, w: int, h: int,
                 x_min: int, x_max: int, y_min: int, y_max: int) -> None:
    y_top = (MARGIN_PX - GLYPH_H) // 2
    for tx in range(x_min, x_max + 1):
        label = str(tx)
        ox, _ = _tile_origin(x_min, tx, y_min, 0)
        x0 = ox + (TILE_PX - _text_width(label)) // 2
        _draw_text(buf, w, h, max(x0, 0), y_top, label, LABEL_COLOR)
    for ty in range(y_min, y_max + 1):
        label = str(ty)
        _, oy = _tile_origin(x_min, x_min, y_min, ty)
        x0 = MARGIN_PX - 2 - _text_width(label)
        y0 = oy + (TILE_PX - GLYPH_H) // 2
        _draw_text(buf, w, h, max(x0, 0), y0, label, LABEL_COLOR)


def _draw_piles(buf: bytearray, w: int, h: int, cells: dict,
                x_min: int, y_min: int) -> None:
    for (tx, ty), code in cells.items():
        if code != "**":
            continue
        ox, oy = _tile_origin(x_min, tx, y_min, ty)
        cx, cy = ox + TILE_PX // 2, oy + TILE_PX // 2
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                if abs(dx) + abs(dy) <= 3:
                    _set_px(buf, w, h, cx + dx, cy + dy, PILE_YELLOW)


def _draw_agent(buf: bytearray, w: int, h: int, cells: dict,
                x_min: int, y_min: int) -> None:
    for (tx, ty), code in cells.items():
        if code != "@@":
            continue
        ox, oy = _tile_origin(x_min, tx, y_min, ty)
        cx, cy = ox + TILE_PX // 2, oy + TILE_PX // 2
        _fill_disk(buf, w, h, cx, cy, 4, AGENT_CYAN)
        _fill_ring(buf, w, h, cx, cy, 4, 5, AGENT_TICK_DARK)
        for d in (6, 7, 8):
            _set_px(buf, w, h, cx + d, cy, AGENT_CYAN)
            _set_px(buf, w, h, cx - d, cy, AGENT_CYAN)
            _set_px(buf, w, h, cx, cy + d, AGENT_CYAN)
            _set_px(buf, w, h, cx, cy - d, AGENT_CYAN)


def _draw_port_dots(buf: bytearray, w: int, h: int, cells: dict,
                    legend: object, x_min: int, y_min: int,
                    x_max: int, y_max: int) -> None:
    dots: dict[tuple[int, int], tuple[int, int, int]] = {}
    for (tx, ty), code in cells.items():
        if code == "oo":
            dots[(tx, ty)] = PORT_RED
    if isinstance(legend, list):
        for row in legend:
            if not isinstance(row, dict):
                continue
            drop = row.get("drop_target")
            pos = row.get("drop_position")
            if not isinstance(pos, dict) or not isinstance(drop, (dict, str)):
                continue
            if drop != "ground" and not isinstance(drop, dict):
                continue
            try:
                px, py = pos["x"], pos["y"]
                if isinstance(px, bool) or isinstance(py, bool):
                    continue
                # drop_position is a float MapPosition (tile + 0.5): floor
                # exactly like observe_map.lua:544 — int() truncates toward
                # zero and misplaces negative-fractional drops (review #937).
                tx = math.floor(px)
                ty = math.floor(py)
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if not (x_min <= tx <= x_max and y_min <= ty <= y_max):
                continue
            dots[(tx, ty)] = PORT_GREEN if isinstance(drop, dict) else PORT_RED
    for (tx, ty), color in sorted(dots.items()):
        ox, oy = _tile_origin(x_min, tx, y_min, ty)
        cx, cy = ox + TILE_PX // 2, oy + TILE_PX // 2
        _fill_disk(buf, w, h, cx, cy, 3, color)
        _fill_ring(buf, w, h, cx, cy, 3, 4, PORT_RING)


# --- public entry point ------------------------------------------------------
def render_schematic_png(map_payload: dict) -> bytes:
    """Rasterize an ``observe_map`` payload into deterministic PNG bytes.

    Raises ``ValueError`` on payloads whose shape the renderer cannot honor;
    callers fail closed (no broken image block).
    """
    if not isinstance(map_payload, dict):
        raise ValueError("payload must be a dict")
    cells, x_min, x_max, y_min, y_max = _parse_grid(map_payload)
    n_x = x_max - x_min + 1
    n_y = y_max - y_min + 1
    width = MARGIN_PX + n_x * TILE_PX
    height = MARGIN_PX + n_y * TILE_PX
    buf = bytearray(width * height * 3)
    _fill_rect(buf, width, height, 0, 0, width - 1, height - 1, MARGIN_BG)
    # Tile area starts as fog; painted tiles overwrite below.
    _fill_rect(buf, width, height, MARGIN_PX, MARGIN_PX,
               width - 1, height - 1, FOG)

    _draw_terrain(buf, width, height, cells, x_min, y_min)
    # Gridlines: 1px at every tile boundary (top/left edges + far edge).
    for i in range(n_x + 1):
        gx = min(MARGIN_PX + i * TILE_PX, width - 1)
        for gy in range(MARGIN_PX, height):
            _set_px(buf, width, height, gx, gy, GRID_LINE)
    for j in range(n_y + 1):
        gy = min(MARGIN_PX + j * TILE_PX, height - 1)
        for gx in range(MARGIN_PX, width):
            _set_px(buf, width, height, gx, gy, GRID_LINE)

    _draw_rulers(buf, width, height, x_min, x_max, y_min, y_max)
    ent_dirs, ent_charted = _legend_index(map_payload.get("legend"))
    arrow_cells = _miner_arrow_cells(cells, ent_dirs)
    _draw_entity_cells(buf, width, height, cells, x_min, y_min,
                       ent_dirs, ent_charted, arrow_cells)
    _draw_piles(buf, width, height, cells, x_min, y_min)
    _draw_agent(buf, width, height, cells, x_min, y_min)
    _draw_port_dots(buf, width, height, cells, map_payload.get("legend"),
                    x_min, y_min, x_max, y_max)
    return _encode_png_rgb(width, height, bytes(buf))