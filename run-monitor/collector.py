"""Read-only in-process Factorio snapshot collector + milestone DAG evaluator."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
_mcp_path = str(ROOT / "factorio-mcp")
if _mcp_path not in sys.path:
    sys.path.insert(0, _mcp_path)

import mcp_actions  # noqa: E402
import mcp_milestones  # noqa: E402
from mcp_constants import RCON_NOT_CONNECTED  # noqa: E402
from mcp_milestones import MILESTONE_BY_ID, Milestone  # noqa: E402

OBSERVE_RADIUS = 64
OBSERVE_LIMIT = 100
# Server-side force filter for the factory section (#706): display-only, so the
# collector pins the read to force "player" — ambient rows (ores, trees, rocks)
# and enemy forces never enter the observe / observe_counts page. Safe constant:
# the orphan-character architecture always puts the agent on force "player".
OBSERVE_FORCE = "player"
_NO_AGENT_ERR = "no agent character"


@dataclass(frozen=True)
class PollResult:
    """One read-only RCON + milestone DAG poll outcome."""

    connected: bool
    error: str | None = None
    mcp_version: str | None = None
    mod_version: str | None = None
    seed: int | None = None
    seed_source: str | None = None
    state: dict[str, Any] | None = None
    inventory: dict[str, Any] | None = None
    research: dict[str, Any] | None = None
    observe: dict[str, Any] | None = None
    observe_counts: dict[str, Any] | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    # #876: sticky DAG recommendation + raw production stats (additive;
    # None on the RCON-down path and for legacy fixtures).
    recommended: str | None = None
    production: dict[str, Any] | None = None
    # #934: best-effort macro resource + water patches for the canvas viewport.
    patches: list[dict[str, Any]] | None = None
    # Compact ±128-tile / 1500-entity viewport read (falls back to observe on older mods).
    viewport_entities: dict[str, Any] | None = None


class _PollError(RuntimeError):
    """Sanitized read error during a poll."""


def validate_target(target: str | None) -> str | None:
    """Validate optional --target milestone id against the quest DAG."""
    if target is None:
        return None
    if target not in MILESTONE_BY_ID:
        valid = ", ".join(MILESTONE_BY_ID)
        raise ValueError(f"Unknown milestone target {target!r}. Valid targets: {valid}")
    return target


def milestones_for_target(target: str | None = None) -> tuple[Milestone, ...]:
    """Return the tracked milestone window (#876: DAG-accurate).

    ``None`` → the full DAG in declaration/topo order. Otherwise the exact
    transitive prerequisite closure of ``target`` plus ``target`` itself in
    topological order (``mcp_milestones.path_to``) — never a linear array
    prefix, so parallel/optional branches stay out of the window.
    """
    validate_target(target)
    if target is None:
        return mcp_milestones.MILESTONES
    return tuple(
        MILESTONE_BY_ID[mid] for mid in mcp_milestones.path_to(target, set())
    )


def _tool_text(result: Any) -> str:
    if not isinstance(result, dict):
        return ""
    content = result.get("content")
    if not isinstance(content, list) or not content:
        return ""
    first = content[0]
    if isinstance(first, dict) and isinstance(first.get("text"), str):
        return first["text"]
    return ""


def _sanitize_error(text: str, fallback: str) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return fallback
    return cleaned[:160]


def _decode_tool_json(result: Any, step: str) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise _PollError(f"{step}: invalid reply")
    text = _tool_text(result)
    if result.get("isError"):
        raise _PollError(_sanitize_error(text, f"{step} failed"))
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _PollError(f"{step}: non-JSON reply") from exc
    if not isinstance(obj, dict):
        raise _PollError(f"{step}: unexpected payload")
    return obj


def _check_ping(result: Any) -> tuple[str | None, str | None]:
    """Verify ping succeeded AND RCON is actually connected (#335 / #490)."""
    obj = _decode_tool_json(result, "ping")
    if obj.get("ok") != "pong":
        raise _PollError("ping: unexpected reply")
    mcp_ver = obj.get("mcp_version") if isinstance(obj.get("mcp_version"), str) else None
    mod_ver = obj.get("mod_version") if isinstance(obj.get("mod_version"), str) else None
    if obj.get("rcon") == RCON_NOT_CONNECTED:
        raise _PollError("rcon not connected")
    return mcp_ver, mod_ver


def evaluate_milestones(
    snapshot: dict[str, Any],
    *,
    target: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Evaluate the quest DAG once (#814) and project onto the target window.

    ``snapshot`` is one read-only ``milestone_snapshot`` payload (#813); the
    whole square-1 DAG is evaluated in-process by
    ``mcp_milestones.evaluate_snapshot`` — no per-milestone critic predicates.

    Returns ``(rows, recommended)`` (#876). Each row carries ``check`` /
    ``ok`` plus the DAG metadata ``dag_status`` (done/available/locked),
    ``progress`` (0.0..1.0), and ``missing[]``; ``detail`` keeps the legacy
    ``{"missing": ..., "progress": ...}`` shape for backward compatibility.
    ``recommended`` is the sticky quest pin over all available milestones
    (None when nothing is available).
    """
    completed, missing_by_id, progress_by_id = mcp_milestones.evaluate_snapshot(
        snapshot
    )
    available = set(mcp_milestones.available_milestones(completed))
    recommended = mcp_milestones.recommended_milestone(
        available, progress_by_id
    )
    results: list[dict[str, Any]] = []
    for milestone in milestones_for_target(target):
        mid = milestone.id
        ok = mid in completed
        missing = list(missing_by_id.get(mid, []))
        progress = round(progress_by_id.get(mid, 0.0), 3)
        results.append(
            {
                "check": mid,
                "ok": ok,
                "dag_status": mcp_milestones.status_of(mid, completed),
                "progress": progress,
                "missing": missing,
                "detail": {"missing": missing, "progress": progress},
            }
        )
    return results, recommended


PATCHES_MAX_RADIUS = 256
VIEWPORT_OBSERVE_RADIUS = 128
VIEWPORT_ENTITY_LIMIT = 1500
_PATCH_CACHE_TTL_S = 30.0
_patch_cache: dict[str, Any] = {
    "ts": 0.0,
    "key": None,
    "data": None,
}


def _collect_viewport_entities(
    client: Any,
    *,
    x: float,
    y: float,
    surface: str | None = None,
) -> dict[str, Any] | None:
    """Best-effort compact ±128-tile / 1500-entity viewport read (falls back to observe)."""
    args: dict[str, Any] = {
        "x": x,
        "y": y,
        "radius": VIEWPORT_OBSERVE_RADIUS,
        "limit": VIEWPORT_ENTITY_LIMIT,
        "force": OBSERVE_FORCE,
    }
    if isinstance(surface, str) and surface:
        args["surface"] = surface
    try:
        res = client.call_action_tool("viewport_entities", args)
        obj = _decode_tool_json(res, "viewport_entities")
    except Exception:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("entities"), list):
        return None
    return obj


def _collect_patches(
    client: Any,
    *,
    x: float,
    y: float,
    use_cache: bool = False,
    cache_key: Any = None,
    now: float | None = None,
) -> list[dict[str, Any]] | None:
    """Best-effort macro resource + water patch read for the canvas viewport."""
    import time as _time

    ts_now = _time.monotonic() if now is None else now
    if (
        use_cache
        and _patch_cache["data"] is not None
        and _patch_cache["key"] == cache_key
        and (ts_now - float(_patch_cache["ts"])) < _PATCH_CACHE_TTL_S
    ):
        return _patch_cache["data"]

    collected: list[dict[str, Any]] = []
    any_ok = False
    for kind in ("resources", "water"):
        try:
            res = client.call_action_tool(
                "find_patches",
                {"kind": kind, "x": x, "y": y, "max_radius": PATCHES_MAX_RADIUS},
            )
            obj = _decode_tool_json(res, f"find_patches:{kind}")
        except Exception:
            continue
        any_ok = True
        rows = obj.get("clusters")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict):
                entry = dict(row)
                entry.setdefault("kind", kind)
                collected.append(entry)
    result = collected if any_ok else None
    if use_cache and result is not None:
        _patch_cache["ts"] = ts_now
        _patch_cache["key"] = cache_key
        _patch_cache["data"] = result
    return result


def collect_entity_inventory(
    *,
    x: float,
    y: float,
    name: str | None = None,
    surface: str | None = None,
    actions: Any = None,
) -> dict[str, Any]:
    """Read-only on-demand inventory lookup for a hovered viewport entity."""
    client = mcp_actions if actions is None else actions
    args: dict[str, Any] = {"x": float(x), "y": float(y)}
    if isinstance(name, str) and name.strip():
        args["name"] = name.strip()
    if isinstance(surface, str) and surface.strip():
        args["surface"] = surface.strip()
    try:
        res = client.call_entity_inventory_tool(args)
        obj = _decode_tool_json(res, "get_entity_inventory")
    except _PollError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception:
        return {"ok": False, "error": "entity inventory read failed"}

    raw_invs = obj.get("inventories")
    if not isinstance(raw_invs, dict):
        return {"ok": False, "error": "no inventory"}

    normalized: dict[str, list[dict[str, Any]]] = {}
    for key, inv in raw_invs.items():
        if not isinstance(key, str) or not isinstance(inv, dict):
            continue
        raw_items = inv.get("items")
        items: list[dict[str, Any]] = []
        if isinstance(raw_items, list):
            for stack in raw_items:
                if not isinstance(stack, dict):
                    continue
                iname = stack.get("name")
                cnt = stack.get("count")
                if (
                    isinstance(iname, str)
                    and iname
                    and isinstance(cnt, (int, float))
                    and not isinstance(cnt, bool)
                    and int(cnt) > 0
                ):
                    row: dict[str, Any] = {"name": iname, "count": int(cnt)}
                    quality = stack.get("quality")
                    if isinstance(quality, str) and quality and quality != "normal":
                        row["quality"] = quality
                    items.append(row)
        items.sort(key=lambda r: (-r["count"], r["name"]))
        normalized[key] = items

    pos = obj.get("position") if isinstance(obj.get("position"), dict) else {}
    return {
        "ok": True,
        "name": obj.get("name") if isinstance(obj.get("name"), str) else (name or ""),
        "x": pos.get("x", float(x)),
        "y": pos.get("y", float(y)),
        "inventories": normalized,
    }


def collect_snapshot(
    *,
    target: str | None = None,
    actions: Any = None,
) -> PollResult:
    """Fetch read-only Factorio snapshots in-process via mcp_actions and evaluate.

    Calling mcp_actions directly bypasses server.py's trace hook (so monitor polls
    never pollute .cache/mcp-events.jsonl) and all read tools stay outside
    ANNOUNCE_TOOLS (no in-game chat spam). Milestone state is one read-only
    ``milestone_snapshot`` RCON round-trip evaluated against the quest DAG in
    ``factorio-mcp/mcp_milestones.py`` (#813/#814); the other reads feed the
    dashboard panels only.
    """
    validate_target(target)
    client = mcp_actions if actions is None else actions
    mcp_version: str | None = None
    mod_version: str | None = None
    seed: int | None = None
    seed_source: str | None = None
    try:
        ping_res = client.call_tool("ping")
        # Extract mcp_version even if ping reports rcon="not connected".
        raw_ping_text = _tool_text(ping_res)
        try:
            raw_ping_obj = json.loads(raw_ping_text) if raw_ping_text else None
        except json.JSONDecodeError:
            raw_ping_obj = None
        if isinstance(raw_ping_obj, dict) and isinstance(raw_ping_obj.get("mcp_version"), str):
            mcp_version = raw_ping_obj["mcp_version"]
        # Seed extraction (#705): same before-_check_ping pattern as mcp_version, so
        # the launcher-recorded seed (#703/#707) survives the RCON-down error path.
        # Bool-guarded int guard in _check_ping style; legacy payloads lack the keys.
        if isinstance(raw_ping_obj, dict):
            raw_seed = raw_ping_obj.get("seed")
            if isinstance(raw_seed, int) and not isinstance(raw_seed, bool):
                seed = raw_seed
            if isinstance(raw_ping_obj.get("seed_source"), str):
                seed_source = raw_ping_obj["seed_source"]

        mcp_version, mod_version = _check_ping(ping_res)

        state = _decode_tool_json(client.call_tool("get_state"), "get_state")

        inv_res = client.call_inventory_tool()
        if isinstance(inv_res, dict) and inv_res.get("isError"):
            err_text = _tool_text(inv_res).strip().lower()
            if _NO_AGENT_ERR in err_text:
                inventory = None
            else:
                raise _PollError(_sanitize_error(_tool_text(inv_res), "get_inventory failed"))
        else:
            inventory = _decode_tool_json(inv_res, "get_inventory")

        research = _decode_tool_json(
            client.call_action_tool("get_research", {"filter": ["researched", "current"]}),
            "get_research",
        )

        agent = state.get("agent") if isinstance(state.get("agent"), dict) else {}
        pos = agent.get("position") if isinstance(agent.get("position"), dict) else {}
        try:
            x = float(pos.get("x") or 0.0)
            y = float(pos.get("y") or 0.0)
        except (TypeError, ValueError):
            x, y = 0.0, 0.0

        obs_args = {"x": x, "y": y, "radius": OBSERVE_RADIUS, "force": OBSERVE_FORCE}
        observe = _decode_tool_json(
            client.call_action_tool("observe", {**obs_args, "offset": 0, "limit": OBSERVE_LIMIT}),
            "observe",
        )
        observe_counts = _decode_tool_json(
            client.call_action_tool("observe_counts", obs_args),
            "observe_counts",
        )

        # One read-only milestone_snapshot round-trip for the whole DAG (#813).
        milestone_snapshot = _decode_tool_json(
            client.call_action_tool(
                "milestone_snapshot", mcp_milestones.snapshot_request_args()
            ),
            "milestone_snapshot",
        )
        checks, recommended = evaluate_milestones(
            milestone_snapshot, target=target
        )
        patches = _collect_patches(
            client,
            x=x,
            y=y,
            use_cache=(actions is None),
            cache_key=(seed, agent.get("surface")),
        )
        vp_entities = _collect_viewport_entities(
            client,
            x=x,
            y=y,
            surface=agent.get("surface") if isinstance(agent.get("surface"), str) else None,
        )
        return PollResult(
            connected=True,
            error=None,
            mcp_version=mcp_version,
            mod_version=mod_version,
            seed=seed,
            seed_source=seed_source,
            state=state,
            inventory=inventory,
            research=research,
            observe=observe,
            observe_counts=observe_counts,
            checks=checks,
            recommended=recommended,
            production=milestone_snapshot.get("production"),
            patches=patches,
            viewport_entities=vp_entities,
        )
    except _PollError as exc:
        return PollResult(
            connected=False,
            error=str(exc),
            mcp_version=mcp_version,
            mod_version=mod_version,
            seed=seed,
            seed_source=seed_source,
        )
    except Exception:
        return PollResult(
            connected=False,
            error="poll failed",
            mcp_version=mcp_version,
            mod_version=mod_version,
            seed=seed,
            seed_source=seed_source,
        )