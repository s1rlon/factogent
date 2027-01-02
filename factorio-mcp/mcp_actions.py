"""Tool call helpers: decode mod replies and invoke RCON-backed tools."""

from __future__ import annotations

import json
import os
import re
import socket
from pathlib import Path
from typing import Any

import mcp_milestones
import mcp_schematic

from mcp_constants import (
    ACTION_TOOLS,
    ARG_MAX_BYTES,
    BLUEPRINT_ARG_MAX_BYTES,
    BLUEPRINT_STRING_MAX_BYTES,
    ERR_ACTION,
    ERR_ACTION_NOT_JSON,
    ERR_ARGS,
    ERR_EMPTY,
    ERR_INVENTORY_INCOMPLETE,
    ERR_NOT_JSON,
    ERR_QUEUE_INCOMPLETE,
    ERR_SCHEMATIC,
    RCON_NOT_CONNECTED,
    SERVER_INFO,
    err_mod_too_old,
)
from mcp_announce import maybe_announce
from mcp_chat import format_chat_message
from mcp_rcon import (
    RconError,
    map_exception,
    remote_call,
    remote_call_with_args,
    validate_args_json,
)

__all__ = [
    "ACTION_TOOLS",
    "tool_result",
    "read_recorded_seed",
    "ping_success_payload",
    "ping_ok",
    "decode_ping_result",
    "map_missing_remote_body",
    "decode_action_result",
    "decode_craft_queue_result",
    "decode_inventory_result",
    "decode_entity_inventory_result",
    "call_tool",
    "call_action_tool",
    "call_chat_tool",
    "call_craft_queue_tool",
    "call_inventory_tool",
    "call_entity_inventory_tool",
    "call_milestones_tool",
    "image_tool_result",
    "call_schematic_tool",
]

_INVENTORY_KEYS = ("main", "guns", "ammo", "armor", "trash")
# #771: module joins the read set (READ-only; insert/take writes stay
# fuel/input/output — #163 owns module writes).
_ENTITY_INVENTORY_KEYS = ("fuel", "input", "output", "module")

# Native blueprint strings: ^0[A-Za-z0-9+/=]+$ (#96). Pre-RCON guard —
# rejects apostrophes, quotes, newlines, control chars, and non-base64
# payloads before the string can reach the console command.
_BLUEPRINT_STRING_RE = re.compile(r"^0[A-Za-z0-9+/=]+$")


def _validate_blueprint_args(
    fn: str, arguments: dict[str, Any]
) -> str | None:
    """ERR_ARGS when place_blueprint carries a malformed string, else None.

    No-op for every other tool. Length is checked against
    BLUEPRINT_STRING_MAX_BYTES (bytes == ASCII chars for the base64-ish
    alphabet); the args-level cap stays in validate_args_json.
    """
    if fn != "place_blueprint":
        return None
    bp = arguments.get("blueprint_string") if isinstance(arguments, dict) else None
    if not isinstance(bp, str) or not bp:
        return ERR_ARGS
    if len(bp.encode()) > BLUEPRINT_STRING_MAX_BYTES:
        return ERR_ARGS
    if not _BLUEPRINT_STRING_RE.fullmatch(bp):
        return ERR_ARGS
    return None


def tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def image_tool_result(text: str, image_b64: str) -> dict[str, Any]:
    """MCP tools/call result: image/png block first, text legend second (#736).

    Shape per the MCP spec image content block (``2024-11-05`` /
    ``2025-03-26`` in SUPPORTED_PROTOCOL_VERSIONS). The companion text block
    degrades gracefully when a client drops image blocks.
    """
    return {
        "content": [
            {"type": "image", "data": image_b64, "mimeType": "image/png"},
            {"type": "text", "text": text},
        ],
        "isError": False,
    }


_LOOPBACK_HOSTS = frozenset({"", "127.0.0.1", "localhost", "::1"})
_TRUTHY_ENV = frozenset({"1", "true", "yes"})


