"""Compact 2D world-viewport projection for the run-monitor HTML5 canvas."""

from __future__ import annotations

import math
from typing import Any

MAX_VIEWPORT_ENTITIES = 1500
MAX_VIEWPORT_PATCHES = 96
MAX_TRAIL_POINTS = 80
TRAIL_MIN_STEP = 0.5
VIEWPORT_RADIUS = 128

_SKIP_ENTITY_NAMES = frozenset({"character", "item-on-ground"})
INVENTORY_ENTITY_TYPES = frozenset({
    "container",
    "logistic-container",
    "infinity-container",
    "linked-container",
    "assembling-machine",
    "furnace",
    "lab",
    "boiler",
    "burner-generator",
    "mining-drill",
    "reactor",
    "fusion-reactor",
    "rocket-silo",
    "cargo-landing-pad",
    "space-platform-hub",
    "agricultural-tower",
})
_BURNER_INSERTER_NAMES = frozenset({"burner-inserter"})
_DIR_TO_DEG = {
    "north": 0,
    "northeast": 45,
    "east": 90,
    "southeast": 135,
    "south": 180,
    "southwest": 225,
    "west": 270,
    "northwest": 315,
}


def _accumulate_stacks(totals: dict[str, int], stacks: Any) -> None:
    if not isinstance(stacks, list):
        return
    for stack in stacks:
        if not isinstance(stack, dict):
            continue
        iname = stack.get("name")
        cnt = _inum(stack.get("count"), 0)
        if isinstance(iname, str) and iname and cnt > 0:
            totals[iname] = totals.get(iname, 0) + cnt


def _extract_belt_contents(raw: Any) -> list[dict[str, Any]]:
    """Summarize observe belt_contents into [{name, count}, ...] sorted by count desc.

    Matches live mod observe_entity_detail.lua shape:
    ``{"lanes": [{"index": 1, "side": "left", "items": [{"name", "count"}]}],
       "total": [{"name", "count"}]}``.
    """
    if not isinstance(raw, dict):
        return []
    totals: dict[str, int] = {}
    if isinstance(raw.get("total"), list) and raw["total"]:
        _accumulate_stacks(totals, raw["total"])
    elif isinstance(raw.get("lanes"), list):
        for lane in raw["lanes"]:
            if isinstance(lane, dict):
                _accumulate_stacks(totals, lane.get("items"))
            elif isinstance(lane, list):
                _accumulate_stacks(totals, lane)
    elif isinstance(raw.get("items"), list):
        _accumulate_stacks(totals, raw["items"])
    if not totals:
        return []
    return [
        {"name": k, "count": v}
        for k, v in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    ]


def _fnum(value: Any, default: float = 0.0) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return default


def _inum(value: Any, default: int = 0) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    return default


def _footprint(row: dict[str, Any]) -> tuple[float, float]:
    tw = _fnum(row.get("tile_width"), 0.0)
    th = _fnum(row.get("tile_height"), 0.0)
    if tw > 0.0 and th > 0.0:
        return round(tw, 2), round(th, 2)
    cbox = row.get("collision_box")
    if isinstance(cbox, dict):
        lt = cbox.get("left_top")
        rb = cbox.get("right_bottom")
        if isinstance(lt, dict) and isinstance(rb, dict):
            w = max(0.6, _fnum(rb.get("x")) - _fnum(lt.get("x")))
            h = max(0.6, _fnum(rb.get("y")) - _fnum(lt.get("y")))
            return round(w, 2), round(h, 2)
    return 1.0, 1.0


def _direction_deg(raw: Any) -> int | None:
    if isinstance(raw, str):
        return _DIR_TO_DEG.get(raw.strip().lower())
    if isinstance(raw, int) and not isinstance(raw, bool):
        # Factorio 2.x defines.direction is 16-way (0=N, 4=E, 8=S, 12=W).
        if 0 <= raw <= 15:
            return int(round((raw / 16.0) * 360.0)) % 360
    return None


