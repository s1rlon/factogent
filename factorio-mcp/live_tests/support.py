#!/usr/bin/env python3
"""Optional live RCON tests (FACTOGENT_LIVE=1) against a running Factorio.

Headless-safe: actor SoT is the mod-owned orphan character (#341). Optional map
blip is a force chart tag text ``Clanker``. A connected Clanker client is not
required for writes.

**Seed-agnostic (#767):** fixtures discover map features at runtime
(``_nearest_placeable_ore``, ``_discover_deep_water_tile``,
``_discover_cliff_area``) or use spawn-relative coordinates; nothing is
pinned to retired-seed map coords. Runs against the disposable QA world
(baseline seed ``1111111111``; fresh ``reset-qa-world.sh`` +
``start-server.sh``).

**#832 split:** the 53 live tests moved to
``live_tests/test_live_<domain>.py`` (core / movement / vision / building /
production); this module keeps the shared fixtures and the ``LiveTestCase``
base class (the former ``TestLive`` machinery). ``factorio-mcp/test_live.py``
is a ``load_tests`` shim so historical entry points keep working without
double discovery.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import unittest
from typing import Any

from mcp_constants import CHARACTER_RESOURCE_REACH_DISTANCE
from mcp_test_support import ROOT, McpSession, version_pins


def _inv_count(inventory: Any, name: str) -> int:
    if not isinstance(inventory, list):
        return 0
    total = 0
    for row in inventory:
        if isinstance(row, dict) and row.get("name") == name:
            total += int(row.get("count") or 0)
    return total


#: Persistent RCON connection for the live-test process (#831): one TCP +
#: auth handshake per process instead of per call (~1,000 handshakes were
#: pure overhead). Auto-reconnects once on OSError/RconError (covers QA-world
#: restarts between runs). The suite is single-threaded, so no lock is needed.
_RCON_CLIENT: Any = None


def _rcon_exec(body: str) -> str:
    """RCON for live asserts (gun slot / recreate). Never log the password."""
    global _RCON_CLIENT
    sys.path.insert(0, str(ROOT / "factorio-api"))
    from rcon_client import RconClient, RconError, load_password  # type: ignore

    for attempt in (0, 1):
        try:
            if _RCON_CLIENT is None:
                host = os.environ.get("FACTOGENT_RCON_HOST", "127.0.0.1")
                port = int(os.environ.get("FACTOGENT_RCON_PORT", "27015"))
                _RCON_CLIENT = RconClient(host, port, load_password(None))
            return _RCON_CLIENT.command(body)
        except (OSError, RconError):
            if attempt == 1:
                raise
            try:
                if _RCON_CLIENT is not None:
                    _RCON_CLIENT.close()
            finally:
                _RCON_CLIENT = None


# --- #831 live-suite speedup: game.speed boost + shared session + ticks ---

#: FACTOGENT_LIVE_SPEED: game.speed multiplier for the live suite. Default 12.0,
#: clamped to [1.0, 20.0]; ``1.0`` disables the speedup (real-time debugging).
#: Engine: ``game.speed`` is an RW float (1.0 = 60 UPS, min 0.01), so boosts
#: compress wall time while every wait stays on real game ticks. 12.0 chosen
#: per #831 review (within clamp; 16+ risks UPS drops that erase the gain).
_LIVE_SPEED_DEFAULT = 12.0


def _live_speed() -> float:
    try:
        speed = float(os.environ.get("FACTOGENT_LIVE_SPEED", ""))
    except ValueError:
        speed = _LIVE_SPEED_DEFAULT
    if not speed:
        speed = _LIVE_SPEED_DEFAULT
    return max(1.0, min(20.0, speed))


_LIVE_SPEED = _live_speed()


def _poll(original: float) -> float:
    """Poll cadence: tightened at boosted speed (#831), original at 1×.

    Keeps ``FACTOGENT_LIVE_SPEED=1`` debug budgets generous (plan risk note)
    while boosted runs poll fast to match the tick rate. 0.02s (was 0.05) is
    safe now that RCON calls no longer pay a 200ms drain stall (#831 step 1).
    """
    return 0.02 if _LIVE_SPEED > 1.0 else original


def _set_game_speed(speed: float) -> float:
    """Set ``game.speed`` via console and read it back — ONE RCON call (#831).

    ``game.speed = …; rcon.print(tostring(game.speed))`` is a single Lua
    chunk, so set + readback share one packet/response instead of two.
    """
    out = _rcon_exec(
        f"/silent-command game.speed = {speed!r}; "
        "rcon.print(tostring(game.speed))"
    )
    try:
        return float(out.strip())
    except ValueError:
        return speed


def _current_tick(session: McpSession) -> int:
    """Live game tick via read-only ``get_state`` (no RCON path needed)."""
    state = session.request(
        "tools/call", {"name": "get_state", "arguments": {}}
    )
    return int(json.loads(state["result"]["content"][0]["text"])["tick"])


def _wait_ticks(
    session: McpSession, n_ticks: int, *, timeout_s: float = 120.0
) -> None:
    """Wait until the game has advanced ``n_ticks`` on the real tick counter.

    Tick-aware replacement for fixed wall-clock sleeps (#831): fast at boosted
    ``game.speed`` and immune to CPU hiccups; wall-clock ``timeout_s`` bounds
    the wait when ticks stall.
    """
    start = _current_tick(session)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        time.sleep(_poll(0.3))
        if _current_tick(session) - start >= n_ticks:
            return


class _SharedMcpSession:
    """Per-test handle on the class-level session (#831).

    ``close()`` is a no-op — the shared session lives until ``tearDownClass``
    (one ``server.py`` spawn for the whole suite instead of 53). Tests needing
    a custom ``env=`` keep opening their own scoped ``McpSession(env=...)``.

    ``request`` also records whether the test invoked ``move``/``mine``
    (#831): ``tearDown`` only pays the settle poll for those tests.
    """

    def __init__(self, session: McpSession) -> None:
        self._session = session
        self.invoked_move_mine = False

    def request(self, method: str, params: dict | None = None) -> dict:
        reply = self._session.request(method, params)
        if (
            method == "tools/call"
            and isinstance(params, dict)
            and params.get("name") in ("move", "mine")
        ):
            self.invoked_move_mine = True
        return reply

    def reset_flags(self) -> None:
        self.invoked_move_mine = False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._session, name)

    def close(self) -> None:
        return None


def _agent_resolve_prelude() -> str:
    """Lua prelude resolving the agent character via the mod remote interface.

    Console ``storage`` is scenario storage, **not** factogent-api mod storage
    (#248/#310 — Factorio 2.x isolates mod ``storage``), so ``storage.agent_*``
    reads from ``/silent-command`` are silently nil and every fixture that used
    them became a no-op (#767 live triage). Resolve the unit through
    ``get_state``; fall back to the first player-force character when no agent
    exists (the practical #310 path). Defines ``unit``/``surf``/``force``; match
    characters with ``e.valid and ((unit and e.unit_number==unit) or (not unit))``.
    """
    return (
        "local raw=remote.call('factogent','get_state');"
        "local data=(type(raw)=='string' and helpers.json_to_table(raw)) or raw;"
        "local unit=data and data.agent and data.agent.unit_number;"
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
    )


def _force_recreate_agent_character() -> None:
    """Destroy orphan agent so next ensure creates a fresh body.

    Console ``/silent-command`` cannot clear mod ``storage``; destroying the
    orphan body makes ``find_agent_character`` miss so ``ensure`` recreates.
    Leaves bootstrap flag alone so ticks do not auto-respawn (#225). Note the
    mod grants baseline starters **once per save** (``agent_starters_granted``
    in mod storage, unreachable from console) — a recreated body is empty.

    Restore pairing (#791): the fresh body only exists after the test's next
    **write** MCP call (read tools never spawn — #105/#225), so a restore here
    would silently no-op. Tests that need the baseline call
    ``_restore_baseline_starters()`` **after** their write ensure recreates
    the body; the burner-plates smoke self-heals with
    ``_restore_baseline_starters(wood_target=2)`` before ``run_vertical`` so
    reused saves (suite tests + the smoke itself consume starters) stay green.
    """
    lua = (
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and (e.player==nil or not e.player.valid) then e.destroy() end end end;"
        "rcon.print('ok')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"recreate prep failed: {out!r}"


def _gun_ammo_counts() -> dict[str, int]:
    """Inspect character gun/ammo slots via RCON (main get_state inventory omits them)."""
    lua = (
        _agent_resolve_prelude()
        + "local pistol,mag=0,0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local guns=e.get_inventory(defines.inventory.character_guns);"
        "local ammo=e.get_inventory(defines.inventory.character_ammo);"
        "if guns then pistol=guns.get_item_count('pistol') end;"
        "if ammo then mag=ammo.get_item_count('firearm-magazine') end;"
        "break end end end;"
        "rcon.print(helpers.table_to_json({pistol=pistol,magazine=mag}))"
    )
    raw = _rcon_exec(f"/silent-command {lua}")
    return json.loads(raw)


def _restore_baseline_starters(*, wood_target: int = 1) -> None:
    """Test-only fixture: top the agent up to the project baseline starters.

    The mod grants baseline starters **once per save** (``agent_starters_granted``
    in mod storage — console cannot clear it, #767), so tests that run after a
    body-recreate cycle or an inventory-clearing fixture cannot re-trigger the
    grant. This restores the post-grant world state (#338 baseline: drill,
    furnace, wood ×1 in main; pistol in the gun slot; 2 magazines in ammo) so
    downstream assertions see a granted world. Idempotent: only tops up gaps.

    ``wood_target`` raises the wood top-up above baseline when a consumer needs
    more fuel than one wood: the burner-plates smoke fuels the drill **and**
    the furnace from main (2 fuel) and passes ``wood_target=2`` (#791).

    Fails loudly when no agent character exists — the top-up would otherwise
    silently no-op and downstream tests would fail with a confusing message.
    """
    lua = (
        _agent_resolve_prelude()
        + "local restored,found=0,0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "found=1;"
        "local function topup(inv,name,target) "
        "if inv then local have=inv.get_item_count(name); "
        "if have<target then inv.insert({name=name,count=target-have}); restored=restored+1 end end end;"
        "topup(e.get_main_inventory(),'burner-mining-drill',1);"
        "topup(e.get_main_inventory(),'stone-furnace',1);"
        f"topup(e.get_main_inventory(),'wood',{int(wood_target)});"
        "topup(e.get_inventory(defines.inventory.character_guns),'pistol',1);"
        "topup(e.get_inventory(defines.inventory.character_ammo),'firearm-magazine',2);"
        "break end end end;"
        "if found==0 then rcon.print('no-agent-character') "
        "else rcon.print(tostring(restored)) end"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), (
        f"restore baseline starters failed "
        f"(no agent character to top up?): {out!r}"
    )


def _insert_iron_plates(count: int = 200) -> None:
    """Test-only RCON fixture: insert iron plates into the agent character main inventory."""
    _insert_items({"iron-plate": count})


def _insert_items(counts: dict[str, int]) -> None:
    """Test-only RCON fixture: insert named items into the agent character main inventory.

    Resolves the agent via ``remote.call('factogent','get_state')`` — ``/silent-command``
    ``storage`` is scenario storage, not factogent-api mod storage (#248 / #310).
    """
    parts: list[str] = []
    for name, count in counts.items():
        n = int(count)
        if n <= 0:
            continue
        safe = name.replace("'", "")
        parts.append(f"n=n+e.insert({{name='{safe}',count={n}}});")
    assert parts, "insert_items requires at least one positive count"
    body = "".join(parts)
    # Prefer unit from get_state; fall back to first player-force character when
    # get_state has no agent payload (same practical path QA used on #310).
    lua = _agent_resolve_prelude() + (
        "local n=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        f"{body}"
        "break end end end;"
        "rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit() and int(out.strip()) > 0, f"insert items failed: {out!r}"


def _drop_main_items(counts: dict[str, int]) -> None:
    """Test-only RCON fixture: remove up to ``count`` of each named item from main.

    Mirror of ``_insert_items`` via ``LuaInventory.remove``. Used to clean
    consumer residue (e.g. the burner smoke's taken plate) so the next run's
    exact-baseline assertions start clean (#791). Removing zero is fine —
    the item may simply not be held.
    """
    parts: list[str] = []
    for name, count in counts.items():
        n = int(count)
        if n <= 0:
            continue
        safe = name.replace("'", "")
        parts.append(
            f"local inv=e.get_main_inventory(); "
            f"if inv then n=n+inv.remove({{name='{safe}',count={n}}}); end;"
        )
    assert parts, "drop_items requires at least one positive count"
    body = "".join(parts)
    lua = _agent_resolve_prelude() + (
        "local n=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        f"{body}"
        "break end end end;"
        "rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), f"drop items failed: {out!r}"


def _clear_character_main() -> None:
    """Test-only: clear agent character main inventory."""
    lua = (
        _agent_resolve_prelude()
        + "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local inv=e.get_main_inventory(); if inv then inv.clear() end;"
        "break end end end;"
        "rcon.print('ok')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"clear main failed: {out!r}"


def _set_recipe_enabled(recipe: str, enabled: bool) -> None:
    """Test-only: force-enable or disable a recipe (not a player-path cheat)."""
    safe = recipe.replace("'", "")
    flag = "true" if enabled else "false"
    lua = (
        f"local r=game.forces['player'].recipes['{safe}'];"
        f"if r then r.enabled={flag}; rcon.print('ok') else rcon.print('missing') end"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"set_recipe_enabled {recipe}={enabled} failed: {out!r}"


def _set_technologies_researched(names: list[str], researched: bool = True) -> None:
    """Test-only fixture: set technology researched flags (not a player-path cheat)."""
    flag = "true" if researched else "false"
    parts = []
    for name in names:
        safe = name.replace("'", "")
        parts.append(
            f"local t=game.forces['player'].technologies['{safe}'];"
            f"if t then t.researched={flag} end;"
        )
    lua = "".join(parts) + "rcon.print('ok')"
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"set_technologies_researched failed: {out!r}"


def _item_production_input_count(item: str) -> int:
    """Test-only: force item production statistics input count on nauvis."""
    safe = item.replace("'", "")
    lua = (
        "local force=game.forces['player'];"
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local n=0;"
        "if force and surf then "
        f"n=force.get_item_production_statistics(surf).get_input_count('{safe}') or 0 "
        "end;"
        "rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().lstrip("-").isdigit(), f"production input count failed: {out!r}"
    return int(out.strip())


def _seed_production_input_count(item: str, count: int) -> None:
    """Test-only fixture: credit force production input count (seeded flow).

    Uses the same on_flow credit path as craft_stats (#235) so
    get_production_stats produced_total rises without a real craft.
    """
    safe = item.replace("'", "")
    lua = (
        "local force=game.forces['player'];"
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "if force and surf then "
        "force.get_item_production_statistics(surf)"
        f".on_flow('{safe}', {int(count)});"
        "end;"
        "rcon.print('ok')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"seed production input count failed: {out!r}"


def _recipe_enabled(recipe: str) -> bool:
    """Test-only: whether force recipe is enabled."""
    safe = recipe.replace("'", "")
    lua = (
        f"local r=game.forces['player'].recipes['{safe}'];"
        "if r and r.enabled then rcon.print('1') else rcon.print('0') end"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    return out.strip() == "1"


def _technology_researched(name: str) -> bool:
    """Test-only: whether a technology is researched (2.1-safe).

    ``LuaTechnology.level`` is 1-based and equals 1 both before and after
    research for single-level techs, so it cannot gate "never researched"
    (#768 review); the ``researched`` flag is the honest probe.
    """
    safe = name.replace("'", "")
    lua = (
        f"local t=game.forces['player'].technologies['{safe}'];"
        "if t then rcon.print(t.researched and '1' or '0') "
        "else rcon.print('-1') end"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    return out.strip() == "1"


def _main_item_count(name: str) -> int:
    """Test-only: count one item in agent character main via RCON."""
    safe = name.replace("'", "")
    lua = (
        _agent_resolve_prelude()
        + "local n=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        f"local inv=e.get_main_inventory(); if inv then n=inv.get_item_count('{safe}') end;"
        "break end end end;"
        "rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().lstrip("-").isdigit(), f"main count failed: {out!r}"
    return int(out.strip())


def _cancel_all_crafting() -> None:
    """Test-only teardown: cancel remaining crafts so later live tests start clean."""
    lua = (
        _agent_resolve_prelude()
        + "local cancelled=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "while e.crafting_queue_size and e.crafting_queue_size>0 do "
        "e.cancel_crafting{index=1}; cancelled=cancelled+1;"
        "if cancelled>500 then break end end;"
        "break end end end;"
        "rcon.print(tostring(cancelled))"
    )
    _rcon_exec(f"/silent-command {lua}")


# Common item names for the >20-distinct live fixture (vanilla base).
_DISTINCT_FIXTURE_ITEMS = (
    "iron-ore",
    "copper-ore",
    "coal",
    "stone",
    "wood",
    "iron-gear-wheel",
    "iron-stick",
    "copper-cable",
    "electronic-circuit",
    "pipe",
    "pipe-to-ground",
    "transport-belt",
    "underground-belt",
    "splitter",
    "inserter",
    "small-electric-pole",
    "medium-electric-pole",
    "radar",
    "lab",
    "assembling-machine-1",
    "offshore-pump",
    "boiler",
    "steam-engine",
    "wooden-chest",
    "iron-chest",
)


def _insert_distinct_main_items(names: tuple[str, ...] | list[str]) -> list[str]:
    """Test-only: insert one of each name into main; return names successfully inserted."""
    # Build a Lua list literal of names.
    quoted = ",".join(f"'{n}'" for n in names)
    lua = (
        "local names={" + quoted + "};"
        + _agent_resolve_prelude()
        + "local inserted={};"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local inv=e.get_main_inventory();"
        "if inv then for _,n in ipairs(names) do "
        "local got=inv.insert({name=n,count=1});"
        "if got and got>0 then inserted[#inserted+1]=n end end end;"
        "break end end end;"
        "rcon.print(helpers.table_to_json(inserted))"
    )
    raw = _rcon_exec(f"/silent-command {lua}")
    inserted = json.loads(raw)
    assert isinstance(inserted, list) and len(inserted) > 0, f"insert distinct failed: {raw!r}"
    return [str(n) for n in inserted]


def _remove_main_items(names: list[str]) -> None:
    """Test-only teardown: remove one of each inserted fixture name from main."""
    if not names:
        return
    quoted = ",".join(f"'{n}'" for n in names)
    lua = (
        "local names={" + quoted + "};"
        + _agent_resolve_prelude()
        + "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local inv=e.get_main_inventory();"
        "if inv then for _,n in ipairs(names) do inv.remove({name=n,count=1}) end end;"
        "break end end end;"
        "rcon.print('ok')"
    )
    _rcon_exec(f"/silent-command {lua}")


def _rcon_main_item_counts(names: list[str]) -> dict[str, int]:
    """Test-only: RCON get_item_count per name + total for main inventory."""
    quoted = ",".join(f"'{n}'" for n in names)
    lua = (
        "local names={" + quoted + "};"
        + _agent_resolve_prelude()
        + "local per={}; local total=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local inv=e.get_main_inventory();"
        "if inv then "
        "total=inv.get_item_count();"
        "for _,n in ipairs(names) do per[n]=inv.get_item_count(n) end end;"
        "break end end end;"
        "rcon.print(helpers.table_to_json({per=per,total=total}))"
    )
    raw = _rcon_exec(f"/silent-command {lua}")
    return json.loads(raw)


def _agent_unit_still_nil() -> bool:
    """True when the mod exposes no agent character (nothing to read/write).

    Console ``storage`` cannot see the mod's ``agent_character_unit_number``
    (#767), so ask the mod's own ``get_state``: no ``agent`` payload means no
    agent body exists (read tools must not spawn one).
    """
    raw = _rcon_exec(
        "/silent-command local raw=remote.call('factogent','get_state');"
        "local data=(type(raw)=='string' and helpers.json_to_table(raw)) or raw;"
        "rcon.print(data and data.agent and 'set' or 'nil')"
    )
    return "nil" in raw


def _insert_main_items(item: str, count: int) -> int:
    """Test-only RCON fixture: insert items into agent character main inventory.

    Console ``/silent-command`` cannot read mod ``storage`` — find the orphan
    player-force character on the surface instead of ``storage.agent_character_*``.
    """
    lua = (
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "local n=0;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and (e.player==nil or not e.player.valid) then "
        f"n=e.insert({{name='{item}',count={int(count)}}});"
        "break end end end;"
        "rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), f"insert {item} failed: {out!r}"
    inserted = int(out.strip())
    if count > 0:
        # Fail loudly on 0 inserts: a missing agent body used to pass "0"
        # silently and fixtures vanished without a trace (#732 live run).
        assert inserted > 0, f"inserted 0 of {count} {item}: {out!r}"
    return inserted


def _insert_main_items_batch(pairs: list[tuple[str, int]]) -> dict[str, int]:
    """Test-only RCON fixture: insert several stacks in ONE call (#831).

    Same agent resolution as ``_insert_main_items``; returns ``{item: inserted}``
    and fails loudly on a 0-insert for a positive count (mirrors the single
    helper's #732 guard).
    """
    assigns = "".join(
        f"n{i}=e.insert({{name='{item}',count={int(n)}}});"
        for i, (item, n) in enumerate(pairs)
    )
    collects = "".join(f"out[#out+1]=tostring(n{i});" for i in range(len(pairs)))
    lua = (
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "local out={};"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered"
        "{name='character',force=force}) do "
        "if e.valid and (e.player==nil or not e.player.valid) then "
        + assigns + collects +
        "break end end end;"
        "rcon.print(table.concat(out,','))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    counts = out.strip().split(",")
    assert len(counts) == len(pairs), f"batch insert failed: {out!r}"
    inserted: dict[str, int] = {}
    for (item, count), raw in zip(pairs, counts):
        assert raw.isdigit(), f"insert {item} failed: {out!r}"
        val = int(raw)
        if count > 0:
            assert val > 0, f"inserted 0 of {count} {item}: {out!r}"
        inserted[item] = val
    return inserted


def _nearest_placeable_ore(
    exclude: tuple[float, float] | None = None,
    min_dist: float = 0.0,
    cover: bool = False,
    name: str = "burner-mining-drill",
) -> tuple[float, float] | None:
    """Nearest non-oil resource within 48 tiles whose drill footprint passes
    the manual place check, or None.

    Factorio 2.1 ``require_resources_to_place`` (default true): a mining drill
    can only be hand-placed where its mining area touches a resource, so a
    hard-coded drill fixture position only works on ore-nearby seeds (#732).

    ``exclude``/``min_dist`` skip candidates within ``min_dist`` of a taken
    position (second drill fixture). ``cover`` also requires the derived
    north-facing cover tile ``(floor(x), floor(y)-1)`` — the 2×2 drill
    footprint origin is ``floor(request)``, so its north drop tile is one
    row above the ore row (live-verified #732 re-run) — to accept a
    wooden-chest (target-first cover fixture, #732 amendment). ``name``
    selects the drill prototype checked (#733: electric 3×3 needs a bigger
    patch); default burner 2×2 keeps #758 call sites unchanged.
    """
    excl_lua = ""
    if exclude is not None:
        excl_lua = (
            f"and (e.position.x-{exclude[0]:.4f})^2"
            f"+(e.position.y-{exclude[1]:.4f})^2>={min_dist * min_dist:.4f} "
        )
    cover_lua = ""
    if cover:
        cover_lua = (
            "if ok then "
            "local cp={x=math.floor(e.position.x)+0.5,"
            "y=math.floor(e.position.y)-0.5}; "
            "ok=s.can_place_entity{name='wooden-chest',position=cp,"
            "build_check_type=m,force=f}; end; "
        )
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "local f=game.forces['player'];"
        "local m=defines.build_check_type.manual;"
        "local cands={};"
        "for _,e in pairs(s.find_entities_filtered{type='resource'}) do "
        "if e.valid and e.name~='crude-oil' and e.amount>0 "
        "and e.position.x^2+e.position.y^2<=2304 "
        f"{excl_lua}then "
        "cands[#cands+1]=e end end;"
        "table.sort(cands,function(a,b) "
        "return a.position.x^2+a.position.y^2 "
        "< b.position.x^2+b.position.y^2 end);"
        "local found='none';"
        "for i=1,math.min(#cands,16) do "
        "local e=cands[i]; "
        f"local ok=s.can_place_entity{{name='{name}',"
        "position=e.position,build_check_type=m,force=f}; "
        f"{cover_lua}"
        "if ok then "
        "found=string.format('%.4f,%.4f',e.position.x,e.position.y); "
        "break end end;"
        "rcon.print(found)"
    )
    raw = _rcon_exec(f"/silent-command {lua}").strip()
    if raw in ("", "none"):
        return None
    x_s, y_s = raw.split(",")
    return float(x_s), float(y_s)


def _discover_deep_water_tile() -> tuple[float, float] | None:
    """Nearest non-shallow water tile within ±200 of spawn, or None (#767).

    ``move`` goal validation rejects water-collision tiles synchronously
    (``invalid destination``). The old gate pinned (-64,-57) deep water on
    retired seed 284042001; discover the engine-deep-water equivalent on
    whatever world is live instead of guessing (shallow water is walkable,
    so filter it out by name).
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "local best=nil; local bd=1e18;"
        "for _,t in pairs(s.find_tiles_filtered{area={{-200,-200},{200,200}},"
        "name={'water','deepwater','water-green','deepwater-green'}}) do "
        "local d=t.position.x^2+t.position.y^2; "
        "if d<bd then bd=d; best=t.position end end;"
        "if best then "
        "rcon.print(string.format('%.4f,%.4f',best.x,best.y)) "
        "else rcon.print('none') end"
    )
    raw = _rcon_exec(f"/silent-command {lua}").strip()
    if raw in ("", "none"):
        return None
    x_s, y_s = raw.split(",")
    return float(x_s), float(y_s)


def _discover_cliff_area(max_radius: int = 640) -> dict | None:
    """Generate rings outward until cliff entities exist; return nearest (#767).

    A fresh disposable world only generates the ±~224 starting area; on QA
    baseline 1111111111 the nearest cliffs sit ~323 tiles out. Generate
    (never chart — FoW tests stay honest) expanding rings, then generate a
    3-chunk disc around the nearest cliff and return ``{x,y,name}``, or None
    when nothing is found within ``max_radius``.
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local max_r={int(max_radius)};"
        "local best=nil; local bd=1e18;"
        "for _,ring in ipairs({288,512,max_r}) do "
        "s.request_to_generate_chunks({x=0,y=0},math.ceil(ring/32));"
        "s.force_generate_chunk_requests();"
        "for _,e in pairs(s.find_entities_filtered{type='cliff',"
        "position={x=0,y=0},radius=ring+64}) do "
        "if e.valid then "
        "local d=e.position.x^2+e.position.y^2; "
        "if d<bd then bd=d; best=e end end end; "
        "if best then break end end;"
        "if not best then rcon.print('none'); return end;"
        "s.request_to_generate_chunks(best.position,3);"
        "s.force_generate_chunk_requests();"
        "rcon.print(helpers.table_to_json({x=best.position.x,y=best.position.y,"
        "name=best.name}))"
    )
    raw = _rcon_exec(f"/silent-command {lua}").strip()
    if not raw or raw == "none":
        return None
    return json.loads(raw)


def _teleport_agent_near(x: float, y: float, radius: int = 8) -> bool:
    """Test-only (#767): teleport the orphan agent beside (x,y).

    Headless ``force.chart`` never charts (zero players on the force), and the
    console cannot write the mod's isolated ``storage.agent_explored_chunks``
    (#248/#310), so the only honest way to chart a distant fixture area is to
    put the agent there and let the mod's orphan ``chart_vision`` (30-tick idle
    cadence, agent.lua) mark the 5×5 window. Callers sleep ~1s afterwards.
    Teleports to the nearest standable tile within ``radius`` (chest place-check).
    Returns True when a character was teleported.
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "local m=defines.build_check_type.manual;"
        f"local px,py={x:.4f},{y:.4f}; local R={int(radius)};"
        "local function standable(x,y) "
        "return s.can_place_entity{name='wooden-chest',"
        "position={x=math.floor(x)+0.5,y=math.floor(y)+0.5},"
        "build_check_type=m,force=force} end;"
        "local ch=nil;"
        "for _,e in pairs(s.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and (e.player==nil or not e.player.valid) then ch=e; break end end;"
        "if not ch then rcon.print('nochar'); return end;"
        "local T={x=px,y=py}; local done=false;"
        "for r=0,R do "
        "for i=0,15 do "
        "local a=i*math.pi/8;"
        "local cx=px+r*math.cos(a); local cy=py+r*math.sin(a);"
        "if standable(cx,cy) then T={x=cx,y=cy}; done=true; break end end;"
        "if done then break end end;"
        "ch.teleport(T);"
        "rcon.print('ok')"
    )
    out = _rcon_exec(f"/silent-command {lua}").strip()
    return out == "ok"


def _teleport_agent_to_spawn() -> None:
    """Test-only teardown (#767): return the agent to a standable tile near origin.

    Keeps cliff-fixture teleports from leaking a far-away agent position into
    later spawn-relative tests.
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "local force=game.forces['player'];"
        "local ch=nil;"
        "for _,e in pairs(s.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and (e.player==nil or not e.player.valid) then ch=e; break end end;"
        "if not ch then rcon.print('nochar'); return end;"
        "local pos=s.find_non_colliding_position('character',{x=0,y=0},16,0.5)"
        " or {x=0,y=0};"
        "ch.teleport(pos);"
        "rcon.print('ok')"
    )
    _rcon_exec(f"/silent-command {lua}")


def _ensure_agent_visible(session: McpSession, fx: float, fy: float,
                          name: str) -> None:
    """Establish the visible tier for fixture-level get_entity assertions.

    Root cause of the first live run of the deferred gates (#844
    recipe_rates, #829 connections): ``_force_recreate_agent_character()``
    destroys the agent body and read tools never spawn it (#105/#225), so a
    console-placed fixture stays **charted tier** — no ``crafting_speed`` /
    ``recipe_rates`` / ``connections`` — and the visible-tier assertions
    fail (or pass vacuously).

    Fix (place_line #910 precedent): one **write** MCP call — ``move`` —
    both recreates the body and positions it within vision of the fixture
    (2 tiles out; four candidate offsets so a leftover tree/resource on one
    side cannot block). Bounded polls then wait for (a) ``get_state`` agent
    not moving and (b) ``get_entity`` returning the visible-tier shape
    (``health_ratio`` — emitted on every real entity's visible row, never
    on the charted static row).
    """
    for dx, dy in ((2.0, 0.0), (-2.0, 0.0), (0.0, 2.0), (0.0, -2.0)):
        move = session.request(
            "tools/call",
            {"name": "move", "arguments": {"x": fx + dx, "y": fy + dy}},
        )["result"]
        if not move.get("isError", False):
            break
    else:
        raise AssertionError(
            f"move near fixture ({fx}, {fy}) failed at all candidate offsets"
        )
    for _ in range(60):
        time.sleep(_poll(0.3))
        state = session.request(
            "tools/call", {"name": "get_state", "arguments": {}}
        )
        agent = json.loads(
            state["result"]["content"][0]["text"]
        ).get("agent") or {}
        if not agent.get("moving"):
            break
    for _ in range(100):
        res = session.request(
            "tools/call",
            {
                "name": "get_entity",
                "arguments": {"x": fx, "y": fy, "name": name},
            },
        )["result"]
        if not res.get("isError", False):
            body = json.loads(res["content"][0]["text"])
            if "health_ratio" in body:
                return
        time.sleep(_poll(0.5))
    raise AssertionError(
        f"visible tier never established at ({fx}, {fy}) name={name!r} "
        "(agent body missing or fixture not in vision)"
    )


def _clear_near_spawn_pad(radius: float = 8.0) -> None:
    """Test-only teardown hygiene (#767): destroy fixture leftovers near spawn.

    Earlier tests can leak buildings (failed teardowns, skips mid-fixture);
    a leaked furnace on a later test's move/place goal turns a valid control
    into ``invalid destination`` / ``occupied``. Clears everything except the
    agent, trees, and resources (natural fixtures stay).
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local R={radius};"
        "local n=0;"
        "for _,e in pairs(s.find_entities_filtered{area={{-R,-R},{R,R}}}) do "
        "if e.valid and e.name~='character' and e.type~='tree' "
        "and e.type~='resource' then e.destroy(); n=n+1 end end;"
        "rcon.print(tostring(n))"
    )
    _rcon_exec(f"/silent-command {lua}")


def _fixture_entity_output(name: str, x: float, y: float, item: str, count: int) -> None:
    """Test-only: put items into a nearby entity's output inventory (skip live smelt wait)."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local ents=surf.find_entities_filtered{{name='{name}',position={{x={x},y={y}}},radius=1}};"
        f"local n=0;"
        f"for _,e in pairs(ents) do "
        f"local inv=e.get_output_inventory() or e.get_inventory(defines.inventory.crafter_output)"
        f" or e.get_inventory(defines.inventory.chest);"
        f"if inv then n=inv.insert({{name='{item}',count={int(count)}}}) end;"
        f"break end;"
        f"rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit() and int(out.strip()) > 0, f"fixture output failed: {out!r}"


def _fixture_entity_fuel(name: str, x: float, y: float, item: str, count: int) -> int:
    """Test-only: put items into a nearby entity's fuel inventory. Returns inserted count."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local ents=surf.find_entities_filtered{{name='{name}',position={{x={x},y={y}}},radius=1}};"
        f"local n=0;"
        f"for _,e in pairs(ents) do "
        f"local inv=e.get_fuel_inventory();"
        f"if inv then n=inv.insert({{name='{item}',count={int(count)}}}) end;"
        f"break end;"
        f"rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), f"fixture fuel failed: {out!r}"
    return int(out.strip())


def _rcon_entity_inv_count(
    name: str, x: float, y: float, inventory: str, item: str
) -> int:
    """Test-only: get_item_count for a nearby entity inventory key (fuel/input/output)."""
    if inventory == "fuel":
        inv_expr = "e.get_fuel_inventory()"
    elif inventory == "input":
        inv_expr = "e.get_inventory(defines.inventory.crafter_input)"
    else:
        inv_expr = (
            "e.get_output_inventory() or e.get_inventory(defines.inventory.crafter_output)"
            " or e.get_inventory(defines.inventory.chest)"
        )
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local ents=surf.find_entities_filtered{{name='{name}',position={{x={x},y={y}}},radius=1}};"
        f"local n=0;"
        f"for _,e in pairs(ents) do "
        f"local inv={inv_expr};"
        f"if inv then n=inv.get_item_count('{item}') end;"
        f"break end;"
        f"rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), f"entity inv count failed: {out!r}"
    return int(out.strip())


def _fill_main_leave_room(filler: str, leave_item: str, free_count: int) -> int:
    """Test-only: clear main, pack with filler, leave only free_count room for leave_item.

    Returns the leave_item count left in main (stack_size - free_count). Forces a later
    machine→character take of free_count+N into the 0 < inserted < count path (#196).
    """
    lua = (
        _agent_resolve_prelude()
        + "local kept=-1;"
        "if surf and force then "
        "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
        "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then "
        "local inv=e.get_main_inventory();"
        f"local fill='{filler}'; local leave='{leave_item}'; local free={int(free_count)};"
        "if inv then "
        "inv.clear();"
        "local fill_cap=(prototypes.item[fill] and prototypes.item[fill].stack_size) or 50;"
        "local leave_cap=(prototypes.item[leave] and prototypes.item[leave].stack_size) or 100;"
        "for i=1,(#inv-1) do inv.insert({name=fill,count=fill_cap}) end;"
        "kept=math.max(0, leave_cap-free);"
        "if kept>0 then inv.insert({name=leave,count=kept}) end;"
        "end; break end end end;"
        "rcon.print(tostring(kept))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().lstrip("-").isdigit(), f"fill main leave room failed: {out!r}"
    kept = int(out.strip())
    assert kept >= 0, f"fill main leave room failed: {out!r}"
    return kept


def _destroy_nearby(name: str, x: float, y: float) -> None:
    """Best-effort teardown for placed test entities."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local n=0;"
        f"for _,e in pairs(surf.find_entities_filtered{{name='{name}',position={{x={x},y={y}}},radius=1}}) do "
        f"if e.valid then e.destroy(); n=n+1 end end;"
        f"rcon.print(tostring(n))"
    )
    _rcon_exec(f"/silent-command {lua}")


def _disable_by_script(name: str, x: float, y: float) -> None:
    """Test-only: freeze a machine so its inventories only change by our calls."""
    lua = (
        "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local e=surf.find_entities_filtered{{name='{name}',"
        f"position={{x={x},y={y}}},radius=1}}[1];"
        "if e then e.disabled_by_script=true end;"
        "rcon.print(e and e.disabled_by_script and 'ok' or 'fail')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"disable {name} failed: {out!r}"


def _fixture_item_on_ground(x: float, y: float, item: str, count: int) -> None:
    """Test-only: create an item-on-ground pile at (x,y)."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"for _,e in pairs(surf.find_entities_filtered{{name='item-on-ground',"
        f"position={{x={x},y={y}}},radius=0.3}}) do "
        f"if e.valid then e.destroy() end end;"
        f"local e=surf.create_entity{{name='item-on-ground',position={{x={x},y={y}}},"
        f"stack={{name='{item}',count={int(count)}}}}};"
        f"if e and e.valid then rcon.print('ok') else rcon.print('fail') end"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"fixture pile failed: {out!r}"


def _fixture_belt_line_items(
    x: float, y: float, line_index: int, item: str, count: int
) -> None:
    """Test-only: put `count` (1..4) unstacked items onto one belt lane (#583/#942).

    Factorio 2.1 ``LuaTransportLine::insert_at_back(items, belt_stack_size?)``
    inserts a single stack (default ``belt_stack_size=1``), silently ignoring
    larger ``count`` values (e.g. 30 → 1). Place individual items along
    ``[0, line_length]`` via ``insert_at`` and assert ``get_item_count``.
    """
    n = int(count)
    if n < 1 or n > 4:
        raise ValueError(
            f"single transport-belt lane holds 1..4 unstacked items (got {n})"
        )
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local e=surf.find_entities_filtered{{name='transport-belt',"
        f"position={{x={x},y={y}}},radius=0.6}}[1];"
        f"if not (e and e.valid) then rcon.print('no-belt'); return end;"
        f"local line=e.get_transport_line({int(line_index)});"
        f"if not line then rcon.print('no-line'); return end;"
        f"line.clear();"
        f"local len=line.line_length or 1.0;"
        f"local n={n};"
        f"for i=1,n do "
        f"local pos=((i-1)+0.5)/n*len;"
        f"if not line.insert_at(pos,{{name='{item}',count=1}}) then "
        f"rcon.print('insert-fail:'..i); return end end;"
        f"local got=line.get_item_count('{item}');"
        f"rcon.print(got==n and ('ok:'..got) or ('count-mismatch:'..got))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert f"ok:{n}" in out, f"fixture belt line failed: {out!r}"


def _find_clear_pad(half: int) -> tuple[int, int] | None:
    """Test-only: centre of the nearest empty, dry pad within 64 tiles, or None.

    Empty means no trees, resources, cliffs or buildings, so wiping the pad
    afterwards (``_fixture_pad``) only ever removes what a test put there.
    """
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local h={int(half)}; local best,bd;"
        "for x=-64,64,8 do for y=-64,64,8 do "
        "local a={{x-h,y-h},{x+h,y+h}}; local d=x*x+y*y;"
        "if (not bd or d<bd) "
        "and s.count_tiles_filtered{area=a,collision_mask='water_tile'}==0 "
        "then local n=0;"
        "for _,e in pairs(s.find_entities_filtered{area=a}) do "
        "if e.name~='character' then n=n+1 end end;"
        "if n==0 then best={x,y}; bd=d end end end end;"
        "rcon.print(best and best[1]..','..best[2] or 'none')"
    )
    raw = _rcon_exec(f"/silent-command {lua}").strip()
    if raw in ("", "none"):
        return None
    x_s, y_s = raw.split(",")
    return int(x_s), int(y_s)


def _fixture_pad(
    cx: float, cy: float, half: int, specs: list[tuple[str | float, ...]]
) -> None:
    """Test-only: wipe a ``_find_clear_pad`` pad, then create ``specs`` in order.

    ``specs`` are ``(name, dx, dy)`` offsets from the pad centre, with an
    optional fourth ``"ghost"`` or ``"enemy"`` (enemy force). Resource
    tiles (ore) and ``item-on-ground`` piles (3 iron plates) work like any
    entity. Machines are frozen so only our calls change their contents.
    Creation skips collision checks, so ore, piles and machines may overlap.
    The wipe runs twice: a rail under a train outlives the first pass.
    """
    rows = ",".join(
        f"{{'{n}',{dx},{dy},'{kind[0] if kind else ''}'}}"
        for n, dx, dy, *kind in specs
    )
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local cx,cy,h={cx},{cy},{int(half)};"
        "for _=1,2 do for _,e in pairs(s.find_entities_filtered"
        "{area={{cx-h,cy-h},{cx+h,cy+h}}}) do "
        "if e.valid and e.name~='character' then e.destroy() end end end;"
        f"for i,r in ipairs({{{rows}}}) do "
        "local p={name=r[1],position={cx+r[2],cy+r[3]}};"
        "local t=prototypes.entity[r[1]].type;"
        "if t=='resource' then p.amount=1000 "
        "elseif t=='item-entity' then p.stack={name='iron-plate',count=3} "
        "elseif t~='tree' then p.force='player' end;"
        "if r[4]=='enemy' then p.force='enemy' end;"
        "if r[4]=='ghost' then p.inner_name=p.name;"
        "p.name='entity-ghost' end;"
        "local e=s.create_entity(p);"
        "if not e then rcon.print('fail:'..i..':'..r[1]); return end;"
        "if e.is_updatable then e.disabled_by_script=true end end;"
        "rcon.print('ok')"
    )
    out = _rcon_exec(f"/silent-command {lua}").strip()
    assert out == "ok", f"pad fixture failed: {out!r}"


def _count_named_nearby(name: str, x: float, y: float, radius: float = 1.5) -> int:
    """Test-only: count entities named `name` near (x,y)."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local n=0;"
        f"for _,e in pairs(surf.find_entities_filtered{{name='{name}',"
        f"position={{x={x},y={y}}},radius={radius}}}) do "
        f"if e.valid then n=n+1 end end;"
        f"rcon.print(tostring(n))"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert out.strip().isdigit(), f"count nearby failed: {out!r}"
    return int(out.strip())


class LiveTestCase(unittest.TestCase):
    # --- #831: shared session + game.speed boost + per-test timing report ---

    @classmethod
    def setUpClass(cls) -> None:
        # One class-level session for all default-env tests (53× spawn → 1×).
        # Tests that need a custom env= keep opening a scoped McpSession(env=…).
        cls._session = McpSession()
        cls._session.initialize()
        cls._shared = _SharedMcpSession(cls._session)
        cls._speed = _LIVE_SPEED
        # Explicit per-class flag: a subclass would otherwise inherit a
        # parent's ``_restored = True`` and skip its own restore (#838 nit).
        cls._restored = False
        # Restore game.speed=1 on normal exit and on test failure (#831).
        # A mid-test Ctrl-C/SIGKILL bypasses both tearDownClass and the
        # class cleanups — the fresh-world reset is the backstop for that.
        cls.addClassCleanup(cls._restore_and_close)
        _set_game_speed(cls._speed)
        cls._timings: list[tuple[float, str]] = []

    @classmethod
    def tearDownClass(cls) -> None:
        cls._restore_and_close()
        timings = sorted(getattr(cls, "_timings", []), reverse=True)
        total = sum(t for t, _ in timings)
        lines = [
            f"[live] timing: {len(timings)} tests, total {total:.1f}s "
            f"(game.speed={getattr(cls, '_speed', '?')})"
        ]
        for dur, tid in timings[:10]:
            lines.append(f"[live]   top: {dur:6.2f}s  {tid}")
        print("\n".join(lines), file=sys.stderr, flush=True)

    @classmethod
    def _restore_and_close(cls) -> None:
        """Idempotent: restore game.speed=1.0 and close the shared session."""
        if getattr(cls, "_restored", False):
            return
        cls._restored = True
        try:
            _set_game_speed(1.0)
        except Exception as exc:  # never mask the real test result
            print(
                f"[live] WARNING speed restore failed: {exc}", file=sys.stderr
            )
        session = getattr(cls, "_session", None)
        if session is not None:
            session.close()

    def setUp(self) -> None:
        self._t0 = time.monotonic()
        self._shared.reset_flags()

    def tearDown(self) -> None:
        cls = type(self)
        cls._timings.append((time.monotonic() - self._t0, self.id()))
        # Do not bleed an in-flight move/mine into the next test (#831):
        # bounded settle wait on real state — only for tests that actually
        # invoked move/mine (read-only tests cannot leave one behind). The
        # mod cancels stale jobs on the next move/mine anyway (#321/#323),
        # so a still-active job after the budget is left to that policy —
        # never force-kill the agent body.
        if not getattr(self._shared, "invoked_move_mine", False):
            return
        try:
            for _ in range(30):
                agent = json.loads(
                    self._session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not (agent.get("moving") or agent.get("mining")):
                    break
                time.sleep(0.1)
        except Exception:
            pass
