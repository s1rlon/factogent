"""Window helpers for sustained-operation science gates (#687 v2).

Pure functions over per-sample snapshot dicts — no Factorio, no MCP.
One sample: ``{"t": <epoch s>, "observe": …}`` plus optional
``entity_inventories`` (``unit_number`` corroboration) and ``research``
(window-end state).

Window rules (plan #687 v2): exactly **2 samples with span ≥60 s**
(<2 samples or span <60 s → fail closed); both samples show the **same
bound lab-family entity** — role bind: observe row ``type == "lab"``
(biolab carries entity type ``lab``, #719) with a ``("lab", "biolab")``
name fallback — joined by position, ``unit_number`` corroborated where
the payload carries it (mid-window change = entity replaced → fail);
the bound lab is **powered** (``status != "no_power"``) in every
sample.

Rate is ONE direct read — the snapshot's top-level ``production_stats``
(MCP ``get_production_stats{name=<pack>, window="1m"}``; the engine
trailing 1-minute window IS the 60 s window,
<https://lua-api.factorio.com/latest/classes/LuaFlowStatistics.html>):
``window`` must be ``"1m"`` and the pack row's ``consumed_per_sec`` > 0
(lab pack burn is flow-stat **output**/consumed — never swap). An
explicit ``name`` always returns a row even at zero flow (#717 pinned
``EXPLICIT_NAME_INCLUDES_ZERO``) → missing row = malformed → fail
closed naming the channel gap. **No Δ / fallback / restock machinery.**

Pack presence ONCE at window end: target pack count ≥1 in the bound
lab's **input** inventory (top-level ``entity_inventories`` = the
sample-B read; labs expose ``input`` = ``defines.inventory.lab_input``
only — no ``output`` key; v1 read the wrong key and was blind, #687).
Rate is force-level — bounded by the other conjuncts (per-lab rate
needs a mod change, out of scope); biolabs drain ~half speed — rate
stays > 0.
"""

from __future__ import annotations

from typing import Any

from entities import _force_ok
from inventory import item_count

# Lab family: vanilla `lab` + Space Age/Gleba `biolab` (entity type
# "lab"; the mod's lab gating in entity_inventory.lua serves biolabs —
# #719 evidence).
LAB_FAMILY = ("lab", "biolab")
MIN_SAMPLES = 2
MIN_SPAN_S = 60.0
RATE_WINDOW = "1m"


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _pos_key(pos: Any) -> tuple[Any, Any] | None:
    if isinstance(pos, dict):
        return (pos.get("x"), pos.get("y"))
    return None


def _fail(reason: str, detail: dict[str, Any]) -> dict[str, Any]:
    return {"ok": False, "reason": reason, "detail": detail}


def lab_family_rows(entities: Any) -> list[dict[str, Any]]:
    """Player-force, non-ghost lab-family rows from an observe entity list.

    Role bind: ``type == "lab"``; name-tuple fallback for snapshots
    without ``type`` (#719 — never ``name == "lab"`` only).
    """
    if not isinstance(entities, list):
        return []
    return [
        row
        for row in entities
        if isinstance(row, dict)
        and row.get("ghost") is not True
        and _force_ok(row.get("force"))
        and (row.get("type") == "lab" or row.get("name") in LAB_FAMILY)
    ]


def _sample_lab_rows(sample: dict[str, Any]) -> list[dict[str, Any]]:
    observe = sample.get("observe")
    if not isinstance(observe, dict):
        return []
    return lab_family_rows(observe.get("entities"))


def _row_sort_key(row: dict[str, Any]) -> tuple[str, float, float]:
    """Stable ``(name, x, y)`` order for deterministic binding."""
    pos = row.get("position")
    x = pos.get("x") if isinstance(pos, dict) else None
    y = pos.get("y") if isinstance(pos, dict) else None
    return (
        str(row.get("name") or ""),
        float(x) if _is_num(x) else 0.0,
        float(y) if _is_num(y) else 0.0,
    )


def _bound_lab(
    sample: dict[str, Any],
) -> tuple[dict[str, Any], Any, tuple[Any, Any] | None, Any] | None:
    """The sample's bound lab: ``(row, name, pos_key, unit_number)``.

    First lab-family row in stable ``(name, x, y)`` order; position is
    corroborated from the ``entity_inventories`` payload where present.
    ``None`` when the sample shows no bindable lab row.
    """
    rows = sorted(_sample_lab_rows(sample), key=_row_sort_key)
    if not rows:
        return None
    row = rows[0]
    name = row.get("name")
    pos = _pos_key(row.get("position"))
    unit: Any = None
    inv = sample.get("entity_inventories")
    if isinstance(inv, dict) and isinstance(name, str):
        payload = inv.get(name)
        if isinstance(payload, dict):
            payload_pos = _pos_key(payload.get("position"))
            if payload_pos is not None:
                pos = payload_pos
            unit = payload.get("unit_number")
    if pos is None:
        return None
    return (row, name, pos, unit)


