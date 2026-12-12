"""Window-sampling helpers for sustained-operation science gates (#687).

Pure functions over per-sample snapshot dicts — no Factorio, no MCP.
One sample: ``{"t": <epoch s>, "observe": …, "entity_inventories": …,
"research": …, "flow_output": {"<pack>": <cumulative output count>}}``.
``flow_output`` is the target pack's flow-statistics **output** counter at
sample time (lab consumption increments OUTPUT; lab input stays 0 — probe
2026-12-12); the gate reads deltas between samples.

Window rules (plan #687): ≥4 samples, first-to-last span ≥60 s, max gap
between consecutive samples ≤20 s. The bound lab is joined across samples
by **position** (observe rows carry position; ``get_entity_inventory``
payloads add ``unit_number``, which corroborates identity where present —
a mid-window position/unit_number change fails: entity replaced).
"""

from __future__ import annotations

from typing import Any

from entities import _force_ok
from inventory import item_count
from research import research_progress_value

MIN_SAMPLES = 4
MIN_SPAN_S = 60.0
MAX_GAP_S = 20.0
# Restock tolerance: at most one flat interval (or one pack-absent sample)
# while the window evidence stays positive.
MAX_FLAT_INTERVALS = 1
MAX_ABSENT_PACK_SAMPLES = 1


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _lab_rows(sample: dict[str, Any]) -> list[dict[str, Any]]:
    observe = sample.get("observe")
    if not isinstance(observe, dict):
        return []
    entities = observe.get("entities")
    if not isinstance(entities, list):
        return []
    rows = [
        row
        for row in entities
        if isinstance(row, dict)
        and row.get("name") == "lab"
        and row.get("ghost") is not True
        and _force_ok(row.get("force"))
    ]
    return rows


def _lab_payload(sample: dict[str, Any]) -> dict[str, Any] | None:
    inv = sample.get("entity_inventories")
    if isinstance(inv, dict) and isinstance(inv.get("lab"), dict):
        return inv["lab"]
    return None


def _pos_key(pos: Any) -> tuple[Any, Any] | None:
    if isinstance(pos, dict):
        return (pos.get("x"), pos.get("y"))
    return None


def _lab_identity(sample: dict[str, Any]) -> tuple[tuple, Any] | None:
    """(position key, unit_number-or-None) for the sample's bound lab."""
    payload = _lab_payload(sample)
    if payload is not None:
        key = _pos_key(payload.get("position"))
        if key is not None:
            return (key, payload.get("unit_number"))
    for row in _lab_rows(sample):
        key = _pos_key(row.get("position"))
        if key is not None:
            return (key, None)
    return None


def lab_output_pack_count(sample: dict[str, Any], pack: str) -> int:
    """Count ``pack`` in the sample lab's **output** inventory (never input)."""
    payload = _lab_payload(sample)
    if payload is None:
        return 0
    inv = payload.get("inventories") or {}
    items = (inv.get("output") or {}).get("items")
    return item_count(items, pack)


def _flow_values(samples: list[Any], pack: str) -> list[float] | None:
    """Per-sample flow-output counter for ``pack``; None if any unreadable."""
    values: list[float] = []
    for sample in samples:
        fo = sample.get("flow_output") if isinstance(sample, dict) else None
        value = fo.get(pack) if isinstance(fo, dict) else None
        if not _is_num(value):
            return None
        values.append(float(value))
    return values


def _movement(values: list[float]) -> tuple[bool, int]:
    """(window delta > 0, flat interval count) over consecutive pairs."""
    window_delta = values[-1] - values[0]
    flats = sum(1 for a, b in zip(values, values[1:]) if b - a <= 0)
    return window_delta > 0, flats


def _fail(reason: str, detail: dict[str, Any]) -> dict[str, Any]:
    return {"ok": False, "reason": reason, "detail": detail}


