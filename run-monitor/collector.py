"""Read-only in-process Factorio snapshot collector + critic evaluator."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
for _sub in ("factorio-mcp", "goal-stack", "critic"):
    _path = str(ROOT / _sub)
    if _path not in sys.path:
        sys.path.insert(0, _path)

import mcp_actions  # noqa: E402
from api import list_milestones  # noqa: E402
from mcp_constants import RCON_NOT_CONNECTED  # noqa: E402
from milestones import MILESTONE_IDS, Milestone  # noqa: E402
from predicates import evaluate_milestone  # noqa: E402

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
    """One read-only RCON + critic poll outcome."""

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


class _PollError(RuntimeError):
    """Sanitized read error during a poll."""


def validate_target(target: str | None) -> str | None:
    """Validate optional --target milestone id against goal-stack MILESTONE_IDS."""
    if target is None:
        return None
    if target not in MILESTONE_IDS:
        valid = ", ".join(MILESTONE_IDS)
        raise ValueError(f"Unknown milestone target {target!r}. Valid targets: {valid}")
    return target


def milestones_for_target(target: str | None = None) -> tuple[Milestone, ...]:
    """Return ordered milestones up to and including target (or all shipped)."""
    validate_target(target)
    all_milestones = list_milestones()
    if target is None:
        return all_milestones
    selected: list[Milestone] = []
    for milestone in all_milestones:
        selected.append(milestone)
        if milestone.id == target:
            break
    return tuple(selected)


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
    snapshots: dict[str, Any],
    *,
    target: str | None = None,
) -> list[dict[str, Any]]:
    """Evaluate every ordered milestone up to target against live MCP snapshots."""
    results: list[dict[str, Any]] = []
    for milestone in milestones_for_target(target):
        check = evaluate_milestone(
            milestone.id,
            state=snapshots.get("state"),
            inventory=snapshots.get("inventory"),
            observe=snapshots.get("observe"),
            observe_counts=snapshots.get("observe_counts"),
            entity_inventories=snapshots.get("entity_inventories"),
            research=snapshots.get("research"),
        )
        results.append(check.as_dict())
    return results


def collect_snapshot(
    *,
    target: str | None = None,
    actions: Any = None,
) -> PollResult:
    """Fetch read-only Factorio snapshots in-process via mcp_actions and run critic.

    Calling mcp_actions directly bypasses server.py's trace hook (so monitor polls
    never pollute .cache/mcp-events.jsonl) and all read tools stay outside
    ANNOUNCE_TOOLS (no in-game chat spam).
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

        snapshots = {
            "state": state,
            "inventory": inventory,
            "research": research,
            "observe": observe,
            "observe_counts": observe_counts,
        }
        checks = evaluate_milestones(snapshots, target=target)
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
