#!/usr/bin/env python3
"""No-LLM assembler craft+place vertical (#290): unlock → craft → place → verify.

Bootstrap path (sole documented live path): **test-only RCON tech unlock** for
``automation`` plus RCON-give of plates/gears/circuits — not lab compose / pack
give (#261). Skill/play path stays honest ``lab-research-automation`` + gather.
Assertion path uses MCP ``craft`` / ``place`` / ``observe`` only — never
``set_recipe``, never free ``create_entity``.
Disposable world contract: map-gen seed ``1111111111`` — the single QA baseline (#284/#288/#767).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT / "factorio-mcp",):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402

ASSEMBLER = "assembling-machine-1"
POLL_S, CRAFT_POLLS = 0.5, 120
EXIT_OK, EXIT_MCP, EXIT_CRAFT, EXIT_PLACE, EXIT_HELD, EXIT_PLACED = 0, 2, 3, 4, 5, 6
REASON = {
    EXIT_MCP: "mcp failed",
    EXIT_CRAFT: "craft refused",
    EXIT_PLACE: "place refused",
    EXIT_HELD: "assembler not held",
    EXIT_PLACED: "assembler not placed",
}
# Offsets from agent for a 3×3 footprint; prefer clear ground near spawn.
PLACE_OFFSETS = ((4, 0), (5, 0), (4, 1), (-4, 0), (0, 4), (6, 0), (-5, 0), (0, -4), (3, 3), (-3, 3))
# Stand west of place center — outside assembling-machine-1 ~3×3 half-extent (~1.5),
# still inside character build_distance. Do **not** move onto the place tile (#309).
PLACE_STAND_CLEAR = 3.0


def stand_clear_of_place(fx: float, fy: float) -> tuple[float, float]:
    """Stand outside the 3×3 footprint so can_place_entity is not blocked by the character."""
    return fx - PLACE_STAND_CLEAR, fy


def tool_call(session: Any, name: str, arguments: dict | None = None) -> dict[str, Any]:
    result = session.request("tools/call", {"name": name, "arguments": arguments or {}}).get("result")
    if not isinstance(result, dict):
        raise RuntimeError("mcp failed")
    return result


def tool_text(result: dict[str, Any]) -> str:
    content = result.get("content") or []
    text = content[0].get("text") if content else ""
    return text if isinstance(text, str) else ""


def ok_json(session: Any, name: str, args: dict | None = None) -> dict[str, Any]:
    result = tool_call(session, name, args or {})
    if result.get("isError"):
        raise RuntimeError(tool_text(result) or "mcp failed")
    return json.loads(tool_text(result))


def agent_xy(session: Any) -> tuple[float, float]:
    pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
    return float(pos.get("x") or 0.0), float(pos.get("y") or 0.0)


def wait_settle(session: Any, *, sleep_fn: Callable[[float], None], rounds: int = 16) -> None:
    for _ in range(rounds):
        sleep_fn(POLL_S)
        agent = ok_json(session, "get_state").get("agent") or {}
        if not agent.get("moving"):
            return


def main_count(inventory: dict[str, Any], name: str) -> int:
    main = ((inventory.get("inventories") or {}).get("main") or {}).get("items") or []
    total = 0
    for row in main:
        if isinstance(row, dict) and row.get("name") == name:
            total += int(row.get("count") or 0)
    return total


def entity_placed(
    observe: dict[str, Any],
    name: str,
    *,
    observe_counts: dict[str, Any] | None = None,
) -> bool:
    """Player-force non-ghost ``name`` row in observe, or observe_counts.counts[name]."""
    for ent in observe.get("entities") or []:
        if isinstance(ent, dict) and ent.get("name") == name and not ent.get("ghost"):
            if ent.get("force") in (None, "", "player"):
                return True
    if isinstance(observe_counts, dict):
        counts = observe_counts.get("counts") or {}
        if isinstance(counts, dict) and int(counts.get(name) or 0) >= 1:
            return True
    return False


def queue_size(queue: dict[str, Any]) -> int:
    rows = queue.get("queue") or queue.get("crafting_queue") or []
    if isinstance(rows, list):
        return len(rows)
    return 0


def craft_assembler(session: Any, *, count: int, sleep_fn: Callable[[float], None]) -> None:
    before = main_count(ok_json(session, "get_inventory"), ASSEMBLER)
    craft = tool_call(session, "craft", {"recipe": ASSEMBLER, "count": count})
    if craft.get("isError"):
        raise RuntimeError(tool_text(craft) or "craft refused")
    for _ in range(CRAFT_POLLS):
        sleep_fn(POLL_S)
        held = main_count(ok_json(session, "get_inventory"), ASSEMBLER)
        if held >= before + count:
            return
        if queue_size(ok_json(session, "get_craft_queue")) == 0:
            held = main_count(ok_json(session, "get_inventory"), ASSEMBLER)
            if held >= before + count:
                return
            break
    raise RuntimeError("craft refused")


def find_player_assembler(session: Any) -> tuple[float, float] | None:
    x, y = agent_xy(session)
    obs = ok_json(
        session,
        "observe",
        {"x": x, "y": y, "radius": 64, "name": ASSEMBLER, "offset": 0, "limit": 20},
    )
    for ent in obs.get("entities") or []:
        if not isinstance(ent, dict) or ent.get("name") != ASSEMBLER or ent.get("ghost"):
            continue
        if ent.get("force") not in (None, "player"):
            continue
        p = ent.get("position") or {}
        return float(p.get("x") or 0), float(p.get("y") or 0)
    return None


def place_assembler(session: Any, *, sleep_fn: Callable[[float], None]) -> tuple[float, float]:
    existing = find_player_assembler(session)
    if existing is not None:
        return existing
    ax, ay = agent_xy(session)
    for ox, oy in PLACE_OFFSETS:
        fx, fy = ax + ox, ay + oy
        sx, sy = stand_clear_of_place(fx, fy)
        tool_call(session, "move", {"x": sx, "y": sy})
        wait_settle(session, sleep_fn=sleep_fn)
        place = tool_call(session, "place", {"name": ASSEMBLER, "x": fx, "y": fy})
        if not place.get("isError"):
            p = json.loads(tool_text(place))["position"]
            return float(p["x"]), float(p["y"])
    raise RuntimeError("place refused")


def run_vertical(
    session: Any,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    ensure_automation: Callable[[Any], None] | None = None,
    craft_count: int = 2,
) -> tuple[int, dict[str, Any]]:
    """Craft → place → verify player-force assembling-machine-1.

    Live ``ensure_automation`` may RCON-unlock ``automation`` and give ingredients;
    assertion uses MCP craft/place only. Default ``craft_count=2`` leaves one held
    after place so held+placed verify together (curriculum gate: MCP
    ``get_milestones``, #814 — no shell/predicate verifier).
    """
    summary: dict[str, Any] = {
        "status": "started",
        "bootstrap": "test-only-tech-unlock",
        "map_gen_seed": 1111111111,
    }
    try:
        if not ping_ok(tool_call(session, "ping", {})):
            return EXIT_MCP, {**summary, "status": "mcp failed", "step": "ping"}
        if ensure_automation is not None:
            ensure_automation(session)
            summary["automation"] = "unlocked"
        item = ok_json(session, "get_item", {"name": ASSEMBLER})
        summary["get_item"] = {
            "name": ASSEMBLER,
            "unlocked": item.get("unlocked"),
            "matched": item.get("matched"),
        }
        craft_assembler(session, count=craft_count, sleep_fn=sleep_fn)
        held_count = main_count(ok_json(session, "get_inventory"), ASSEMBLER)
        summary["assembling_machine_held"] = {
            "ok": held_count >= 1,
            "detail": {"held": held_count},
        }
        if held_count < 1:
            return EXIT_HELD, {**summary, "status": "assembler not held"}
        ax, ay = place_assembler(session, sleep_fn=sleep_fn)
        summary["assembler"] = {"x": ax, "y": ay}
        placed_ok = entity_placed(
            ok_json(
                session,
                "observe",
                {"x": ax, "y": ay, "radius": 8, "name": ASSEMBLER, "offset": 0, "limit": 10},
            ),
            ASSEMBLER,
            observe_counts=ok_json(
                session, "observe_counts", {"x": ax, "y": ay, "radius": 8, "name": ASSEMBLER}
            ),
        )
        summary["assembling_machine_placed"] = {
            "ok": placed_ok,
            "detail": {"assembling_machine": placed_ok},
        }
        if not placed_ok:
            return EXIT_PLACED, {**summary, "status": "assembler not placed"}
        summary["status"] = "ok"
        return EXIT_OK, summary
    except RuntimeError as exc:
        msg = str(exc)
        code = {
            "craft refused": EXIT_CRAFT,
            "place refused": EXIT_PLACE,
            "assembler not held": EXIT_HELD,
            "assembler not placed": EXIT_PLACED,
        }.get(msg, EXIT_MCP)
        if "recipe locked" in msg or "missing ingredients" in msg:
            code = EXIT_CRAFT
        return code, {**summary, "status": REASON.get(code, "mcp failed"), "reason": msg}
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return EXIT_MCP, {**summary, "status": "mcp failed", "reason": str(exc)}


def live_bootstrap_automation(session: Any) -> None:
    """Sole live bootstrap: test-only RCON unlock ``automation`` + give craft ingredients.

    Not lab compose / pack-give (#261). Play/skill path stays honest research + gather.
    """
    del session
    from live_tests.support import _insert_items, _set_technologies_researched

    _set_technologies_researched(["automation"], True)
    # Enough for two assemblers (classic 9 plate / 5 gear / 3 circuit each); confirm live via get_item.
    _insert_items(
        {
            "iron-plate": 24,
            "iron-gear-wheel": 12,
            "electronic-circuit": 8,
        }
    )


def main(argv: list[str] | None = None) -> int:
    del argv
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_vertical(session, ensure_automation=live_bootstrap_automation)
        print(json.dumps(summary, sort_keys=True), flush=True)
        if code != EXIT_OK:
            print(REASON.get(code, "failed"), file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
