#!/usr/bin/env python3
"""No-LLM lab research vertical (#252 / #261): place → power → feed → set_research → verify.

Bootstrap path (sole documented live path): **test-only RCON unlock** of the
``automation-science-pack`` technology plus RCON-give of ``lab`` + packs, then
optional power fixture. RCON-give of packs alone does **not** unlock the 2.1
prereq (#261). Honest play/skill path: craft a ``lab`` item (after ``electronics``)
so the ``craft-item: lab`` trigger researches ``automation-science-pack``, then
craft packs and build steam honestly. Never ``automation.researched=true`` on
the assertion path.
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

LAB, PACK, TECH, PACK_TECH = "lab", "automation-science-pack", "automation", "automation-science-pack"
POLL_S, RESEARCH_POLLS = 0.5, 600
EXIT_OK, EXIT_MCP, EXIT_PLACE, EXIT_FEED, EXIT_SET, EXIT_WAIT = 0, 2, 3, 4, 5, 6
REASON = {
    EXIT_MCP: "mcp failed",
    EXIT_PLACE: "place refused",
    EXIT_FEED: "feed refused",
    EXIT_SET: "set_research refused",
    EXIT_WAIT: "research incomplete",
}
LAB_OFFSETS = ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0), (-3, 0), (0, -2))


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


def find_player_lab(session: Any) -> tuple[float, float] | None:
    x, y = agent_xy(session)
    obs = ok_json(session, "observe", {"x": x, "y": y, "radius": 64, "name": LAB, "offset": 0, "limit": 20})
    for ent in obs.get("entities") or []:
        if not isinstance(ent, dict) or ent.get("name") != LAB or ent.get("ghost"):
            continue
        if ent.get("force") not in (None, "player"):
            continue
        p = ent.get("position") or {}
        return float(p.get("x") or 0), float(p.get("y") or 0)
    return None


def place_lab(session: Any, *, sleep_fn: Callable[[float], None]) -> tuple[float, float]:
    existing = find_player_lab(session)
    if existing is not None:
        return existing
    ax, ay = agent_xy(session)
    for ox, oy in LAB_OFFSETS:
        fx, fy = ax + ox, ay + oy
        tool_call(session, "move", {"x": fx, "y": fy})
        wait_settle(session, sleep_fn=sleep_fn)
        place = tool_call(session, "place", {"name": LAB, "x": fx, "y": fy})
        if not place.get("isError"):
            p = json.loads(tool_text(place))["position"]
            return float(p["x"]), float(p["y"])
    raise RuntimeError("place refused")


def tech_researched(research: Any, name: str) -> bool:
    """True when ``get_research`` shows ``name`` with ``researched=true``."""
    if not isinstance(research, dict):
        return False
    for row in research.get("technologies") or []:
        if isinstance(row, dict) and row.get("name") == name and row.get("researched") is True:
            return True
    return False


def entity_placed(observe: Any, name: str) -> bool:
    """Player-force non-ghost ``name`` row in an observe payload."""
    if not isinstance(observe, dict):
        return False
    for ent in observe.get("entities") or []:
        if isinstance(ent, dict) and ent.get("name") == name and not ent.get("ghost"):
            if ent.get("force") in (None, "", "player"):
                return True
    return False


def feed_lab(session: Any, lx: float, ly: float, *, count: int, sleep_fn: Callable[[float], None]) -> None:
    tool_call(session, "move", {"x": lx, "y": ly})
    wait_settle(session, sleep_fn=sleep_fn)
    feed = tool_call(
        session,
        "insert",
        {"x": lx, "y": ly, "name": LAB, "item": PACK, "inventory": "input", "count": count},
    )
    if feed.get("isError"):
        raise RuntimeError(tool_text(feed) or "feed refused")


def set_and_wait(session: Any, *, sleep_fn: Callable[[float], None]) -> dict[str, Any]:
    ok_json(session, "get_research", {"filter": "available", "name": TECH})
    queued = tool_call(session, "set_research", {"name": TECH})
    if queued.get("isError"):
        done = ok_json(session, "get_research", {"filter": "researched", "name": TECH})
        if tech_researched(done, TECH):
            return done
        raise RuntimeError(tool_text(queued) or "set_research refused")
    for _ in range(RESEARCH_POLLS):
        last = ok_json(session, "get_research", {"filter": ["researched", "current"], "name": TECH})
        if tech_researched(last, TECH):
            return last
        sleep_fn(POLL_S)
    raise RuntimeError("research incomplete")


def run_vertical(
    session: Any,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    ensure_fixture: Callable[[Any], None] | None = None,
    ensure_power: Callable[[Any], None] | None = None,
    pack_count: int = 10,
) -> tuple[int, dict[str, Any]]:
    """Place → optional power → feed → set_research → automation researched.

    Live may pass ``ensure_fixture`` (test-only unlock ``automation-science-pack``
    tech + give lab/packs) and ``ensure_power`` (EEI/steam). Play/skill path uses
    honest lab craft + steam — never invent packs or ``researched=true`` cheats on
    the assertion path.
    """
    summary: dict[str, Any] = {
        "status": "started",
        "bootstrap": "test-only-pack-tech-unlock",
        "map_gen_seed": 1111111111,
    }
    try:
        if not ping_ok(tool_call(session, "ping", {})):
            return EXIT_MCP, {**summary, "status": "mcp failed", "step": "ping"}
        if ensure_fixture is not None:
            ensure_fixture(session)
            summary["fixture"] = "ensured"
        lx, ly = place_lab(session, sleep_fn=sleep_fn)
        summary["lab"] = {"x": lx, "y": ly}
        lab_ok = entity_placed(
            ok_json(session, "observe", {"x": lx, "y": ly, "radius": 8, "name": LAB, "offset": 0, "limit": 10}),
            LAB,
        )
        summary["lab_placed"] = {"ok": lab_ok, "detail": {"lab": lab_ok}}
        if not lab_ok:
            return EXIT_PLACE, {**summary, "status": "place refused"}
        if ensure_power is not None:
            ensure_power(session)
            summary["power"] = "ensured"
        feed_lab(session, lx, ly, count=pack_count, sleep_fn=sleep_fn)
        summary["fed"] = pack_count
        research = set_and_wait(session, sleep_fn=sleep_fn)
        researched = tech_researched(research, TECH)
        summary["automation_researched"] = {
            "ok": researched,
            "detail": {"technology": TECH, "researched": researched},
        }
        if not researched:
            return EXIT_WAIT, {**summary, "status": "research incomplete"}
        summary["status"] = "ok"
        return EXIT_OK, summary
    except RuntimeError as exc:
        msg = str(exc)
        code = {
            "place refused": EXIT_PLACE,
            "feed refused": EXIT_FEED,
            "research incomplete": EXIT_WAIT,
        }.get(msg, EXIT_MCP)
        if "set_research" in msg or "cannot research" in msg:
            code = EXIT_SET
        if msg.startswith("insert") or "feed" in msg:
            code = EXIT_FEED
        return code, {**summary, "status": REASON.get(code, "mcp failed"), "reason": msg}
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return EXIT_MCP, {**summary, "status": "mcp failed", "reason": str(exc)}


def live_bootstrap_lab_research(session: Any) -> None:
    """Sole live inventory/tech bootstrap (#261): unlock pack tech + give lab/packs.

    Factorio 2.1: technology ``automation`` requires researched
    ``automation-science-pack``. That tech's trigger is ``craft-item: lab`` — RCON
    give of packs (or of a lab **item**) does **not** fire it. Test-only
    ``.researched=true`` on the pack tech is OK here; never on ``automation``
    (assertion path). Play/skill: honest lab craft after ``electronics``.
    """
    del session
    from live_tests.support import _insert_items, _set_technologies_researched

    _set_technologies_researched([PACK_TECH], True)
    _insert_items({LAB: 1, PACK: 10})


def live_ensure_power(session: Any) -> None:
    """Test-only: EEI + pole beside the nearest player lab so packs can consume.

    Play/skill path builds offshore-pump → boiler → steam-engine + poles honestly.
    """
    del session
    from live_tests.support import _rcon_exec

    lua = (
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "if not surf or not force then rcon.print('no-surf'); return end;"
        "local labs=surf.find_entities_filtered{name='lab',force=force};"
        "if #labs==0 then rcon.print('no-lab'); return end;"
        "local p=labs[1].position;"
        "local eei=surf.create_entity{name='electric-energy-interface',"
        "position={p.x+3,p.y},force=force,raise_built=false};"
        "if eei and eei.valid then "
        "eei.power_production=10000000; eei.electric_buffer_size=10000000 end;"
        "local pole=surf.create_entity{name='small-electric-pole',"
        "position={p.x+1.5,p.y},force=force,raise_built=false};"
        "rcon.print((eei and eei.valid and pole and pole.valid) and 'ok' or 'fail')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    if "ok" not in out:
        raise RuntimeError(f"power fixture failed: {out!r}")


def main(argv: list[str] | None = None) -> int:
    del argv
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_vertical(
            session,
            ensure_fixture=live_bootstrap_lab_research,
            ensure_power=live_ensure_power,
        )
        print(json.dumps(summary, sort_keys=True), flush=True)
        if code != EXIT_OK:
            print(REASON.get(code, "failed"), file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