def read_recorded_seed() -> int | None:
    """Launcher-recorded map seed from the sidecar file (#703, #752), or None.

    Precedence:
    1. ``FACTOGENT_SEED_FILE`` (stripped, non-empty) always wins.
    2. ``FACTOGENT_DISABLE_LOCAL_SEED`` truthy (``1``/``true``/``yes``) -> None.
    3. Non-loopback ``FACTOGENT_RCON_HOST`` -> None (never report another
       machine's local ``.cache/map-seed`` for a remote world).
    4. ``${FACTOGENT_CACHE:-<repo>/.cache}/map-seed`` (local dev default).

    Any OSError/ValueError (missing, unreadable, malformed) -> None -- never
    invented, never console-read, never an RCON touch. The sidecar records
    the seed of the **last create**; it is provenance, not live game truth.
    """
    override = os.environ.get("FACTOGENT_SEED_FILE", "").strip()
    if override:
        path = Path(override)
    else:
        disabled = os.environ.get("FACTOGENT_DISABLE_LOCAL_SEED", "")
        if disabled.strip().lower() in _TRUTHY_ENV:
            return None
        rcon_host = os.environ.get("FACTOGENT_RCON_HOST", "").strip().lower()
        if rcon_host not in _LOOPBACK_HOSTS:
            return None
        cache = os.environ.get("FACTOGENT_CACHE", "").strip()
        if cache:
            base = Path(cache)
        else:
            base = Path(__file__).resolve().parent.parent / ".cache"
        path = base / "map-seed"
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def ping_success_payload(
    mod_version: str | None = None,
    *,
    factorio_version: str | None = None,
    rcon: str | None = None,
    tick: int | None = None,
) -> dict[str, Any]:
    """Successful MCP ping body: mcp/mod/factorio versions + seed/tick/rcon.

    Plain-`pong` compat (#224/#266/#673): omit mod_version/factorio_version
    or pass None -> JSON null so QA treats missing loaded identity as a
    blocking drift finding when RCON worked.
    RCON-down path (#335): pass rcon=RCON_NOT_CONNECTED; still ok=pong +
    mcp_version with mod_version/factorio_version null.
    Every success path also carries seed + seed_source (#703): the
    launcher-recorded sidecar seed when present, else null/null — this one
    construction site covers plain-pong, JSON-pong, and the RCON-down path.
    Ping never hard-fails on the sidecar.
    Game tick (#800): forward the mod's ``tick`` when present (RCON-connected
    JSON pong); omit when None (plain-pong / RCON-down) so existing full-dict
    asserts stay green — never invented.
    """
    seed = read_recorded_seed()
    body: dict[str, Any] = {
        "ok": "pong",
        "mcp_version": str(SERVER_INFO["version"]),
        "mod_version": mod_version,
        "factorio_version": factorio_version,
        "seed": seed,
        "seed_source": "launcher-recorded" if seed is not None else None,
    }
    if tick is not None:
        body["tick"] = tick
    if rcon is not None:
        body["rcon"] = rcon
    return body


def decode_ping_result(raw: str) -> dict[str, Any]:
    """Merge mod ping reply with SERVER_INFO.version (#224/#266/#673)."""
    text = raw.strip()
    # Pre-#266 mod: plain pong -> success with null mod/factorio versions.
    if text == "pong":
        return tool_result(
            json.dumps(ping_success_payload(None), separators=(",", ":"))
        )
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return tool_result(text)
    if not isinstance(obj, dict) or obj.get("ok") != "pong":
        return tool_result(text)
    mod_version = obj.get("mod_version")
    if mod_version is not None and not isinstance(mod_version, str):
        mod_version = None
    # Lua helpers.table_to_json omits nil keys; map missing/non-str -> null.
    factorio_version = obj.get("factorio_version")
    if not isinstance(factorio_version, str):
        factorio_version = None
    # Game tick (#800): forward the mod tick when it is an int; anything
    # else (missing / plain-pong / malformed) -> None -> omitted.
    tick = obj.get("tick")
    if not isinstance(tick, int) or isinstance(tick, bool):
        tick = None
    return tool_result(
        json.dumps(
            ping_success_payload(
                mod_version,
                factorio_version=factorio_version,
                tick=tick,
            ),
            separators=(",", ":"),
        )
    )