def lab_input_pack_count(
    entity_inventories: dict[str, Any] | None,
    lab_name: Any,
    pack: str,
) -> int:
    """Count ``pack`` in the named lab's **input** inventory.

    Labs expose ``input`` (= ``defines.inventory.lab_input``) only via
    MCP — no ``output`` key (v1's read was blind, #687); keyed by the
    **bound** lab's name.
    """
    if not isinstance(entity_inventories, dict):
        return 0
    if not isinstance(lab_name, str):
        return 0
    payload = entity_inventories.get(lab_name)
    if not isinstance(payload, dict):
        return 0
    items = ((payload.get("inventories") or {}).get("input") or {}).get("items")
    return item_count(items, pack)


def _rate_failure(production_stats: Any, pack: str) -> str | None:
    """``None`` when the direct rate read proves consumption, else reason."""
    if not isinstance(production_stats, dict):
        return "missing production_stats snapshot (rate channel gap)"
    if production_stats.get("ok") is False:
        return "production_stats read failed"
    window = production_stats.get("window")
    if window != RATE_WINDOW:
        return (
            f"rate window {window!r} != {RATE_WINDOW!r} (the 60 s claim "
            "depends on the engine trailing-minute window)"
        )
    row = None
    items = production_stats.get("items")
    if isinstance(items, list):
        for candidate in items:
            if isinstance(candidate, dict) and candidate.get("name") == pack:
                row = candidate
                break
    if row is None:
        return (
            f"no production_stats row for {pack!r} — an explicit name "
            "always returns a row even at zero flow (#717); snapshot "
            "is malformed"
        )
    consumed = row.get("consumed_per_sec")
    if not _is_num(consumed) or consumed <= 0:
        return "target pack consumption rate is not > 0 (lab stalled)"
    return None


def evaluate_sustained(
    samples: Any,
    *,
    pack: str,
    entity_inventories: dict[str, Any] | None = None,
    production_stats: Any = None,
) -> dict[str, Any]:
    """Sustained-operation verdict for ``pack`` over the sampling window.

    Returns ``{"ok", "reason", "detail"}``; every missing/invalid part
    fails closed with a ``reason`` naming it. Parameterized by pack.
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
        return _fail(f"only {len(samples)} sample(s) (< {MIN_SAMPLES})", detail)
    span = times[-1] - times[0]
    detail["span_s"] = span
    if span < MIN_SPAN_S:
        return _fail(f"window span {span:g}s < {MIN_SPAN_S:g}s", detail)

    # Bind one lab-family entity across all samples: position join,
    # unit_number corroboration where carried — a mid-window change =
    # entity replaced → fail.
    bound: tuple[Any, tuple[Any, Any] | None, Any] | None = None
    bound_rows: list[dict[str, Any]] = []
    for i, sample in enumerate(samples):
        ident = _bound_lab(sample)
        if ident is None:
            return _fail(f"lab absent in sample {i}", detail)
        row, name, pos, unit = ident
        bound_rows.append(row)
        if bound is None:
            bound = (name, pos, unit)
        else:
            bound_name, bound_pos, bound_unit = bound
            if pos != bound_pos:
                return _fail("lab position changed mid-window", detail)
            if unit is not None:
                if bound_unit is not None and unit != bound_unit:
                    return _fail("lab unit_number changed mid-window", detail)
                bound = (bound_name, bound_pos, unit)
    detail["bound_lab"] = {"name": bound[0], "position": bound[1]}

    # The bound lab is powered in every sample.
    for i, row in enumerate(bound_rows):
        if row.get("status") == "no_power":
            return _fail(f"lab unpowered or absent in sample {i}", detail)
    detail["powered_every_sample"] = True

    # ONE direct rate read (replaces the v1 Δ/fallback machinery).
    rate_failure = _rate_failure(production_stats, pack)
    if rate_failure is not None:
        return _fail(rate_failure, detail)
    detail["rate_window"] = RATE_WINDOW

    # Pack presence ONCE at window end: the bound lab's `input` key
    # (top-level entity_inventories = the sample-B reads).
    present = lab_input_pack_count(entity_inventories, bound[0], pack)
    detail["pack_present"] = present >= 1
    if present < 1:
        return _fail(
            f"target pack absent from bound lab {bound[0]!r} input "
            "inventory",
            detail,
        )
    return {"ok": True, "reason": None, "detail": detail}