def extract_viewport_entities(
    observe: dict[str, Any] | None,
    *,
    center_x: float = 0.0,
    center_y: float = 0.0,
    limit: int = MAX_VIEWPORT_ENTITIES,
) -> list[dict[str, Any]]:
    """Project observe entities into compact, bounded canvas rows."""
    if not isinstance(observe, dict):
        return []
    raw_list = observe.get("entities")
    if not isinstance(raw_list, list):
        return []

    rows: list[tuple[float, str, dict[str, Any]]] = []
    for ent in raw_list:
        if not isinstance(ent, dict):
            continue
        name = ent.get("name")
        if not isinstance(name, str) or not name or name in _SKIP_ENTITY_NAMES:
            continue
        pos = ent.get("position")
        if not isinstance(pos, dict) or "x" not in pos or "y" not in pos:
            continue
        ex = round(_fnum(pos.get("x")), 2)
        ey = round(_fnum(pos.get("y")), 2)
        w, h = _footprint(ent)
        is_ghost = bool(ent.get("ghost")) or name in ("entity-ghost", "tile-ghost")
        ghost_name = ent.get("ghost_name") if isinstance(ent.get("ghost_name"), str) else None
        display_name = ghost_name if (is_ghost and ghost_name) else name

        item: dict[str, Any] = {
            "name": display_name,
            "type": ent.get("type") if isinstance(ent.get("type"), str) else "",
            "x": ex,
            "y": ey,
            "w": w,
            "h": h,
        }
        deg = _direction_deg(ent.get("direction"))
        if deg is not None:
            item["dir"] = deg
        if is_ghost:
            item["ghost"] = True
        status = ent.get("status")
        if isinstance(status, str) and status:
            item["status"] = status
        recipe = ent.get("recipe")
        if isinstance(recipe, str) and recipe:
            item["recipe"] = recipe
        unit_no = ent.get("unit_number")
        if isinstance(unit_no, int) and not isinstance(unit_no, bool):
            item["unit_number"] = unit_no
        if not is_ghost and (
            item["type"] in INVENTORY_ENTITY_TYPES
            or display_name in _BURNER_INSERTER_NAMES
        ):
            item["has_inv"] = True
        belt_items = _extract_belt_contents(ent.get("belt_contents"))
        if belt_items:
            item["belt_contents"] = belt_items

        dist2 = (ex - center_x) ** 2 + (ey - center_y) ** 2
        rows.append((dist2, display_name, item))

    rows.sort(key=lambda r: (r[0], r[1], r[2]["x"], r[2]["y"]))
    return [r[2] for r in rows[:limit]]


def extract_viewport_patches(
    patches: list[dict[str, Any]] | None,
    *,
    limit: int = MAX_VIEWPORT_PATCHES,
) -> list[dict[str, Any]]:
    """Normalize macro resource/water patches from find_patches."""
    if not isinstance(patches, list):
        return []
    out: list[dict[str, Any]] = []
    for row in patches:
        if not isinstance(row, dict):
            continue
        kind = row.get("kind")
        kind_str = kind if isinstance(kind, str) and kind else "resources"
        name = row.get("name")
        if (not isinstance(name, str) or not name) and kind_str == "water":
            name = "water"
        if not isinstance(name, str) or not name:
            continue
        pos = row.get("centroid") or row.get("position")
        if not isinstance(pos, dict) or "x" not in pos or "y" not in pos:
            continue
        entry: dict[str, Any] = {
            "kind": kind_str,
            "name": name,
            "x": round(_fnum(pos.get("x")), 1),
            "y": round(_fnum(pos.get("y")), 1),
            "tile_count": _inum(row.get("tile_count"), 0),
        }
        bbox = row.get("bbox")
        if isinstance(bbox, dict):
            lt = bbox.get("left_top")
            rb = bbox.get("right_bottom")
            if isinstance(lt, dict) and isinstance(rb, dict):
                entry["bbox"] = {
                    "min_x": round(_fnum(lt.get("x")), 1),
                    "min_y": round(_fnum(lt.get("y")), 1),
                    "max_x": round(_fnum(rb.get("x")), 1),
                    "max_y": round(_fnum(rb.get("y")), 1),
                }
        amt = row.get("total_amount")
        if isinstance(amt, (int, float)) and not isinstance(amt, bool) and amt > 0:
            entry["total_amount"] = int(amt)
        out.append(entry)
        if len(out) >= limit:
            break
    return out