def ping_ok(result: dict[str, Any]) -> bool:
    """True when a tools/call ping result is success with ok == 'pong'."""
    if result.get("isError"):
        return False
    content = result.get("content") or []
    if not content:
        return False
    text = content[0].get("text") if isinstance(content[0], dict) else None
    if not isinstance(text, str):
        return False
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(obj, dict) and obj.get("ok") == "pong"


# Only Factorio missing-remote throw text from the RCON wrap / engine.
# Do not include broad Lua errors (e.g. "attempt to call", "does not contain key").
_REMOTE_MISSING_HINTS = (
    "no such function",
    "unknown interface",
)


def map_missing_remote_body(raw: str, fn: str | None = None) -> str | None:
    """If raw looks like a Factorio missing-remote throw, return fixed isError text."""
    lower = raw.lower()
    if not any(hint in lower for hint in _REMOTE_MISSING_HINTS):
        return None
    # Prefer the caller's remote name; unknown → generic "remote".
    return err_mod_too_old(fn or "remote")


def _parse_ok_envelope(
    raw: str, *, fn: str | None = None
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Parse a `{ok,...}` JSON envelope once.

    Returns `(obj, None)` on success, or `(None, error_tool_result)` on failure.
    Shared by action and craft-queue decoders so the latter does not re-parse
    a re-encoded body. Maps missing-remote Factorio text to a stable short error (#266).
    """
    raw = raw.strip()
    if not raw:
        return None, tool_result(ERR_EMPTY, is_error=True)
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        mapped = map_missing_remote_body(raw, fn)
        if mapped is not None:
            return None, tool_result(mapped, is_error=True)
        return None, tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not isinstance(obj, dict) or "ok" not in obj:
        mapped = map_missing_remote_body(raw, fn)
        if mapped is not None:
            return None, tool_result(mapped, is_error=True)
        return None, tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not obj["ok"]:
        error_text = str(obj.get("error", ERR_ACTION))[:120]
        return None, tool_result(error_text, is_error=True)
    return obj, None


def _normalize_empty_list_field(obj: dict[str, Any], key: str) -> None:
    """Lua helpers.table_to_json encodes empty arrays as {}; normalize to []."""
    val = obj.get(key)
    if isinstance(val, dict) and len(val) == 0:
        obj[key] = []


def _normalize_research_lists(obj: dict[str, Any]) -> None:
    """Normalize empty Lua {} lists on get_research payloads."""
    _normalize_empty_list_field(obj, "technologies")
    _normalize_empty_list_field(obj, "queue")
    _normalize_empty_list_field(obj, "filter")
    # #781 path_to payload: list fields + nested ingredient lists.
    _normalize_empty_list_field(obj, "missing_prerequisites")
    _normalize_empty_list_field(obj, "blocking_triggers")
    prereqs = obj.get("missing_prerequisites")
    if isinstance(prereqs, list):
        for row in prereqs:
            if isinstance(row, dict):
                cost = row.get("science_cost")
                if isinstance(cost, dict):
                    _normalize_empty_list_field(cost, "ingredients")
    techs = obj.get("technologies")
    if not isinstance(techs, list):
        return
    for tech in techs:
        if not isinstance(tech, dict):
            continue
        _normalize_empty_list_field(tech, "prerequisites")
        cost = tech.get("science_cost")
        if isinstance(cost, dict):
            _normalize_empty_list_field(cost, "ingredients")
        trigger = tech.get("research_trigger")
        if isinstance(trigger, dict):
            _normalize_empty_list_field(trigger, "entities")


def _normalize_item_lists(obj: dict[str, Any]) -> None:
    """Normalize empty Lua {} lists on get_item payloads."""
    _normalize_empty_list_field(obj, "items")
    _normalize_empty_list_field(obj, "filter")
    items = obj.get("items")
    if not isinstance(items, list):
        return
    for row in items:
        if not isinstance(row, dict):
            continue
        _normalize_empty_list_field(row, "recipes")
        recipes = row.get("recipes")
        if not isinstance(recipes, list):
            continue
        for recipe in recipes:
            if not isinstance(recipe, dict):
                continue
            _normalize_empty_list_field(recipe, "ingredients")
            _normalize_empty_list_field(recipe, "products")
            _normalize_empty_list_field(recipe, "unlock_path")


def _normalize_production_stats_lists(obj: dict[str, Any]) -> None:
    """Normalize empty Lua {} lists on get_production_stats payloads.

    Only ``items`` and ``surfaces`` are list fields; row ``name``/``type``
    are strings (dead row-level normalizers removed per #721 review).
    """
    _normalize_empty_list_field(obj, "items")
    _normalize_empty_list_field(obj, "surfaces")


def _normalize_entity_inventories(obj: dict[str, Any]) -> None:
    """Normalize empty Lua {} items lists on get_entity payloads (#771).

    inventories.<key>.items is the only list field; no-op when the key is
    absent (charts-tier rows, entities without inventories).
    """
    inventories = obj.get("inventories")
    if not isinstance(inventories, dict):
        return
    for inv in inventories.values():
        if isinstance(inv, dict):
            _normalize_empty_list_field(inv, "items")


def _normalize_belt_contents(obj: dict[str, Any]) -> None:
    """Normalize empty Lua {} belt_contents lists to [] (#592).

    No-op when the field is absent (non-belt, ghost, charted fog).
    """
    bc = obj.get("belt_contents")
    if not isinstance(bc, dict):
        return
    _normalize_empty_list_field(bc, "lanes")
    _normalize_empty_list_field(bc, "total")
    lanes = bc.get("lanes")
    if not isinstance(lanes, list):
        return
    for lane in lanes:
        if isinstance(lane, dict):
            _normalize_empty_list_field(lane, "items")


def _normalize_observe_belt_contents(obj: dict[str, Any]) -> None:
    """Normalize belt_contents on observe entity rows (#592)."""
    entities = obj.get("entities")
    if not isinstance(entities, list):
        return
    for row in entities:
        if isinstance(row, dict):
            _normalize_belt_contents(row)


def decode_action_result(raw: str, *, fn: str | None = None) -> dict[str, Any]:
    """Decode a {ok,...} JSON result from the mod into a tool result dict."""
    obj, err = _parse_ok_envelope(raw, fn=fn)
    if err is not None:
        return err
    assert obj is not None
    # observe / observe_map pages; harmless no-ops for other action tools.
    _normalize_empty_list_field(obj, "entities")
    _normalize_empty_list_field(obj, "resources")
    _normalize_empty_list_field(obj, "legend")
    _normalize_empty_list_field(obj, "grid")
    # trace_network endpoints / unconnected_ports (#785; no-op when absent).
    _normalize_empty_list_field(obj, "endpoints")
    _normalize_empty_list_field(obj, "unconnected_ports")
    # trace_network belt-section lists + contents.total (#786; no-op when
    # absent — fluid payloads carry neither).
    for _belt_key in (
        "heads",
        "tails",
        "open_ends",
        "splitters",
        "undergrounds",
        "feeders",
        "consumers",
    ):
        _normalize_empty_list_field(obj, _belt_key)
    _contents = obj.get("contents")
    if isinstance(_contents, dict):
        _normalize_empty_list_field(_contents, "total")
    # place_line placed rows (#910; no-op when absent — an empty Lua
    # placed encodes as {}).
    _normalize_empty_list_field(obj, "placed")
    # capture_blueprint recipes list (#96; no-op when absent — an empty
    # Lua recipes encodes as {}).
    _normalize_empty_list_field(obj, "recipes")
    # get_factory_overview zones / tags (#822) and map_tag list tags
    # (#823; no-op when absent — Lua omits empty lists, but top-level
    # zones/tags keys are always present on the respective payloads).
    _normalize_empty_list_field(obj, "zones")
    _normalize_empty_list_field(obj, "tags")
    # get_research / get_item / get_production_stats lists (also no-op when
    # keys absent).
    _normalize_research_lists(obj)
    _normalize_item_lists(obj)
    _normalize_production_stats_lists(obj)
    # get_entity inventories.*.items (#771; no-op when key absent).
    _normalize_entity_inventories(obj)
    # observe rows + get_entity belt_contents (#592; no-op when absent).
    _normalize_observe_belt_contents(obj)
    _normalize_belt_contents(obj)
    return tool_result(json.dumps(obj, separators=(",", ":")))


def decode_craft_queue_result(raw: str) -> dict[str, Any]:
    """Decode get_craft_queue: normalize empty items and enforce completeness."""
    obj, err = _parse_ok_envelope(raw, fn="get_craft_queue")
    if err is not None:
        return err
    assert obj is not None

    entries = obj.get("entries")
    items = obj.get("items")
    if not isinstance(entries, int) or entries < 0:
        return tool_result(ERR_QUEUE_INCOMPLETE, is_error=True)

    # helpers.table_to_json encodes an empty Lua table as {}; normalize to [].
    if entries == 0 and isinstance(items, dict) and len(items) == 0:
        items = []
        obj["items"] = items

    if not isinstance(items, list) or len(items) != entries:
        return tool_result(ERR_QUEUE_INCOMPLETE, is_error=True)

    return tool_result(json.dumps(obj, separators=(",", ":")))


def call_tool(fn: str) -> dict[str, Any]:
    maybe_announce(fn)
    try:
        out = remote_call(fn)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        # Ping must still succeed with mcp_version when Factorio/RCON is down (#335).
        if fn == "ping":
            return tool_result(
                json.dumps(
                    ping_success_payload(None, rcon=RCON_NOT_CONNECTED),
                    separators=(",", ":"),
                )
            )
        return tool_result(map_exception(exc), is_error=True)
    if not out.strip():
        return tool_result(ERR_EMPTY, is_error=True)
    if fn == "ping":
        return decode_ping_result(out)
    if fn == "get_state":
        try:
            obj = json.loads(out)
        except json.JSONDecodeError:
            mapped = map_missing_remote_body(out, fn)
            if mapped is not None:
                return tool_result(mapped, is_error=True)
            return tool_result(ERR_NOT_JSON, is_error=True)
        # Missing-remote wrap returns {ok:false,error:...} — do not treat as state.
        if isinstance(obj, dict) and obj.get("ok") is False:
            return tool_result(str(obj.get("error", ERR_ACTION))[:120], is_error=True)
        return tool_result(json.dumps(obj, separators=(",", ":")))
    return tool_result(out.strip())


def call_action_tool(fn: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call an argument-carrying action tool (observe / observe_counts / place / …)."""
    try:
        args_json = json.dumps(arguments, separators=(",", ":"))
    except (TypeError, ValueError):
        return tool_result(ERR_ARGS, is_error=True)
    bp_err = _validate_blueprint_args(fn, arguments)
    if bp_err:
        return tool_result(bp_err, is_error=True)
    # place_blueprint carries a valid 0eNr... string up to the blueprint
    # cap (#96); every other tool keeps the 4 KiB ARG_MAX_BYTES.
    max_bytes = (
        BLUEPRINT_ARG_MAX_BYTES if fn == "place_blueprint" else ARG_MAX_BYTES
    )
    err = validate_args_json(args_json, max_bytes=max_bytes)
    if err:
        return tool_result(err, is_error=True)
    maybe_announce(fn, arguments)
    try:
        out = remote_call_with_args(fn, args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_action_result(out, fn=fn)


def call_schematic_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """observe_schematic (#736): observe_map over RCON -> PNG + text legend.

    Reuses the #734 FoW-gated observe_map payload (no duplicate Lua terrain
    scanner; inherits #66 3-tier visibility — charted-only) and rasterizes it
    with the stdlib PNG renderer. Read-only: silent (no announce), same
    argument validation/defaults as observe_map (Lua-side). Fails closed to
    text isError on RCON / mod / render errors — never a broken image block.
    """
    if not isinstance(arguments, dict):
        return tool_result(ERR_ARGS, is_error=True)
    try:
        args_json = json.dumps(arguments, separators=(",", ":"))
    except (TypeError, ValueError):
        return tool_result(ERR_ARGS, is_error=True)
    err = validate_args_json(args_json)
    if err:
        return tool_result(err, is_error=True)
    try:
        out = remote_call_with_args("observe_map", args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    obj, dec_err = _parse_ok_envelope(out, fn="observe_map")
    if dec_err is not None:
        return dec_err
    assert obj is not None
    # Lua table_to_json encodes empty arrays as {}; normalize for the
    # renderer (no-op when absent / already lists).
    _normalize_empty_list_field(obj, "grid")
    _normalize_empty_list_field(obj, "legend")
    try:
        png = mcp_schematic.render_schematic_png(obj)
    except Exception:  # noqa: BLE001 — malformed payload fails closed
        return tool_result(ERR_SCHEMATIC, is_error=True)
    text_obj: dict[str, Any] = {
        "center": obj.get("center"),
        "radius": obj.get("radius"),
        "bounds": obj.get("bounds"),
        "legend": obj.get("legend", []),
    }
    if "agent_tile" in obj:
        text_obj["agent_tile"] = obj["agent_tile"]
    return image_tool_result(
        json.dumps(text_obj, separators=(",", ":")),
        mcp_schematic.encode_png_base64(png),
    )


_MILESTONE_FILTERS = ("available", "done", "locked", "all")
_MILESTONE_ARG_KEYS = ("id", "filter", "path_to", "include_optional")


def _milestone_row(
    ms: Any, status: str, progress: float, missing: list[str],
    include_diag: bool,
) -> dict[str, Any]:
    """One get_milestones row; progress/missing only on incomplete rows."""
    row: dict[str, Any] = {
        "id": ms.id, "title": ms.title, "summary": ms.summary,
        "hint": ms.hint,
        "tier": ms.tier, "optional": ms.optional, "status": status,
        "prerequisites": list(ms.prerequisites),
        "unlocks": mcp_milestones.unlocks_of(ms.id),
        "skills": list(ms.skills),
    }
    if include_diag and status != "done":
        row["progress"] = round(progress, 3)
        row["missing"] = missing
    return row


def call_milestones_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """get_milestones (#813): quest DAG evaluated against a live snapshot.

    Composite tool: derives the snapshot request from the DAG
    ({items, entities, fluids, connected_entities, armed_turrets,
    belt_fed_entities, belt_inserter_fed_entities, surfaces}), calls
    the read-only factogent.milestone_snapshot remote, then evaluates
    purely in Python — the mod never hardcodes quest names.
    """
    if not isinstance(arguments, dict):
        return tool_result(ERR_ARGS, is_error=True)
    for key in arguments:
        if key not in _MILESTONE_ARG_KEYS:
            return tool_result(ERR_ARGS, is_error=True)
    mid = arguments.get("id")
    mfilter = arguments.get("filter")
    mpath = arguments.get("path_to")
    include_optional = arguments.get("include_optional", True)
    if mid is not None and (not isinstance(mid, str) or not mid):
        return tool_result(ERR_ARGS, is_error=True)
    if mpath is not None and (not isinstance(mpath, str) or not mpath):
        return tool_result(ERR_ARGS, is_error=True)
    if mfilter is not None and (
        not isinstance(mfilter, str) or mfilter not in _MILESTONE_FILTERS
    ):
        return tool_result("bad arguments", is_error=True)
    if not isinstance(include_optional, bool):
        return tool_result(ERR_ARGS, is_error=True)
    # Mutual exclusion per the signed plan's contract.
    if mid is not None and (mfilter is not None or mpath is not None):
        return tool_result("bad arguments", is_error=True)
    if mpath is not None and mfilter is not None:
        return tool_result("bad arguments", is_error=True)

    maybe_announce("get_milestones")
    args_json = json.dumps(
        mcp_milestones.snapshot_request_args(), separators=(",", ":")
    )
    err = validate_args_json(args_json)
    if err:
        return tool_result(err, is_error=True)
    try:
        out = remote_call_with_args("milestone_snapshot", args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError,
            TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    obj, dec_err = _parse_ok_envelope(out, fn="milestone_snapshot")
    if dec_err is not None:
        return dec_err
    assert obj is not None
    # Lua table_to_json encodes empty arrays as {}; normalize surfaces.
    _normalize_empty_list_field(obj, "surfaces")

    completed, missing_by_id, progress_by_id = mcp_milestones.evaluate_snapshot(obj)
    available = mcp_milestones.available_milestones(completed)
    recommended = mcp_milestones.recommended_milestone(available, progress_by_id)
    total = len(mcp_milestones.MILESTONES)
    done_count = len(completed)
    summary = {
        "done": done_count,
        "available": len(available),
        "locked": total - done_count - len(available),
        "total": total,
    }
    payload: dict[str, Any] = {
        "ok": True,
        "tick": obj.get("tick"),
        "recommended": recommended,
        "summary": summary,
    }

    if mid is not None:
        ms = mcp_milestones.MILESTONE_BY_ID.get(mid)
        if ms is None:
            return tool_result("unknown milestone", is_error=True)
        status = mcp_milestones.status_of(mid, completed)
        payload["milestones"] = [_milestone_row(
            ms, status, progress_by_id.get(mid, 0.0),
            missing_by_id.get(mid, []), include_diag=status != "done")]
        return tool_result(json.dumps(payload, separators=(",", ":")))

    if mpath is not None:
        if mpath not in mcp_milestones.MILESTONE_BY_ID:
            return tool_result("unknown milestone", is_error=True)
        chain = mcp_milestones.path_to(mpath, completed)
        rows = []
        for qid in chain:
            status = mcp_milestones.status_of(qid, completed)
            rows.append(_milestone_row(
                mcp_milestones.MILESTONE_BY_ID[qid], status,
                progress_by_id.get(qid, 0.0), missing_by_id.get(qid, []),
                include_diag=status != "done"))
        payload["path_to"] = mpath
        payload["already_done"] = not chain
        payload["milestones"] = rows
        return tool_result(json.dumps(payload, separators=(",", ":")))

    # Browse mode (filter defaults to available when unset).
    want = mfilter if mfilter is not None else "available"
    rows = []
    for ms in mcp_milestones.MILESTONES:
        status = mcp_milestones.status_of(ms.id, completed)
        if want != "all" and status != want:
            continue
        if not include_optional and ms.optional:
            continue
        rows.append(_milestone_row(
            ms, status, progress_by_id.get(ms.id, 0.0),
            missing_by_id.get(ms.id, []),
            include_diag=status == "available"))
    payload["milestones"] = rows
    return tool_result(json.dumps(payload, separators=(",", ":")))


def call_chat_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Post intentional `[Clanker] …` chat via factogent.announce (#293)."""
    if not isinstance(arguments, dict):
        return tool_result(ERR_ARGS, is_error=True)
    for key in arguments:
        if key != "message":
            return tool_result(ERR_ARGS, is_error=True)
    message = arguments.get("message")
    if not isinstance(message, str) or message == "":
        return tool_result(ERR_ARGS, is_error=True)

    formatted = format_chat_message(message)
    try:
        args_json = json.dumps({"message": formatted}, separators=(",", ":"))
    except (TypeError, ValueError):
        return tool_result(ERR_ARGS, is_error=True)
    err = validate_args_json(args_json)
    if err:
        return tool_result(err, is_error=True)
    # Do not maybe_announce("chat") — the message is already the visible line.
    try:
        out = remote_call_with_args("announce", args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_action_result(out, fn="announce")


def call_craft_queue_tool() -> dict[str, Any]:
    """Zero-arg get_craft_queue with completeness-checked decode."""
    maybe_announce("get_craft_queue")
    try:
        out = remote_call("get_craft_queue")
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_craft_queue_result(out)


def _check_inventory_completeness(inv: dict[str, Any]) -> bool:
    """Return True when distinct/count/items agree; False → inventory incomplete."""
    distinct = inv.get("distinct")
    count = inv.get("count")
    items = inv.get("items")
    if not isinstance(distinct, int) or distinct < 0:
        return False
    if not isinstance(count, int) or count < 0:
        return False

    # helpers.table_to_json encodes an empty Lua table as {}; normalize to [].
    if isinstance(items, dict) and len(items) == 0:
        items = []
        inv["items"] = items

    if not isinstance(items, list) or len(items) != distinct:
        return False

    total = 0
    for row in items:
        if not isinstance(row, dict):
            return False
        row_count = row.get("count")
        if not isinstance(row_count, int):
            return False
        total += row_count
    return total == count


def decode_inventory_result(raw: str) -> dict[str, Any]:
    """Decode get_inventory: normalize empty items and enforce completeness."""
    obj, err = _parse_ok_envelope(raw, fn="get_inventory")
    if err is not None:
        return err
    assert obj is not None

    inventories = obj.get("inventories")
    if not isinstance(inventories, dict):
        return tool_result(ERR_INVENTORY_INCOMPLETE, is_error=True)

    for key in _INVENTORY_KEYS:
        inv = inventories.get(key)
        if not isinstance(inv, dict) or not _check_inventory_completeness(inv):
            return tool_result(ERR_INVENTORY_INCOMPLETE, is_error=True)

    return tool_result(json.dumps(obj, separators=(",", ":")))


def call_inventory_tool() -> dict[str, Any]:
    """Zero-arg get_inventory with completeness-checked decode."""
    maybe_announce("get_inventory")
    try:
        out = remote_call("get_inventory")
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_inventory_result(out)


def decode_entity_inventory_result(raw: str) -> dict[str, Any]:
    """Decode get_entity_inventory: dynamic fuel/input/output keys + completeness."""
    obj, err = _parse_ok_envelope(raw, fn="get_entity_inventory")
    if err is not None:
        return err
    assert obj is not None

    inventories = obj.get("inventories")
    if not isinstance(inventories, dict) or len(inventories) == 0:
        return tool_result(ERR_INVENTORY_INCOMPLETE, is_error=True)

    for key, inv in inventories.items():
        if key not in _ENTITY_INVENTORY_KEYS:
            return tool_result(ERR_INVENTORY_INCOMPLETE, is_error=True)
        if not isinstance(inv, dict) or not _check_inventory_completeness(inv):
            return tool_result(ERR_INVENTORY_INCOMPLETE, is_error=True)

    return tool_result(json.dumps(obj, separators=(",", ":")))


def call_entity_inventory_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Argument-carrying get_entity_inventory with completeness-checked decode."""
    try:
        args_json = json.dumps(arguments, separators=(",", ":"))
    except (TypeError, ValueError):
        return tool_result(ERR_ARGS, is_error=True)
    err = validate_args_json(args_json)
    if err:
        return tool_result(err, is_error=True)
    maybe_announce("get_entity_inventory", arguments)
    try:
        out = remote_call_with_args("get_entity_inventory", args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_entity_inventory_result(out)