def evaluate_sustained(samples: Any, *, pack: str) -> dict[str, Any]:
    """Sustained-operation verdict for ``pack`` over a sampled window.

    Returns ``{"ok", "reason", "detail"}``. ``detail`` always carries the
    window shape and (when reached) the rate ``channel`` used —
    ``flow_output`` (preferred), fallback ``lab_pack_count``, then
    ``research_progress`` — so a fallback verdict is surfaced, not hidden.
    """
    detail: dict[str, Any] = {"pack": pack}
    if not isinstance(samples, list) or not samples:
        return _fail("missing samples", detail)
    detail["samples"] = len(samples)

    times: list[float] = []
    for sample in samples:
        t = sample.get("t") if isinstance(sample, dict) else None
        if not _is_num(t):
            return _fail("sample missing numeric t", detail)
        times.append(float(t))
    if len(samples) < MIN_SAMPLES:
        return _fail(
            f"only {len(samples)} samples (< {MIN_SAMPLES})", detail
        )
    span = times[-1] - times[0]
    detail["span_s"] = span
    if span < MIN_SPAN_S:
        return _fail(f"window span {span:g}s < {MIN_SPAN_S:g}s", detail)
    gaps = [b - a for a, b in zip(times, times[1:])]
    max_gap = max(gaps)
    detail["max_gap_s"] = max_gap
    if max_gap > MAX_GAP_S:
        return _fail(f"sample gap {max_gap:g}s > {MAX_GAP_S:g}s", detail)

    # Bound lab: same position (and corroborated unit_number) every sample.
    bound_pos: tuple | None = None
    bound_unit: Any = None
    for i, sample in enumerate(samples):
        identity = _lab_identity(sample)
        if identity is None:
            return _fail(f"lab absent in sample {i}", detail)
        pos, unit = identity
        if bound_pos is None:
            bound_pos, bound_unit = pos, unit
        else:
            if pos != bound_pos:
                return _fail("lab position changed mid-window", detail)
            if unit is not None:
                if bound_unit is not None and unit != bound_unit:
                    return _fail("lab unit_number changed mid-window", detail)
                bound_unit = unit

    # Powered lab in every sample.
    for i, sample in enumerate(samples):
        powered = any(
            row.get("status") != "no_power" for row in _lab_rows(sample)
        )
        if not powered:
            return _fail(f"lab unpowered or absent in sample {i}", detail)
    detail["powered_every_sample"] = True

    # Rate channel (documented fallback chain) + non-zero movement.
    values = _flow_values(samples, pack)
    channel = "flow_output"
    if values is None:
        if any(_lab_payload(s) is not None for s in samples):
            values = [float(lab_output_pack_count(s, pack)) for s in samples]
            channel = "lab_pack_count"
        else:
            readable = any(
                isinstance(s.get("research"), dict)
                or isinstance(s.get("state"), dict)
                for s in samples
            )
            if not readable:
                return _fail("no usable rate channel", detail)
            values = [
                research_progress_value(
                    research=s.get("research"), state=s.get("state")
                )
                for s in samples
            ]
            channel = "research_progress"
    moving, flats = _movement(values)
    detail["rate"] = {
        "channel": channel,
        "window_delta": values[-1] - values[0],
        "flat_intervals": flats,
    }
    if not moving:
        return _fail("window rate delta not > 0 (lab stalled)", detail)
    if flats > MAX_FLAT_INTERVALS:
        return _fail(
            f"{flats} flat intervals (> {MAX_FLAT_INTERVALS} tolerated)",
            detail,
        )

    # Target pack present in the bound lab's output inventory, with
    # one-sample restock tolerance (brief starvation between deliveries).
    present = sum(1 for s in samples if lab_output_pack_count(s, pack) >= 1)
    absent = len(samples) - present
    detail["pack_present"] = f"{present}/{len(samples)}"
    if absent > MAX_ABSENT_PACK_SAMPLES:
        return _fail(
            f"target pack absent in {absent} samples "
            f"(> {MAX_ABSENT_PACK_SAMPLES} tolerated)",
            detail,
        )
    return {"ok": True, "reason": None, "detail": detail}