def update_trail(
    trail: list[dict[str, float]],
    position: dict[str, Any] | None,
    *,
    max_points: int = MAX_TRAIL_POINTS,
    min_step: float = TRAIL_MIN_STEP,
) -> list[dict[str, float]]:
    """Append agent position to a bounded breadcrumb ring buffer."""
    if not isinstance(position, dict) or "x" not in position or "y" not in position:
        return trail
    px = round(_fnum(position.get("x")), 2)
    py = round(_fnum(position.get("y")), 2)
    if trail:
        last = trail[-1]
        if math.hypot(px - last["x"], py - last["y"]) < min_step:
            return trail
    trail.append({"x": px, "y": py})
    if len(trail) > max_points:
        del trail[: len(trail) - max_points]
    return trail


def empty_viewport() -> dict[str, Any]:
    """Return an empty viewport snapshot structure before first poll."""
    return {
        "surface": "nauvis",
        "surfaces": [],
        "radius": VIEWPORT_RADIUS,
        "agent": None,
        "entities": [],
        "patches": [],
        "trail": [],
    }


def build_viewport(
    state: dict[str, Any] | None,
    agent_info: dict[str, Any],
    observe: dict[str, Any] | None,
    patches: list[dict[str, Any]] | None,
    trail: list[dict[str, float]],
) -> dict[str, Any]:
    """Build the JSON-serializable viewport payload for /api/snapshot."""
    surface = "nauvis"
    surfaces: list[str] = []
    if isinstance(state, dict):
        raw_agent = state.get("agent")
        if isinstance(raw_agent, dict) and isinstance(raw_agent.get("surface"), str):
            surface = raw_agent["surface"]
        raw_surfaces = state.get("surfaces")
        if isinstance(raw_surfaces, list):
            for s in raw_surfaces:
                if isinstance(s, dict) and isinstance(s.get("name"), str):
                    surfaces.append(s["name"])
                elif isinstance(s, str):
                    surfaces.append(s)

    pos = agent_info.get("position") if isinstance(agent_info, dict) else None
    cx = _fnum(pos.get("x"), 0.0) if isinstance(pos, dict) else 0.0
    cy = _fnum(pos.get("y"), 0.0) if isinstance(pos, dict) else 0.0

    agent_view = None
    if isinstance(pos, dict):
        moving = agent_info.get("moving")
        mining = agent_info.get("mining")
        agent_view = {
            "x": round(cx, 2),
            "y": round(cy, 2),
            "moving": bool(isinstance(moving, dict) and moving.get("active")),
            "goal": moving.get("goal") if isinstance(moving, dict) else None,
            "mining": mining.get("name") if isinstance(mining, dict) else None,
        }

    entities = extract_viewport_entities(observe, center_x=cx, center_y=cy)
    obs_radius = observe.get("radius") if isinstance(observe, dict) else None
    radius = (
        int(obs_radius)
        if isinstance(obs_radius, (int, float)) and not isinstance(obs_radius, bool) and obs_radius > 0
        else VIEWPORT_RADIUS
    )
    out: dict[str, Any] = {
        "surface": surface,
        "surfaces": surfaces,
        "radius": radius,
        "agent": agent_view,
        "entities": entities,
        "patches": extract_viewport_patches(patches),
        "trail": [dict(pt) for pt in trail],
    }
    if isinstance(observe, dict):
        raw_total = observe.get("total")
        if isinstance(raw_total, int) and not isinstance(raw_total, bool) and raw_total >= len(entities):
            out["total_entities"] = raw_total
        if bool(observe.get("truncated")) or (
            isinstance(raw_total, int) and not isinstance(raw_total, bool) and raw_total > len(entities)
        ):
            out["truncated"] = True
    return out
