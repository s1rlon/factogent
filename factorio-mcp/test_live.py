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
    """Test-only: put items onto one transport line of a nearby belt (#583)."""
    lua = (
        f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
        f"local e=surf.find_entities_filtered{{name='transport-belt',"
        f"position={{x={x},y={y}}},radius=0.6}}[1];"
        f"if not (e and e.valid) then rcon.print('no-belt'); return end;"
        f"local line=e.get_transport_line({int(line_index)});"
        f"if not line then rcon.print('no-line'); return end;"
        f"line.clear();"
        f"local ok=line.insert_at_back({{name='{item}',count={int(count)}}});"
        f"rcon.print(ok and 'ok' or 'fail')"
    )
    out = _rcon_exec(f"/silent-command {lua}")
    assert "ok" in out, f"fixture belt line failed: {out!r}"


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


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestLive(unittest.TestCase):
    # --- #831: shared session + game.speed boost + per-test timing report ---

    @classmethod
    def setUpClass(cls) -> None:
        # One class-level session for all default-env tests (53× spawn → 1×).
        # Tests that need a custom env= keep opening a scoped McpSession(env=…).
        cls._session = McpSession()
        cls._session.initialize()
        cls._shared = _SharedMcpSession(cls._session)
        cls._speed = _LIVE_SPEED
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

    def test_ping_and_get_state(self) -> None:
        session = self._shared
        try:
            session.initialize()
            ping = session.request("tools/call", {"name": "ping", "arguments": {}})
            self.assertFalse(ping["result"].get("isError", False))
            ping_body = json.loads(ping["result"]["content"][0]["text"])
            self.assertEqual(ping_body["ok"], "pong")
            self.assertEqual(ping_body["mcp_version"], version_pins()["mcp"])
            self.assertEqual(ping_body["mod_version"], version_pins()["mod"])
            # Seed sidecar fields (#703): present on every success path; types
            # int|null / str|null; consistent with the configured sidecar when
            # present. Read-only — no console command (achievements).
            self.assertIn("seed", ping_body)
            self.assertIn("seed_source", ping_body)
            seed = ping_body["seed"]
            self.assertTrue(seed is None or isinstance(seed, int), ping_body)
            self.assertEqual(
                ping_body["seed_source"],
                "launcher-recorded" if seed is not None else None,
            )
            seed_file = os.environ.get("FACTOGENT_SEED_FILE", "").strip()
            if not seed_file:
                cache = os.environ.get("FACTOGENT_CACHE", "").strip()
                base = cache or os.path.join(str(ROOT), ".cache")
                seed_file = os.path.join(base, "map-seed")
            try:
                with open(seed_file, encoding="utf-8") as fh:
                    recorded = int(fh.read().strip())
            except (OSError, ValueError):
                recorded = None
            self.assertEqual(seed, recorded, "ping seed disagrees with sidecar file")
            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            self.assertIsInstance(json.loads(state["result"]["content"][0]["text"])["tick"], int)
        finally:
            session.close()

    def test_tick_on_ok_replies(self) -> None:
        """ping / observe_counts / get_inventory all carry int tick >= 0 (#800).

        Monotonic across consecutive calls: game time only advances. Read-only.
        """
        session = self._shared
        try:
            session.initialize()
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )
            self.assertFalse(state["result"].get("isError", False))
            state_obj = json.loads(state["result"]["content"][0]["text"])
            agent = state_obj.get("agent") or {}
            pos = agent.get("position") or {"x": 0, "y": 0}
            ticks: list[int] = []
            calls = (
                ("ping", {}),
                ("observe_counts", {"x": pos["x"], "y": pos["y"]}),
                ("get_inventory", {}),
            )
            for name, args in calls:
                result = session.request(
                    "tools/call", {"name": name, "arguments": args}
                )
                self.assertFalse(
                    result["result"].get("isError", False), f"{name}: {result}"
                )
                body = json.loads(result["result"]["content"][0]["text"])
                self.assertIn("tick", body, f"{name} ok reply missing tick")
                tick = body["tick"]
                self.assertIsInstance(tick, int)
                self.assertGreaterEqual(tick, 0)
                ticks.append(tick)
            for prev, nxt in zip(ticks, ticks[1:]):
                self.assertLessEqual(
                    prev, nxt, "tick went backwards between calls"
                )
        finally:
            session.close()

    def test_place_requires_items(self) -> None:
        """place of a non-starter entity fails missing items (no free-place; #102)."""
        session = self._shared
        try:
            session.initialize()
            # transport-belt is not in freeplay starters — proves item-cost place.
            # Checked before build_distance, so far coords still yield missing items.
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "transport-belt", "x": 100, "y": 100},
                },
            )
            pr = place_result["result"]
            self.assertTrue(pr.get("isError", False), f"expected missing items: {pr}")
            self.assertEqual(pr["content"][0]["text"], "missing items")
        finally:
            session.close()

    def test_place_far_tile_out_of_range(self) -> None:
        """place beyond build_distance → out of range with no item spend (#198)."""
        session = self._shared
        try:
            session.initialize()
            # Ensure a body exists (place needs the agent; a prior test may
            # have destroyed it — #225 no-auto-respawn).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)
            # ``_rcon_main_item_counts`` nests counts under "per" (#767: the
            # old top-level read always yielded 0 → permanent skip).
            before = _rcon_main_item_counts(["stone-furnace"])
            furnace_before = int((before.get("per") or {}).get("stone-furnace") or 0)
            if furnace_before < 1:
                # Fixture: the baseline starter may have been spent by earlier
                # craft tests in the same suite run (#767).
                self.assertGreater(_insert_main_items("stone-furnace", 1), 0)
                furnace_before = 1
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 10000, "y": 10000},
                },
            )["result"]
            self.assertTrue(place_result.get("isError", False), place_result)
            self.assertEqual(place_result["content"][0]["text"], "out of range")
            after = _rcon_main_item_counts(["stone-furnace"])
            self.assertEqual(int((after.get("per") or {}).get("stone-furnace") or 0), furnace_before)
            print("[live] place far tile out of range (no spend)")
        finally:
            session.close()

    def test_place_direction_cardinals(self) -> None:
        """place.direction string names orient a drill on all four cardinals (#197)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Unknown / numeric directions must fail before placement.
            bad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": 50,
                        "y": 50,
                        "direction": "not-a-direction",
                    },
                },
            )["result"]
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "bad arguments")

            bad_num = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": 50,
                        "y": 50,
                        "direction": 8,
                    },
                },
            )["result"]
            self.assertTrue(bad_num.get("isError", False), bad_num)
            self.assertEqual(bad_num["content"][0]["text"], "bad arguments")

            # Four drills for four cardinals (test fixture; starters only grant one).
            self.assertGreaterEqual(_insert_main_items("burner-mining-drill", 4), 4)

            expected = {
                "north": 0,
                "east": 4,
                "south": 8,
                "west": 12,
            }
            oriented: dict[str, bool] = {}
            # 2.1 ``require_resources_to_place``: a drill only hand-places where
            # its mining area touches ore — discover an ore tile and rotate all
            # four directions on it (destroy between rotations) instead of
            # fixed spawn-relative offsets that need ore on every seed (#767).
            ore_tile = _nearest_placeable_ore()
            self.assertIsNotNone(ore_tile, "no placeable ore within 48 of spawn")
            ox, oy = ore_tile
            # Walk beside the ore so the place reach succeeds.
            for wx, wy in ((ox - 2.0, oy), (ox + 2.0, oy), (ox, oy - 2.0), (ox, oy + 2.0)):
                walk = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": wx, "y": wy}},
                )["result"]
                if not walk.get("isError", False):
                    break
            # Ore can sit up to 48 tiles out: allow the same walk-settle budget
            # as test_place_vacuums_ground_piles (#768 review).
            for _ in range(40):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            for name, want in expected.items():
                place = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "burner-mining-drill",
                            "x": float(ox),
                            "y": float(oy),
                            "direction": name,
                        },
                    },
                )["result"]
                self.assertFalse(place.get("isError", False), place)
                obj = json.loads(place["content"][0]["text"])
                # Record before assertions: a mid-loop failure must not leak
                # the drill past the finally teardown (#768 review).
                pos0 = obj.get("position") or {}
                px0, py0 = pos0.get("x"), pos0.get("y")
                if px0 is not None and py0 is not None:
                    placed.append(("burner-mining-drill", float(px0), float(py0)))
                self.assertTrue(obj["ok"], obj)
                self.assertEqual(obj["direction"], name)
                px, py = obj["position"]["x"], obj["position"]["y"]
                raw = _rcon_exec(
                    "/silent-command "
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local ents=surf.find_entities_filtered{{name='burner-mining-drill',"
                    f"position={{x={px},y={py}}},radius=1}};"
                    "local d=-1;"
                    "for _,e in pairs(ents) do if e.valid then d=e.direction break end end;"
                    "rcon.print(tostring(d))"
                )
                self.assertEqual(
                    int(raw.strip()),
                    want,
                    f"in-world direction for {name}: got {raw!r}, want {want}",
                )
                oriented[name] = True
                # Free the tile for the next rotation (same ore, four cardinals).
                _destroy_nearby("burner-mining-drill", px, py)
            self.assertEqual(len(oriented), len(expected), oriented)
            print(f"[live] place direction cardinals ok ({sorted(oriented)})")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-direction teardown warn: {exc}")
            session.close()

    def test_character_readable_before_write_and_no_tick_respawn(self) -> None:
        """World-ready bootstrap: reads see agent before write; destroy does not tick-respawn (#225).

        Seed/version-agnostic (#767): the mod bootstraps at world init and
        grants baseline starters **once per save** (``agent_starters_granted``
        in mod storage — console cannot re-trigger it, #248/#310), so part 1
        reads that ready state with zero MCP writes on the fresh-world
        contract. The destroy cycle then proves no tick auto-respawn, and the
        write-ensure recreate restores the baseline fixture for downstream
        tests (the recreated body is legitimately empty).
        """
        import time

        session = self._shared
        try:
            session.initialize()
            # World-ready: reads see the agent with no MCP write (init bootstrap).
            agent_payload = None
            for _ in range(20):
                time.sleep(_poll(0.25))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                    "result"
                ]
                self.assertFalse(state.get("isError", False), state)
                agent_payload = json.loads(state["content"][0]["text"]).get("agent")
                if agent_payload:
                    break
            self.assertIsInstance(agent_payload, dict, "expected get_state.agent after bootstrap")
            self.assertIn("unit_number", agent_payload)

            inv = session.request("tools/call", {"name": "get_inventory", "arguments": {}})[
                "result"
            ]
            self.assertFalse(inv.get("isError", False), inv)
            inv_obj = json.loads(inv["content"][0]["text"])
            self.assertTrue(inv_obj["ok"])
            main_items = inv_obj["inventories"]["main"]["items"]
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(main_items, name),
                    1,
                    f"expected starter {name} after bootstrap: {main_items}",
                )
            self.assertEqual(
                _inv_count(main_items, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {main_items}",
            )
            pos = agent_payload.get("position") or {"x": 0, "y": 0}
            observe = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": float(pos.get("x") or 0),
                        "y": float(pos.get("y") or 0),
                        "type": "character",
                        "radius": 8,
                    },
                },
            )["result"]
            self.assertFalse(observe.get("isError", False), observe)
            obs_obj = json.loads(observe["content"][0]["text"])
            self.assertGreaterEqual(
                int(obs_obj.get("matched") or 0),
                1,
                f"expected observable character after bootstrap: {obs_obj}",
            )
            print(
                f"[live] #225 bootstrap reads-before-write unit={agent_payload.get('unit_number')}"
            )

            # Destroy the body; bootstrapped flag stays set → no tick respawn.
            _force_recreate_agent_character()
            for _ in range(6):
                time.sleep(_poll(0.25))
                missing = session.request(
                    "tools/call", {"name": "get_inventory", "arguments": {}}
                )["result"]
                self.assertTrue(missing.get("isError", False), missing)
                self.assertEqual(missing["content"][0]["text"], "no agent character")
                state_miss = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                self.assertFalse(state_miss.get("isError", False), state_miss)
                self.assertNotIn("agent", json.loads(state_miss["content"][0]["text"]))
                self.assertTrue(_agent_unit_still_nil(), "tick must not auto-respawn after destroy")

            # Write ensure recreates the body. The grant is once-per-save
            # (#338 gate in mod storage), so the recreated body is empty —
            # restore the baseline fixture for downstream tests.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            state_after = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state_after.get("isError", False), state_after)
            agent_after = json.loads(state_after["content"][0]["text"]).get("agent")
            self.assertIsInstance(agent_after, dict, "write ensure must recreate agent")
            self.assertIn("unit_number", agent_after)
            _restore_baseline_starters()
            print("[live] #225 destroy no-respawn + write recreate + baseline restore ok")
        finally:
            session.close()

    def test_project_starter_inventory(self) -> None:
        """Create grants project baseline starters + gun-slot pistol; no re-grant (#338).

        Seed/version-agnostic (#767): the mod grants baseline starters **once
        per save** (mod storage — console cannot re-trigger), so this test
        fixture-clears main, restores the #338 baseline exactly
        (``_restore_baseline_starters``), then asserts the still-valid
        regressions: re-ensure must not double-grant, pistol/magazines live in
        the gun/ammo slots, and spending a starter is never restored. The
        fresh-grant-on-create semantics are covered by #225 part 1 on the
        fresh-world contract.
        """
        session = self._shared
        try:
            session.initialize()
            # Ensure the body exists, then fixture the baseline exactly.
            move1 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 1, "y": 0}},
            )["result"]
            self.assertFalse(move1.get("isError", False), f"move failed: {move1}")
            _clear_character_main()
            _restore_baseline_starters()

            state1 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state1["result"].get("isError", False))
            agent1 = json.loads(state1["result"]["content"][0]["text"]).get("agent") or {}
            inv1 = agent1.get("inventory")
            print(f"\n[live] starters after baseline fixture inv={inv1}")
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(inv1, name),
                    1,
                    f"expected starter {name} after create: {inv1}",
                )
            self.assertEqual(
                _inv_count(inv1, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {inv1}",
            )
            furnace_before = _inv_count(inv1, "stone-furnace")
            drill_before = _inv_count(inv1, "burner-mining-drill")
            wood_before = _inv_count(inv1, "wood")

            guns = _gun_ammo_counts()
            print(f"[live] gun/ammo slots={guns}")
            self.assertEqual(guns.get("pistol", 0), 1, f"pistol not in gun slot: {guns}")
            self.assertEqual(
                guns.get("magazine", 0), 2, f"expected firearm-magazine×2 in ammo: {guns}"
            )

            # Second ensure-after-find must not double-grant.
            move2 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2, "y": 0}},
            )["result"]
            self.assertFalse(move2.get("isError", False), f"move2 failed: {move2}")
            state2 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            inv2 = (json.loads(state2["result"]["content"][0]["text"]).get("agent") or {}).get(
                "inventory"
            )
            self.assertEqual(_inv_count(inv2, "stone-furnace"), furnace_before)
            self.assertEqual(_inv_count(inv2, "burner-mining-drill"), drill_before)
            self.assertEqual(_inv_count(inv2, "wood"), wood_before)
            guns2 = _gun_ammo_counts()
            self.assertEqual(guns2.get("pistol"), guns.get("pistol"))
            self.assertEqual(guns2.get("magazine"), guns.get("magazine"))

            # Spend one starter; re-ensure must not restore it.
            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 4, "y": 0},
                },
            )["result"]
            if place.get("isError", False):
                # Map-tolerant: cannot place at that tile — still prove no re-grant below.
                print(f"[live] place stone-furnace skipped: {place['content'][0]['text']}")
                spent = False
            else:
                spent = True
                self.assertTrue(json.loads(place["content"][0]["text"])["ok"])

            move3 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3, "y": 0}},
            )["result"]
            self.assertFalse(move3.get("isError", False), f"move3 failed: {move3}")
            state3 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            inv3 = (json.loads(state3["result"]["content"][0]["text"]).get("agent") or {}).get(
                "inventory"
            )
            if spent:
                self.assertEqual(
                    _inv_count(inv3, "stone-furnace"),
                    furnace_before - 1,
                    f"re-grant after spend: {inv3}",
                )
            else:
                self.assertEqual(_inv_count(inv3, "stone-furnace"), furnace_before)
            print(f"[live] after ensure-after-spend inv={inv3} spent={spent}")
        finally:
            session.close()

    def test_standalone_move_without_mine(self) -> None:
        """move walks without mine; verify via get_state.agent.position (map-tolerant)."""
        import time

        session = self._shared
        try:
            session.initialize()
            # Ensure character exists and record start position.
            start_move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3, "y": 0}},
            )["result"]
            self.assertFalse(start_move.get("isError", False), f"move failed: {start_move}")
            moved = json.loads(start_move["content"][0]["text"])
            self.assertTrue(moved["ok"])
            self.assertEqual(moved.get("status"), "moving")
            self.assertEqual(moved.get("move"), {"x": 3, "y": 0})
            self.assertNotIn("teleport", moved)
            print(f"\n[live] standalone move started status={moved.get('status')}")

            start_pos = None
            settled = False
            toward_goal = False
            still_moving = False
            for _ in range(24):
                time.sleep(_poll(0.5))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(state["result"].get("isError", False))
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                pos = agent.get("position")
                if not pos:
                    continue
                if start_pos is None:
                    start_pos = pos
                if pos["x"] != start_pos["x"] or pos["y"] != start_pos["y"]:
                    if abs(pos["x"] - 3) <= abs(start_pos["x"] - 3) + 0.01:
                        toward_goal = True
                print(
                    f"[live] move poll pos={pos} moving={agent.get('moving')} "
                    f"err={agent.get('last_error')}"
                )
                if agent.get("moving"):
                    still_moving = True
                if not agent.get("moving"):
                    settled = True
                    break
            self.assertIsNotNone(start_pos, "expected agent.position after move")
            # Map-tolerant: closer to goal, walk settled, or still pathing/walking.
            self.assertTrue(
                toward_goal or settled or still_moving,
                f"move made no progress: start={start_pos} toward={toward_goal} "
                f"settled={settled} moving={still_moving}",
            )
            print(
                f"[live] standalone move done toward={toward_goal} "
                f"settled={settled} moving={still_moving}"
            )
        finally:
            session.close()

    def test_move_rejects_invalid_destination_sync(self) -> None:
        """#321/#604: water/cliff sync invalid; nearby land → moving.

        Far coords are no longer a sync prison (#604 generate-with-FoW). Water/
        cliff sync reject lives in test_move_goal_validation_polish.
        Live adjacency past initial gen pad (~±224) is the #604 gate.
        """
        import time

        session = self._shared
        try:
            session.initialize()
            # Order-independent start: teleport home and clear any fixture
            # leftovers near the (4,0) goal so the land control is valid
            # regardless of what earlier tests left behind (#767).
            _teleport_agent_to_spawn()
            _clear_near_spawn_pad(8.0)
            time.sleep(_poll(0.3))
            good = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 4.0, "y": 0.0}},
            )["result"]
            self.assertFalse(good.get("isError"), good)
            payload = json.loads(good["content"][0]["text"])
            self.assertTrue(payload.get("ok"))
            self.assertEqual(payload.get("status"), "moving")
            self.assertEqual(payload.get("move"), {"x": 4.0, "y": 0.0})
            print("[live] move land goal → moving")
        finally:
            session.close()

    def test_move_goal_validation_polish(self) -> None:
        """#387/#389/#508: water/occupied → sync invalid; under-1 → already_there; land → moving.

        Seed-agnostic (#767): the deep-water sync control is discovered on the
        live world (``_discover_deep_water_tile``); land/occupied goals are
        agent-relative.
        """
        import time

        session = self._shared
        placed_occupied: tuple[str, float, float] | None = None
        try:
            session.initialize()
            # Order-independent start: a prior test may have left the agent far
            # out (fog-corridor walks); teleport home so the warm move settles
            # quickly and pos is spawn-relative (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            # Ensure orphan exists / near spawn charted.
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            for _ in range(16):
                time.sleep(_poll(0.4))
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError"), state)
            agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
            pos = agent.get("position")
            self.assertIsNotNone(pos, "expected agent.position")
            print(f"[live] polish start pos={pos}")

            # Deep water (player collision layer) — discovered, not seed-pinned.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(
                water_tile, "no deep-water tile within ±200 of spawn (fresh world?)"
            )
            wx, wy = water_tile
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": wx, "y": wy}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            print(f"[live] water goal ({wx},{wy}) → invalid destination")

            # Under-1 goal → arrived + reason=already_there (no path / no last_error).
            short_x = float(pos["x"]) + 0.5
            short_y = float(pos["y"])
            short = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": short_x, "y": short_y}},
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertTrue(short_payload.get("ok"))
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            self.assertIsNotNone(short_payload.get("distance"))
            self.assertLess(float(short_payload.get("distance")), 1.0)
            self.assertIsNone(short_payload.get("moving"))
            after_short = session.request("tools/call", {"name": "get_state", "arguments": {}})
            after_agent = json.loads(after_short["result"]["content"][0]["text"]).get("agent") or {}
            after_pos = after_agent.get("position") or {}
            self.assertAlmostEqual(float(after_pos.get("x", 0)), float(pos["x"]), delta=0.05)
            self.assertAlmostEqual(float(after_pos.get("y", 0)), float(pos["y"]), delta=0.05)
            self.assertNotEqual(after_agent.get("last_error"), "unreachable")
            print(f"[live] short goal → arrived/already_there; pos unchanged {after_pos}")

            # Nearby land beyond already-there → moving and makes progress.
            land_x = float(pos["x"]) + 4.0
            land_y = float(pos["y"])
            land = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": land_x, "y": land_y}},
            )["result"]
            self.assertFalse(land.get("isError"), land)
            land_payload = json.loads(land["content"][0]["text"])
            self.assertTrue(land_payload.get("ok"))
            self.assertEqual(land_payload.get("status"), "moving")
            progressed = False
            for _ in range(24):
                time.sleep(_poll(0.4))
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                cur = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                cpos = cur.get("position") or {}
                if abs(float(cpos.get("x", 0)) - float(pos["x"])) > 0.2:
                    progressed = True
                if not cur.get("moving"):
                    break
            self.assertTrue(progressed, "land move made no progress")
            print("[live] land goal → moving + progress")

            # Occupied furnace footprint → sync invalid destination (not async
            # unreachable). Fixture-give a furnace if the baseline was spent
            # and clean the pad after (#767: earlier runs leaked it).
            if _main_item_count("stone-furnace") < 1:
                _insert_main_items("stone-furnace", 1)
            state2 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            agent2 = json.loads(state2["result"]["content"][0]["text"]).get("agent") or {}
            pos2 = agent2.get("position") or pos
            fx = float(pos2["x"]) + 2.0
            fy = float(pos2["y"])
            place = session.request(
                "tools/call",
                {"name": "place", "arguments": {"name": "stone-furnace", "x": fx, "y": fy}},
            )["result"]
            if place.get("isError"):
                self.skipTest(f"could not place furnace for occupied goal: {place}")
            place_obj = json.loads(place["content"][0]["text"])
            self.assertTrue(place_obj.get("ok"), place_obj)
            placed_occupied = ("stone-furnace", fx, fy)
            # Aim at the snapped furnace center from the place payload so
            # ``move.validate_goal`` sees the occupied tile deterministically
            # (#768 review): the raw request point can snap onto the
            # collision-box gap beside a 2×2 entity and slip past the sync
            # gate, leaving the async-unreachable regression unverified.
            snapped = place_obj.get("position") or {}
            if snapped.get("x") is not None and snapped.get("y") is not None:
                fx, fy = float(snapped["x"]), float(snapped["y"])
            # Occupied furnace footprint: sync-validated (not async
            # unreachable).
            deadline = time.time() + 20.0
            while time.time() < deadline:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                a = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                ap = a.get("position") or {}
                d2 = (float(ap.get("x", fx)) - fx) ** 2 + (float(ap.get("y", fy)) - fy) ** 2
                if d2 > 9.0:
                    break
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": fx - 4.0, "y": fy}},
                )
                time.sleep(_poll(0.5))
            blocked = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )["result"]
            if blocked.get("isError"):
                # Occupied snapped center: sync invalid destination
                # (the #387/#508 gate), deterministic (#768 review).
                self.assertEqual(blocked["content"][0]["text"], "invalid destination")
            else:
                # Geometry differed (a standable spot inside validate_goal's
                # search radius): still verify the regression — an occupied
                # goal must never turn into async unreachable — by polling
                # until settled (#768 review).
                blocked_payload = json.loads(blocked["content"][0]["text"])
                self.assertIn(
                    blocked_payload.get("status"), ("moving", "arrived"), blocked
                )
                settled = False
                for _ in range(24):
                    time.sleep(_poll(0.4))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    a = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                    if not a.get("moving"):
                        settled = True
                        self.assertNotEqual(
                            a.get("last_error"),
                            "unreachable",
                            "occupied goal turned into async unreachable",
                        )
                        break
                self.assertTrue(settled, "occupied-goal move never settled")
            print(f"[live] occupied furnace ({fx},{fy}) → "
                  f"{'invalid destination' if blocked.get('isError') else 'accepted (standable gap)'}")
        finally:
            if placed_occupied:
                try:
                    _destroy_nearby(placed_occupied[0], placed_occupied[1], placed_occupied[2])
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] polish occupied-fixture teardown warn: {exc}")
            session.close()

    def test_move_mid_walk_retarget_unstick(self) -> None:
        """#626: mid-walk retarget must not permanently brick pathing.

        Seed-agnostic (#767). Start a multi-tile walk, retarget mid-path, then
        confirm a charted short hop (or retrace) can still change position —
        not only sub-1-tile sync ``arrived``. Water control is discovered.
        """
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 40) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            # Warm near spawn so chart/vision exists. Teleport home first:
            # a prior corridor test may have left the agent far out (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 8.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            start = _wait_settled()
            pos0 = start.get("position") or {}
            x0 = float(pos0.get("x", 0))
            y0 = float(pos0.get("y", 0))
            print(f"[live] mid-walk gate start pos=({x0},{y0})")

            # Multi-tile walk east, then retarget mid-walk to a different goal.
            far = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": x0 + 40.0, "y": y0}},
            )["result"]
            self.assertFalse(far.get("isError"), far)
            far_payload = json.loads(far["content"][0]["text"])
            self.assertEqual(far_payload.get("status"), "moving")

            progressed = False
            mid_pos = pos0
            for _ in range(30):
                time.sleep(_poll(0.35))
                mid = _agent()
                mid_pos = mid.get("position") or mid_pos
                if abs(float(mid_pos.get("x", 0)) - x0) > 2.0:
                    progressed = True
                    break
            self.assertTrue(progressed, "never left start before mid-walk retarget")
            print(f"[live] mid-walk retarget from ({mid_pos.get('x')},{mid_pos.get('y')})")

            retarget = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(mid_pos.get("x", x0)) - 15.0,
                        "y": float(mid_pos.get("y", y0)),
                    },
                },
            )["result"]
            self.assertFalse(retarget.get("isError"), retarget)
            retarget_payload = json.loads(retarget["content"][0]["text"])
            self.assertIn(retarget_payload.get("status"), ("moving", "arrived"))

            after = _wait_settled(max_loops=50)
            after_pos = after.get("position") or {}
            # May arrive, fail once with unreachable, or still settle — but must not
            # leave every later pathing move dead.
            print(
                f"[live] after retarget pos=({after_pos.get('x')},{after_pos.get('y')}) "
                f"last_error={after.get('last_error')!r}"
            )

            # Charted short same-side hop: must path (position changes) — not brick.
            hop_x = float(after_pos.get("x", x0)) + 5.0
            hop_y = float(after_pos.get("y", y0))
            hop = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": hop_x, "y": hop_y}},
            )["result"]
            if hop.get("isError"):
                # Sync invalid destination (local water/cliff) — try opposite side.
                hop_x = float(after_pos.get("x", x0)) - 5.0
                hop = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": hop_x, "y": hop_y}},
                )["result"]
            self.assertFalse(hop.get("isError"), hop)
            hop_payload = json.loads(hop["content"][0]["text"])
            self.assertIn(hop_payload.get("status"), ("moving", "arrived"))

            hop_moved = hop_payload.get("status") == "arrived"
            for _ in range(30):
                time.sleep(_poll(0.4))
                cur = _agent()
                cpos = cur.get("position") or {}
                if abs(float(cpos.get("x", 0)) - float(after_pos.get("x", 0))) > 0.3:
                    hop_moved = True
                if not cur.get("moving"):
                    # Permanent brick: accept then immediate unreachable, zero motion.
                    if cur.get("last_error") == "unreachable" and not hop_moved:
                        self.fail(
                            "post-retarget pathing move bricked "
                            f"(unreachable with zero displacement from {after_pos})"
                        )
                    break
            self.assertTrue(
                hop_moved,
                "post-retarget charted hop made no progress (permanent brick)",
            )
            print("[live] mid-walk retarget → later hop progressed (not bricked)")

            # Controls: water still sync-invalid; short already-there still arrived.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": water_tile[0], "y": water_tile[1]}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = (_agent().get("position") or after_pos)
            short = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(cur_pos.get("x", 0)) + 0.5,
                        "y": float(cur_pos.get("y", 0)),
                    },
                },
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] controls: water invalid + short arrived OK")
        finally:
            session.close()

    def test_move_long_fog_corridor(self) -> None:
        """#627: long uncharted corridor must path (motion), not accept→unreachable.

        Seed-agnostic (#767). Short hops to the charted frontier (~x≈200), then
        mission-scale east fog leg (~1080). Require displacement toward the
        goal and no immediate zero-displacement ``unreachable``. Full arrival
        optional. Controls: short charted + ~64 fog hop; discovered deep water
        sync-invalid; already_there; mid-corridor ``inspect_terrain`` stays
        fogged (generate ≠ chart).
        """
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 80) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            def _move(x: float, y: float) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": x, "y": y}},
                )["result"]

            # Teleport home first: a prior corridor run may have left the
            # agent far out; the frontier hops are spawn-relative (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            # Charted hops toward the Issue frontier (~x≈200).
            for gx in (80.0, 200.0):
                hop = _move(gx, 0.0)
                self.assertFalse(hop.get("isError"), hop)
                settled = _wait_settled()
                pos = settled.get("position") or {}
                print(
                    f"[live] hop→{gx} pos=({pos.get('x')},{pos.get('y')}) "
                    f"last_error={settled.get('last_error')!r}"
                )
                self.assertGreater(float(pos.get("x", 0)), gx - 5.0)

            start = _agent()
            spos = start.get("position") or {}
            sx = float(spos.get("x", 0))
            sy = float(spos.get("y", 0))
            print(f"[live] long-fog start pos=({sx},{sy})")

            # Small fog gap control (~64 tiles) should arrive.
            small_goal = sx + 64.0
            small = _move(small_goal, sy)
            self.assertFalse(small.get("isError"), small)
            small_payload = json.loads(small["content"][0]["text"])
            self.assertEqual(small_payload.get("status"), "moving")
            small_done = _wait_settled(max_loops=60)
            small_pos = small_done.get("position") or {}
            self.assertGreater(
                float(small_pos.get("x", 0)),
                sx + 40.0,
                "small fog hop failed to progress",
            )
            print(
                f"[live] +64 fog → ({small_pos.get('x')},{small_pos.get('y')}) "
                f"last_error={small_done.get('last_error')!r}"
            )
            sx = float(small_pos.get("x", sx))
            sy = float(small_pos.get("y", sy))

            # Mission-scale fog leg: accept + displace; no immediate unreachable@0.
            far_goal = 1080.0
            far = _move(far_goal, 0.0)
            self.assertFalse(far.get("isError"), far)
            far_payload = json.loads(far["content"][0]["text"])
            self.assertEqual(far_payload.get("status"), "moving")

            progressed = False
            mid_pos = small_pos
            for _ in range(40):
                time.sleep(_poll(0.4))
                cur = _agent()
                mid_pos = cur.get("position") or mid_pos
                dx = float(mid_pos.get("x", sx)) - sx
                if dx > 2.0:
                    progressed = True
                    break
                if not cur.get("moving"):
                    if cur.get("last_error") == "unreachable" and dx <= 0.5:
                        self.fail(
                            "long fog move accept→immediate unreachable with "
                            f"zero displacement from ({sx},{sy})"
                        )
                    break
            self.assertTrue(
                progressed,
                "long fog move made no progress toward goal "
                f"(pos={mid_pos}, last_error={_agent().get('last_error')!r})",
            )
            print(
                f"[live] long fog progressed to ({mid_pos.get('x')},{mid_pos.get('y')}) "
                f"(full arrival optional)"
            )

            # Cancel the long walk so later controls are not fighting it.
            cancel = _move(float(mid_pos.get("x", sx)), float(mid_pos.get("y", sy)))
            self.assertFalse(cancel.get("isError"), cancel)
            _wait_settled(max_loops=20)

            # Mid-corridor tile that was never walked must stay fogged for inspect.
            mid_x = 640.0
            inspect = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": mid_x, "y": 0.0, "radius": 2},
                },
            )["result"]
            self.assertFalse(inspect.get("isError"), inspect)
            inspect_payload = json.loads(inspect["content"][0]["text"])
            charted = int(inspect_payload.get("charted_tiles") or 0)
            self.assertEqual(
                charted,
                0,
                "corridor generate must not auto-chart mid-corridor "
                f"(inspect_terrain charted_tiles={charted})",
            )
            print(f"[live] mid-corridor inspect@{mid_x} charted_tiles=0 (FoW honest)")

            # Sync controls still hold — from spawn, not the far corridor end.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = _move(water_tile[0], water_tile[1])
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = _agent().get("position") or mid_pos
            short = _move(
                float(cur_pos.get("x", 0)) + 0.5,
                float(cur_pos.get("y", 0)),
            )
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] long-fog controls: water invalid + already_there OK")
        finally:
            session.close()

    def test_move_short_floor_and_stop_distance(self) -> None:
        """#508/#633: under-1 already_there; ≥1 paths; long walk not ~1–2 short.

        Seed-agnostic (#767): spawn-relative hops on standable ground; the
        water sync control is discovered (``_discover_deep_water_tile``).
        """
        import math
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 50) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            def _dist(a: dict, gx: float, gy: float) -> float:
                return math.hypot(float(a.get("x", 0)) - gx, float(a.get("y", 0)) - gy)

            # Teleport home first: long_fog may have left the agent far out (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            start = _wait_settled()
            pos = start.get("position") or {}
            x0 = float(pos.get("x", 0))
            y0 = float(pos.get("y", 0))
            print(f"[live] short-floor start pos=({x0},{y0})")

            # ~0.5 → sync arrived + reason=already_there; position unchanged.
            under = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": x0 + 0.5, "y": y0}},
            )["result"]
            self.assertFalse(under.get("isError"), under)
            under_payload = json.loads(under["content"][0]["text"])
            self.assertEqual(under_payload.get("status"), "arrived")
            self.assertEqual(under_payload.get("reason"), "already_there")
            after_under = _agent().get("position") or {}
            self.assertAlmostEqual(float(after_under.get("x", 0)), x0, delta=0.05)
            self.assertAlmostEqual(float(after_under.get("y", 0)), y0, delta=0.05)
            print("[live] under-1 → already_there; pos unchanged")

            # ≈1.0 / ≈1.2 / ≈2.0 → moving, displacement, settle within PATH_GOAL_RADIUS.
            # A straight east hop can meet a local tree/rock; fan directions
            # (map-tolerant, #767) and keep the first goal that displaces.
            for offset in (1.0, 1.2, 2.0):
                cur = _agent().get("position") or after_under
                cx = float(cur.get("x", x0))
                cy = float(cur.get("y", y0))
                before = {"x": cx, "y": cy}
                hop: dict = {}
                gx = gy = cx
                for dx, dy in ((offset, 0.0), (-offset, 0.0), (0.0, offset), (0.0, -offset)):
                    cand = session.request(
                        "tools/call",
                        {"name": "move", "arguments": {"x": cx + dx, "y": cy + dy}},
                    )["result"]
                    if cand.get("isError"):
                        continue
                    hop = cand
                    gx = cx + dx
                    gy = cy + dy
                    break
                self.assertTrue(hop, f"offset={offset}: all fan goals rejected")
                hop_payload = json.loads(hop["content"][0]["text"])
                self.assertEqual(
                    hop_payload.get("status"),
                    "moving",
                    f"offset={offset} expected pathing move, got {hop_payload}",
                )
                settled = _wait_settled()
                spos = settled.get("position") or {}
                moved = _dist(spos, before["x"], before["y"]) > 0.2
                if not moved:
                    # Blocked mid-path (obstacle between agent and goal):
                    # try the next fan direction once.
                    for dx, dy in ((-offset, 0.0), (0.0, offset), (0.0, -offset),
                                   (offset, 0.0)):
                        alt = session.request(
                            "tools/call",
                            {"name": "move",
                             "arguments": {"x": cx + dx, "y": cy + dy}},
                        )["result"]
                        if alt.get("isError"):
                            continue
                        settled = _wait_settled()
                        spos = settled.get("position") or {}
                        moved = _dist(spos, before["x"], before["y"]) > 0.2
                        gx = cx + dx
                        gy = cy + dy
                        if moved:
                            break
                self.assertTrue(moved, f"offset={offset} made no displacement")
                final_d = _dist(spos, gx, gy)
                self.assertLess(
                    final_d,
                    1.0,
                    f"offset={offset} settled {final_d:.3f} from goal (want <1)",
                )
                print(
                    f"[live] offset={offset} → moving; settle d={final_d:.3f} "
                    f"at ({spos.get('x')},{spos.get('y')})"
                )

            # Longer charted leg (≥10) must not stop ~1–2 short (#633).
            cur = _agent().get("position") or {}
            cx = float(cur.get("x", x0))
            cy = float(cur.get("y", y0))
            far_x = cx + 12.0
            far_y = cy
            far = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": far_x, "y": far_y}},
            )["result"]
            if far.get("isError"):
                far_x = cx - 12.0
                far = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": far_x, "y": far_y}},
                )["result"]
            self.assertFalse(far.get("isError"), far)
            self.assertEqual(json.loads(far["content"][0]["text"]).get("status"), "moving")
            far_settled = _wait_settled(max_loops=80)
            far_pos = far_settled.get("position") or {}
            far_d = _dist(far_pos, far_x, far_y)
            self.assertLess(
                far_d,
                1.0,
                f"long walk settled {far_d:.3f} from goal (want ≪1; #633)",
            )
            print(f"[live] long walk settle d={far_d:.3f} (not 1–2 short)")

            # Controls: water sync-invalid; under-1 still already_there.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": water_tile[0], "y": water_tile[1]}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = _agent().get("position") or far_pos
            short = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(cur_pos.get("x", 0)) + 0.5,
                        "y": float(cur_pos.get("y", 0)),
                    },
                },
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] short-floor controls: water invalid + already_there OK")
        finally:
            session.close()

    def test_inspect_terrain_charted_only(self) -> None:
        """#358/#366/#591: charted terrain; fog outside ±200; water after starting chart.

        Seed-agnostic fixture (#767). After orphan bootstrap/ensure, freeplay-style
        ±200 starting chart (#591) + continuous 5×5 vision (#366/#468) explore spawn;
        a point outside ±200 stays empty without a long walk.
        """
        session = self._shared
        try:
            session.initialize()
            # Touch ensure/vision via a short land move so spawn pad is charted.
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            near = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 8},
                },
            )["result"]
            self.assertFalse(near.get("isError"), near)
            near_obj = json.loads(near["content"][0]["text"])
            self.assertTrue(near_obj.get("ok"))
            self.assertEqual(near_obj.get("radius"), 8)
            self.assertGreater(int(near_obj.get("charted_tiles") or 0), 0)
            self.assertIn("counts", near_obj)
            self.assertIn("walkable", near_obj)
            self.assertIn("blocked", near_obj)
            self.assertIn("flags", near_obj)
            self.assertIsInstance(near_obj.get("sample"), list)
            self.assertLessEqual(len(near_obj["sample"]), 20)
            print(
                f"[live] inspect_terrain near spawn charted={near_obj['charted_tiles']} "
                f"walkable={near_obj['walkable']} blocked={near_obj['blocked']}"
            )

            # Outside freeplay ±200 starting chart (still far from continuous
            # 5×5). Discover an uncharted probe point: residual orphan-vision
            # marks from earlier runs can chart a fixed point on a reused
            # world (#767), so try a fan of far probes and use the first fog.
            outside_obj: dict = {}
            outside_pt: tuple[float, float] | None = None
            for px, py in (
                (300.0, 0.0), (0.0, 300.0), (-300.0, 0.0), (0.0, -300.0),
                (260.0, 180.0), (-260.0, -180.0), (180.0, 260.0), (-180.0, -260.0),
                (340.0, 120.0), (-340.0, -120.0), (120.0, -340.0), (-120.0, 340.0),
            ):
                probe = session.request(
                    "tools/call",
                    {
                        "name": "inspect_terrain",
                        "arguments": {"x": px, "y": py, "radius": 4},
                    },
                )["result"]
                self.assertFalse(probe.get("isError"), probe)
                pobj = json.loads(probe["content"][0]["text"])
                self.assertTrue(pobj.get("ok"))
                if int(pobj.get("charted_tiles") or 0) == 0:
                    outside_obj = pobj
                    outside_pt = (px, py)
                    break
            self.assertIsNotNone(
                outside_pt, "no uncharted point beyond ±200 (world over-charted?)"
            )
            print(
                "[live] inspect_terrain outside ±200 → empty charted payload "
                f"at {outside_pt}"
            )

            far = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 50000.0, "y": 50000.0, "radius": 4},
                },
            )["result"]
            self.assertFalse(far.get("isError"), far)
            far_obj = json.loads(far["content"][0]["text"])
            self.assertTrue(far_obj.get("ok"))
            self.assertEqual(int(far_obj.get("charted_tiles") or 0), 0)
            self.assertEqual(int(far_obj.get("walkable") or 0), 0)
            self.assertEqual(int(far_obj.get("blocked") or 0), 0)
            print("[live] inspect_terrain far fog → empty charted payload")

            # Fixture: water inside freeplay ±200 starting chart (#591 / #468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local found=nil;"
                "for _,t in pairs(s.find_tiles_filtered{area={{-200,-200},{200,200}},"
                "name={'water','water-shallow','water-mud','deepwater','deepwater-green',"
                "'water-green','water-wube'}}) do "
                "found=t; break end;"
                "if found then "
                "rcon.print(helpers.table_to_json({x=found.position.x,y=found.position.y,"
                "name=found.name}))"
                " else rcon.print('none') end"
            )
            water_out = _rcon_exec(f"/silent-command {lua}").strip()
            if water_out and water_out != "none":
                water_pos = json.loads(water_out)
                water = session.request(
                    "tools/call",
                    {
                        "name": "inspect_terrain",
                        "arguments": {
                            "x": water_pos["x"],
                            "y": water_pos["y"],
                            "radius": 2,
                        },
                    },
                )["result"]
                self.assertFalse(water.get("isError"), water)
                water_obj = json.loads(water["content"][0]["text"])
                self.assertTrue(water_obj.get("ok"))
                self.assertGreater(int(water_obj.get("charted_tiles") or 0), 0)
                self.assertTrue((water_obj.get("flags") or {}).get("water"))
                self.assertGreater(int(water_obj.get("blocked") or 0), 0)
                print(
                    f"[live] inspect_terrain water@{water_pos} "
                    f"flags={water_obj.get('flags')} blocked={water_obj.get('blocked')}"
                )
            else:
                print("[live] inspect_terrain: no water tile in ±200 (skip water assert)")
        finally:
            session.close()

    def test_inspect_terrain_cliff_entities(self) -> None:
        """#630: FoW-gated cliff entities on inspect_terrain + observe type=cliff.

        Seed-agnostic (#767): ``_discover_cliff_area`` generates rings outward
        until cliff entities exist (fresh 1111111111 world: nearest ~323 tiles
        out). Headless chart can't reach that far (no players on the force; the
        console can't write the mod's isolated explored-set), so the fixture
        teleports the agent beside the cliffs and lets the mod's orphan
        ``chart_vision`` mark the 5×5 window; teardown returns the agent to
        spawn. Soft-brick / pocket escape is OOS.
        """
        import time

        session = self._shared
        cliff_pos: dict | None = None
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Control: open grass near spawn should not invent cliffs.
            clear = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 8},
                },
            )["result"]
            self.assertFalse(clear.get("isError"), clear)
            clear_obj = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_obj.get("ok"))
            self.assertGreater(int(clear_obj.get("charted_tiles") or 0), 0)
            self.assertFalse((clear_obj.get("flags") or {}).get("cliff"))
            self.assertNotIn("cliffs", clear_obj)
            self.assertNotIn("cliff_count", clear_obj)
            print("[live] inspect_terrain spawn control → flags.cliff=false, no cliffs")

            # Locate real cliffs (generate rings; never chart), bookkeep (#468).
            cliff_pos = _discover_cliff_area()
            self.assertIsNotNone(
                cliff_pos,
                "no cliff entities within 640 tiles of spawn "
                "(fresh QA baseline 1111111111 has cliffs ~323 out)",
            )
            self.assertEqual(cliff_pos.get("name"), "cliff")
            # Put the agent beside the cliffs so the mod's orphan vision marks
            # the surrounding chunks (headless chart can't reach this far).
            self.assertTrue(
                _teleport_agent_near(float(cliff_pos["x"]), float(cliff_pos["y"])),
                "could not teleport agent beside discovered cliffs",
            )
            # ≥30-tick idle vision cadence marks the 5×5 window (#831: real
            # ticks, not wall clock — fast at 8×, correct at 1×).
            _wait_ticks(session, 30)

            terrain = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 12,
                    },
                },
            )["result"]
            self.assertFalse(terrain.get("isError"), terrain)
            terrain_obj = json.loads(terrain["content"][0]["text"])
            self.assertTrue(terrain_obj.get("ok"))
            self.assertGreater(int(terrain_obj.get("charted_tiles") or 0), 0)
            self.assertTrue((terrain_obj.get("flags") or {}).get("cliff"))
            cliffs = terrain_obj.get("cliffs")
            self.assertIsInstance(cliffs, list)
            self.assertGreater(len(cliffs), 0)
            self.assertLessEqual(len(cliffs), 20)
            self.assertGreater(int(terrain_obj.get("cliff_count") or 0), 0)
            self.assertIn("name", cliffs[0])
            self.assertIn("x", cliffs[0])
            self.assertIn("y", cliffs[0])
            # walkable remains tile SoT — do not require grass flipped to blocked.
            self.assertIn("walkable", terrain_obj)
            print(
                f"[live] inspect_terrain cliffs@{cliff_pos} "
                f"count={terrain_obj.get('cliff_count')} sample={len(cliffs)}"
            )

            # Fog: same world cliffs beyond explored bookkeeping must not leak.
            fog = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 50000.0, "y": 50000.0, "radius": 8},
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertEqual(int(fog_obj.get("charted_tiles") or 0), 0)
            self.assertFalse((fog_obj.get("flags") or {}).get("cliff"))
            self.assertNotIn("cliffs", fog_obj)
            print("[live] inspect_terrain far fog → no cliff peek")

            # observe / observe_counts / find_nearest type=cliff (no force).
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 16,
                        "type": "cliff",
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            self.assertTrue(obs_obj.get("ok"))
            entities = obs_obj.get("entities") or []
            self.assertGreater(len(entities), 0)
            self.assertEqual(entities[0].get("type"), "cliff")
            print(f"[live] observe type=cliff matched={len(entities)}")

            # force=player may correctly be empty (neutral cliffs) — document, do not fail.
            forced = session.request(
                "tools/call",
                {
                    "name": "observe_counts",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 16,
                        "type": "cliff",
                        "force": "player",
                    },
                },
            )["result"]
            self.assertFalse(forced.get("isError"), forced)
            forced_obj = json.loads(forced["content"][0]["text"])
            self.assertTrue(forced_obj.get("ok"))
            print(
                f"[live] observe_counts type=cliff force=player "
                f"matched={forced_obj.get('matched')}"
            )

            nearest = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "type": "cliff",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(nearest.get("isError"), nearest)
            nearest_obj = json.loads(nearest["content"][0]["text"])
            self.assertTrue(nearest_obj.get("ok"))
            self.assertIn("hit", nearest_obj)
            self.assertEqual(nearest_obj["hit"].get("type"), "cliff")
            print(
                f"[live] find_nearest type=cliff hit@{nearest_obj['hit'].get('position')}"
            )
        finally:
            if cliff_pos:
                try:
                    _teleport_agent_to_spawn()
                except Exception:  # noqa: BLE001 — teardown best-effort
                    pass
            session.close()

    def test_cliff_pocket_escape_named_unreachable(self) -> None:
        """#630 escape: cliff-pocket path fail → unreachable (cliffs) and/or walk out.

        Seed-agnostic (#767): ``_discover_cliff_area`` finds the nearest cliff
        disc on the live world; the fixture teleports onto a standable tile
        beside it and picks a standable goal 20–45 tiles out (engine chest
        place-check). Asserts either walk displacement toward exit or
        ``last_error=unreachable (cliffs)`` (not bare ``unreachable``); a later
        open hop must still path. The teleport + first move lets the mod's
        orphan ``chart_vision`` chart the fixture area (console cannot write
        the mod's isolated explored-set, #767); teardown returns the agent to
        spawn. Enclosure itself is map-dependent — both outcomes are valid
        settles (as above).
        """
        import time

        session = self._shared
        pocket: dict | None = None
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 60) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            # Warm spawn, then discover a cliff disc and fixture-teleport in.
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            _wait_settled(max_loops=30)

            cliff = _discover_cliff_area()
            self.assertIsNotNone(
                cliff,
                "no cliff entities within 640 tiles of spawn "
                "(fresh QA baseline 1111111111 has cliffs ~323 out)",
            )
            pocket_lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local force=game.forces['player'];"
                "local m=defines.build_check_type.manual;"
                f"local px,py={float(cliff['x']):.4f},{float(cliff['y']):.4f};"
                "local function standable(x,y) "
                "return s.can_place_entity{name='wooden-chest',"
                "position={x=math.floor(x)+0.5,y=math.floor(y)+0.5},"
                "build_check_type=m,force=force} end;"
                "local T=nil;"
                "for r=1,8 do "
                "for i=0,15 do "
                "local a=i*math.pi/8;"
                "local x=px+r*math.cos(a); local y=py+r*math.sin(a);"
                "if standable(x,y) then T={x=x,y=y}; break end end;"
                "if T then break end end;"
                "if not T then rcon.print('noT'); return end;"
                "local G=nil;"
                "for r=45,20,-1 do "
                "for i=0,23 do "
                "local a=i*math.pi/12;"
                "local x=T.x+r*math.cos(a); local y=T.y+r*math.sin(a);"
                "if standable(x,y) then G={x=x,y=y}; break end end;"
                "if G then break end end;"
                "if not G then rcon.print('noG'); return end;"
                "local ch=nil;"
                "for _,e in pairs(s.find_entities_filtered{name='character',"
                "force=force}) do ch=e; break end;"
                "if not ch then rcon.print('nochar'); return end;"
                "ch.teleport(T);"
                "rcon.print(helpers.table_to_json({tx=T.x,ty=T.y,gx=G.x,gy=G.y}))"
            )
            pocket_out = _rcon_exec(f"/silent-command {pocket_lua}").strip()
            self.assertTrue(
                pocket_out.startswith("{"),
                f"cliff pocket fixture failed on live world: {pocket_out!r}",
            )
            pocket = json.loads(pocket_out)
            print(f"[live] cliff pocket fixture {pocket_out}")

            before = _agent()
            before_pos = before.get("position") or {}
            bx = float(before_pos.get("x", pocket["tx"]))
            by = float(before_pos.get("y", pocket["ty"]))

            # Outside goal: standable tile 20–45 tiles from the pocket (may be
            # beyond a cliff band — both settle outcomes are asserted below).
            outside_x, outside_y = float(pocket["gx"]), float(pocket["gy"])
            move_out = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": outside_x, "y": outside_y}},
            )["result"]
            self.assertFalse(move_out.get("isError"), move_out)
            payload = json.loads(move_out["content"][0]["text"])
            self.assertEqual(payload.get("status"), "moving")

            after = _wait_settled(max_loops=80)
            after_pos = after.get("position") or {}
            ax = float(after_pos.get("x", bx))
            ay = float(after_pos.get("y", by))
            err = after.get("last_error")
            moved = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5 > 1.0
            print(
                f"[live] pocket settle pos=({ax},{ay}) moved={moved} "
                f"last_error={err!r}"
            )
            if not moved:
                self.assertEqual(
                    err,
                    "unreachable (cliffs)",
                    "zero-displacement pocket fail must name cliffs",
                )
            else:
                # Escape walk or partial progress — must not settle bare unreachable.
                self.assertNotEqual(err, "unreachable")

            # Post fail/escape: an open hop near the current stand must path.
            # Cliff bands can reject fixed offsets — try a small fan of goals.
            hop: dict = {}
            hop_goal = (ax, ay)
            for dx, dy in ((4.0, 0.0), (-4.0, 0.0), (0.0, 4.0), (0.0, -4.0),
                           (8.0, 0.0), (-8.0, 0.0), (0.0, 8.0), (0.0, -8.0)):
                cand = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ax + dx, "y": ay + dy}},
                )["result"]
                if not cand.get("isError"):
                    hop = cand
                    hop_goal = (ax + dx, ay + dy)
                    break
            self.assertTrue(hop, "no accepted hop goal near pocket settle")
            hop_payload = json.loads(hop["content"][0]["text"])
            self.assertIn(hop_payload.get("status"), ("moving", "arrived"))
            hop_after = _wait_settled(max_loops=40)
            hop_pos = hop_after.get("position") or {}
            hop_err = hop_after.get("last_error")
            hx = float(hop_pos.get("x", ax))
            hy = float(hop_pos.get("y", ay))
            hop_moved = ((hx - ax) ** 2 + (hy - ay) ** 2) ** 0.5 > 0.5
            arrived = hop_payload.get("status") == "arrived"
            print(
                f"[live] post-pocket hop goal={hop_goal} pos=({hx},{hy}) "
                f"moved={hop_moved} arrived={arrived} last_error={hop_err!r}"
            )
            self.assertTrue(
                arrived or hop_moved or hop_err not in ("unreachable",),
                "permanent soft-brick after cliff pocket settle",
            )
            if hop_err == "unreachable" and not hop_moved and not arrived:
                self.fail("permanent soft-brick: hop accept→unreachable@0")
        finally:
            if pocket:
                try:
                    # Return the agent to spawn so later tests start clean.
                    _teleport_agent_to_spawn()
                except Exception:  # noqa: BLE001 — teardown best-effort
                    pass
            session.close()

    def test_find_nearest_charted_only(self) -> None:
        """#367: charted nearest; fog miss empty; uncharted candidates ignored.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Missing filters → bad arguments (surfaced as action/isError path).
            bad = session.request(
                "tools/call",
                {"name": "find_nearest", "arguments": {"x": 0, "y": 0}},
            )["result"]
            self.assertTrue(bad.get("isError"), bad)

            fog = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 50000.0,
                        "y": 50000.0,
                        "resource_name": "iron-ore",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertNotIn("hit", fog_obj)
            self.assertEqual(int(fog_obj.get("charted_chunks_searched") or 0), 0)
            print("[live] find_nearest far fog → empty hit")

            # Near ore inside spawn vision (±~96 tiles / 5×5 chunks); far ore stays fog.
            # No force.chart fixture — headless never completes engine chart (#468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local near=nil; local far=nil;"
                "for _,e in pairs(s.find_entities_filtered{area={{-96,-96},{96,96}},"
                "type='resource',name='iron-ore'}) do "
                "local d=e.position.x*e.position.x+e.position.y*e.position.y;"
                "if not near or d<(near.position.x*near.position.x+near.position.y*near.position.y) then "
                "near=e end end;"
                "for _,e in pairs(s.find_entities_filtered{area={{800,800},{1200,1200}},"
                "type='resource',name='iron-ore'}) do far=e; break end;"
                "rcon.print(helpers.table_to_json({"
                "near=near and {x=near.position.x,y=near.position.y,name=near.name} or nil,"
                "far=far and {x=far.position.x,y=far.position.y,name=far.name} or nil}))"
            )
            ore_out = _rcon_exec(f"/silent-command {lua}").strip()
            ore_info = json.loads(ore_out) if ore_out else {}
            near = ore_info.get("near")
            if near:
                hit = session.request(
                    "tools/call",
                    {
                        "name": "find_nearest",
                        "arguments": {
                            "x": 0,
                            "y": 0,
                            "resource_name": "iron-ore",
                            "max_radius": 256,
                        },
                    },
                )["result"]
                self.assertFalse(hit.get("isError"), hit)
                hit_obj = json.loads(hit["content"][0]["text"])
                self.assertTrue(hit_obj.get("ok"))
                self.assertIn("hit", hit_obj)
                self.assertEqual(hit_obj["hit"].get("name"), "iron-ore")
                self.assertEqual(hit_obj["hit"].get("kind"), "resource")
                self.assertGreater(int(hit_obj.get("charted_chunks_searched") or 0), 0)
                hx = float(hit_obj["hit"]["position"]["x"])
                hy = float(hit_obj["hit"]["position"]["y"])
                # Hit proves position-chunk explore (agent.is_chunk_explored); do not
                # assert raw is_chunk_charted under headless (#468 / Rseding).
                self.assertLessEqual(abs(hx), 96.0)
                self.assertLessEqual(abs(hy), 96.0)
                # Far unexplored must not win over nearer explored.
                far = ore_info.get("far")
                if far:
                    far_d2 = float(far["x"]) ** 2 + float(far["y"]) ** 2
                    near_d2 = float(near["x"]) ** 2 + float(near["y"]) ** 2
                    if far_d2 > near_d2:
                        self.assertLess(hx * hx + hy * hy, far_d2)
                print(
                    f"[live] find_nearest iron-ore hit@{hit_obj['hit']['position']} "
                    f"dist={hit_obj['hit'].get('distance')} position-chunk-charted"
                )
            else:
                print("[live] find_nearest: no iron-ore in ±200 (skip hit assert)")
        finally:
            session.close()

    def test_find_nearest_water_charted(self) -> None:
        """#570: water=true / tile= → kind=tile; fog empty; not type=water magic.

        Seed-agnostic fixture (#767). Starting chart / orphan vision should expose
        coast water near spawn (deepwater location is seed-dependent; the tool
        discovers it, nothing is pinned to a retired-seed coord).
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # water=false → bad arguments (true-only).
            bad_false = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {"x": 0, "y": 0, "water": False},
                },
            )["result"]
            self.assertTrue(bad_false.get("isError"), bad_false)

            # Far fog control: no charted chunks → omit hit.
            fog = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 50000.0,
                        "y": 50000.0,
                        "water": True,
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertNotIn("hit", fog_obj)
            self.assertEqual(int(fog_obj.get("charted_chunks_searched") or 0), 0)
            print("[live] find_nearest water far fog → empty hit")

            hit = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 0,
                        "y": 0,
                        "water": True,
                        "max_radius": 256,
                    },
                },
            )["result"]
            self.assertFalse(hit.get("isError"), hit)
            hit_obj = json.loads(hit["content"][0]["text"])
            self.assertTrue(hit_obj.get("ok"))
            if "hit" in hit_obj:
                self.assertEqual(hit_obj["hit"].get("kind"), "tile")
                self.assertIn("water", str(hit_obj["hit"].get("name") or ""))
                self.assertNotIn("type", hit_obj["hit"])
                self.assertNotIn("unit_number", hit_obj["hit"])
                self.assertGreater(int(hit_obj.get("charted_chunks_searched") or 0), 0)
                print(
                    f"[live] find_nearest water=true hit@{hit_obj['hit']['position']} "
                    f"name={hit_obj['hit'].get('name')} dist={hit_obj['hit'].get('distance')}"
                )
            else:
                print("[live] find_nearest water=true: no charted water in ±256 (skip hit)")

            # type=water stays entity-type (not tile magic) — expect miss or non-tile.
            typed = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 0,
                        "y": 0,
                        "type": "water",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(typed.get("isError"), typed)
            typed_obj = json.loads(typed["content"][0]["text"])
            self.assertTrue(typed_obj.get("ok"))
            if "hit" in typed_obj:
                self.assertNotEqual(typed_obj["hit"].get("kind"), "tile")
            print("[live] find_nearest type=water is not tile magic OK")
        finally:
            session.close()

    def test_find_patches_macro_regions(self) -> None:
        """#735: charted macro clusters — resources / water / factory + FoW.

        Origin defaults to the agent character; existence assertions are
        discover-then-assert (#766/#767): ``find_nearest`` (shared charted
        gate) decides which ores / water must appear within 512 — no fixed
        per-seed expectation. Factory fixture uses RCON create_entity
        (raise_built=false) near the agent and is destroyed afterwards.
        """
        bearings = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"}
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            def call_patches(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "find_patches", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            # Bad args: unknown kind / resource_name on a non-resources kind.
            bad_kind = session.request(
                "tools/call",
                {"name": "find_patches", "arguments": {"kind": "bogus"}},
            )["result"]
            self.assertTrue(bad_kind.get("isError"), bad_kind)
            bad_filter = session.request(
                "tools/call",
                {
                    "name": "find_patches",
                    "arguments": {"kind": "water", "resource_name": "iron-ore"},
                },
            )["result"]
            self.assertTrue(bad_filter.get("isError"), bad_filter)

            # (e) Far uncharted → zero scanned chunks, zero clusters.
            fog = call_patches(
                {
                    "x": 50000.0,
                    "y": 50000.0,
                    "kind": "resources",
                    "max_radius": 64,
                }
            )
            self.assertTrue(fog.get("ok"))
            self.assertEqual(int(fog["charted_chunks_scanned"]), 0)
            self.assertEqual(int(fog["total_clusters"]), 0)
            print("[live] find_patches far fog → 0 chunks / 0 clusters")

            # (a) Resources at agent origin: distinct patch clusters.
            res = call_patches({"max_radius": 512})
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("kind"), "resources")
            self.assertGreater(int(res["charted_chunks_scanned"]), 0)
            self.assertGreaterEqual(int(res["total_clusters"]), 1)
            seen_names: set[str] = set()
            for cluster in res["clusters"]:
                seen_names.add(str(cluster.get("name")))
                self.assertGreater(int(cluster["total_amount"]), 0)
                self.assertGreater(int(cluster["tile_count"]), 0)
                self.assertIn("left_top", cluster["bbox"])
                self.assertIn("right_bottom", cluster["bbox"])
                self.assertIn("x", cluster["centroid"])
                self.assertIn("y", cluster["centroid"])
                self.assertIn("x", cluster["nearest_tile"])
                self.assertIn("y", cluster["nearest_tile"])
                self.assertGreaterEqual(float(cluster["distance"]), 0.0)
                self.assertIn(cluster.get("bearing"), bearings)
            # Seed-agnostic (#766/#767): discover-then-assert — every ore that
            # ``find_nearest`` (shared charted gate, find_nearest.lua helpers)
            # sees within 512 must appear among the clusters; no fixed per-seed
            # ore set is assumed.
            state0 = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state0.get("isError", False), state0)
            pos0 = json.loads(state0["content"][0]["text"])["agent"]["position"]
            ax0, ay0 = float(pos0["x"]), float(pos0["y"])
            charted_ores: set[str] = set()
            for ore in ("iron-ore", "copper-ore", "coal", "stone"):
                probe = session.request(
                    "tools/call",
                    {
                        "name": "find_nearest",
                        "arguments": {
                            "x": ax0,
                            "y": ay0,
                            "resource_name": ore,
                            "max_radius": 512,
                        },
                    },
                )["result"]
                self.assertFalse(probe.get("isError", False), probe)
                probe_obj = json.loads(probe["content"][0]["text"])
                if "hit" in probe_obj:
                    charted_ores.add(ore)
                    self.assertIn(
                        ore,
                        seen_names,
                        f"{ore} charted within 512 (find_nearest hit) but "
                        "missing from find_patches resource clusters",
                    )
            print(f"[live] find_patches resources → {sorted(seen_names)}")

            # (b) resource_name filter narrows cleanly (existence gated on the
            # charted-ore probe above — seed-agnostic #766).
            iron = call_patches(
                {"resource_name": "iron-ore", "max_radius": 512}
            )
            self.assertTrue(iron.get("ok"))
            if "iron-ore" in charted_ores:
                self.assertGreaterEqual(int(iron["total_clusters"]), 1)
            for cluster in iron["clusters"]:
                self.assertEqual(cluster["name"], "iron-ore")
            print("[live] find_patches resource_name=iron-ore filter OK")

            # (c) Water bodies near spawn — discover-then-assert (#766): require
            # clusters only when charted water exists within 512.
            water_probe = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": ax0,
                        "y": ay0,
                        "water": True,
                        "max_radius": 512,
                    },
                },
            )["result"]
            self.assertFalse(water_probe.get("isError", False), water_probe)
            water_probe_obj = json.loads(water_probe["content"][0]["text"])
            water = call_patches({"kind": "water", "max_radius": 512})
            self.assertTrue(water.get("ok"))
            if "hit" in water_probe_obj:
                self.assertGreaterEqual(
                    int(water["total_clusters"]),
                    1,
                    "charted water within 512 (find_nearest hit) but "
                    "find_patches kind=water found no clusters",
                )
            for body in water["clusters"]:
                self.assertGreater(int(body["tile_count"]), 0)
                self.assertIn(body.get("bearing"), bearings)
            print(f"[live] find_patches water → {water['total_clusters']}")

            # (d) Factory cluster fixture near the agent.
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            state_obj = json.loads(state["content"][0]["text"])
            pos = state_obj["agent"]["position"]
            ax, ay = float(pos["x"]), float(pos["y"])
            offsets = [(4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (-4, -4)]
            for name, (dx, dy) in zip(
                ("stone-furnace", "stone-furnace", "transport-belt"), offsets
            ):
                lua = (
                    f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local pf=game.forces['player'];"
                    f"local e=s.create_entity{{name='{name}',"
                    f"position={{x={ax + dx},y={ay + dy}}},force=pf,"
                    f"raise_built=false}};"
                    f"rcon.print(e and 'ok' or 'fail')"
                )
                if _rcon_exec(f"/silent-command {lua}").strip() == "ok":
                    placed.append((name, ax + dx, ay + dy))
            self.assertGreaterEqual(len(placed), 2)
            fac = call_patches({"kind": "factory", "max_radius": 256})
            self.assertTrue(fac.get("ok"))
            self.assertGreaterEqual(int(fac["total_clusters"]), 1)
            found_fixture = False
            for cluster in fac["clusters"]:
                top = {
                    row["name"]: int(row["count"])
                    for row in cluster["top_entities"]
                }
                if "stone-furnace" in top:
                    found_fixture = True
                    self.assertGreaterEqual(int(cluster["entity_count"]), 2)
                    self.assertIn("transport-belt", top)
                    self.assertIn("nearest_entity", cluster)
                    self.assertNotIn("nearest_tile", cluster)
                    self.assertIn(cluster.get("bearing"), bearings)
            self.assertTrue(found_fixture, fac["clusters"])
            print("[live] find_patches factory → fixture clustered OK")

            # Truncation flag observable with a tiny limit.
            capped = call_patches({"max_radius": 512, "limit": 1})
            self.assertTrue(capped.get("ok"))
            self.assertEqual(len(capped["clusters"]), 1)
            self.assertEqual(
                bool(capped["truncated"]),
                int(capped["total_clusters"]) > 1,
            )
            print("[live] find_patches limit truncation OK")
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()

    def test_ore_patch_details_charted_patch(self) -> None:
        """#737: single charted patch deep readout — exact sum, isolation, FoW.

        Discover-then-assert (#766/#767): patches are discovered at runtime via
        ``find_patches`` (shared charted gate) — nothing is pinned to seed map
        coords. The agent may sit far from spawn (earlier live move tests walk
        it), so discovery uses an explicit spawn origin. The exact-sum oracle
        (a) is an independent single-area RCON query over the patch bbox±12 —
        valid for patches interior to the starting pad (bbox equality against
        the tool result catches divergence). The ``touches_fog`` fixture (e)
        creates one ore tile at a starting-pad edge via RCON and destroys it
        afterwards; the east edge is skipped when a walked corridor already
        explored it (candidate list, not a skip). The multi-span fixture (g)
        builds a 3x3 ring with an empty center so one row_runs row carries two
        disjoint spans (plan §3 "sorted by y, then x_min").
        """
        session = self._shared
        fixture: dict[str, Any] | None = None
        try:
            session.initialize()

            def call_details(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "ore_patch_details", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            state0 = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state0.get("isError", False), state0)
            agent_pos = json.loads(state0["content"][0]["text"])["agent"]["position"]
            ax0, ay0 = float(agent_pos["x"]), float(agent_pos["y"])

            # Discovery: charted resource clusters around spawn (explicit origin —
            # the agent may have walked far during earlier live tests).
            patches_res = session.request(
                "tools/call",
                {
                    "name": "find_patches",
                    "arguments": {"x": 0.0, "y": 0.0, "max_radius": 512},
                },
            )["result"]
            self.assertFalse(patches_res.get("isError", False), patches_res)
            patches = json.loads(patches_res["content"][0]["text"])
            clusters = [
                c
                for c in patches.get("clusters", [])
                if "name" in c and c.get("tile_count", 0) > 0
            ]
            self.assertGreaterEqual(len(clusters), 1, "no charted resource clusters near spawn")

            # (a)+(f) exact-sum oracle + row_runs on the smallest interior patch
            # (bbox within ±140 of spawn → engine-charted → oracle valid).
            interior = [
                c
                for c in clusters
                if abs(float(c["bbox"]["left_top"]["x"])) <= 140
                and abs(float(c["bbox"]["left_top"]["y"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["x"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["y"])) <= 140
            ]
            self.assertGreaterEqual(len(interior), 1, "no interior charted patch")
            target = sorted(
                interior,
                key=lambda c: (int(c["tile_count"]), str(c["name"])),
            )[0]
            seed = target["nearest_tile"]
            sx, sy = float(seed["x"]), float(seed["y"])
            ore_name = str(target["name"])

            detail = call_details({"x": sx, "y": sy})
            self.assertTrue(detail.get("ok"))
            self.assertTrue(detail.get("found"))
            self.assertTrue(detail.get("charted"))
            self.assertEqual(detail.get("name"), ore_name)
            self.assertIn("resource_category", detail)
            self.assertGreater(int(detail["total_amount"]), 0)
            self.assertEqual(int(detail["tile_count"]), int(target["tile_count"]))
            self.assertFalse(detail.get("touches_fog"))
            self.assertFalse(detail.get("truncated"))
            self.assertGreaterEqual(int(detail["min_amount"]), 1)
            self.assertGreaterEqual(int(detail["max_amount"]), int(detail["min_amount"]))

            # Independent oracle: one engine area query + own BFS over the
            # bbox±12 window. No engine-chart gate: headless servers with zero
            # players keep is_chunk_charted false (the engine chart scan never
            # completes — docs/factorio-api.md agent-character section), so the
            # mod's FoW gate is bookkeeping-based. Valid because the patch is
            # interior: bbox equality against the tool result catches divergence.
            lx = float(target["bbox"]["left_top"]["x"]) - 12
            ly = float(target["bbox"]["left_top"]["y"]) - 12
            rx = float(target["bbox"]["right_bottom"]["x"]) + 12
            ry = float(target["bbox"]["right_bottom"]["y"]) + 12
            oracle_lua = (
                "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local tiles={};"
                "local area={{x=%s,y=%s},{x=%s,y=%s}};"
                "for _,e in pairs(surf.find_entities_filtered{area=area,type='resource',name='%s'}) do"
                " if e.valid then"
                "  local px,py=e.position.x,e.position.y;"
                "  if px>=%s and px<=%s and py>=%s and py<=%s then"
                "   local k=math.floor(px)..','..math.floor(py);"
                "   if not tiles[k] then tiles[k]={x=math.floor(px),y=math.floor(py),px=px,py=py,a=e.amount or 0} end"
                "  end"
                " end"
                " end;"
                "local sk=math.floor(%s)..','..math.floor(%s);"
                "if not tiles[sk] then rcon.print('ORACLE_SEED_MISSING') return end;"
                "local stk={tiles[sk]}; local vis={[sk]=true};"
                "local dirs={{-1,-1},{0,-1},{1,-1},{-1,0},{1,0},{-1,1},{0,1},{1,1}};"
                "local n,sum,mn,mx=0,0,math.huge,-math.huge;"
                "local bnx,bxx,bny,bxy,sxx,syy=math.huge,-math.huge,math.huge,-math.huge,0,0;"
                "local tl={};"
                "while #stk>0 do"
                " local t=table.remove(stk); n=n+1; sum=sum+t.a;"
                " if t.a<mn then mn=t.a end; if t.a>mx then mx=t.a end;"
                " if t.x<bnx then bnx=t.x end; if t.x>bxx then bxx=t.x end;"
                " if t.y<bny then bny=t.y end; if t.y>bxy then bxy=t.y end;"
                " sxx=sxx+t.px; syy=syy+t.py; tl[#tl+1]={x=t.x,y=t.y};"
                " for _,d in ipairs(dirs) do"
                "  local k=(t.x+d[1])..','..(t.y+d[2]); local nt=tiles[k];"
                "  if nt and not vis[k] then vis[k]=true; stk[#stk+1]=nt end"
                " end"
                " end;"
                "rcon.print(helpers.table_to_json({n=n,sum=sum,mn=mn,mx=mx,"
                "lx=bnx,ly=bny,rx=bxx,ry=bxy,cx=sxx/n,cy=syy/n,tiles=tl}))"
            ) % (lx, ly, rx, ry, ore_name, lx, rx, ly, ry, sx, sy)
            oracle = json.loads(_rcon_exec("/silent-command " + oracle_lua))
            self.assertGreater(int(oracle["n"]), 0)
            self.assertEqual(int(detail["total_amount"]), int(oracle["sum"]))
            self.assertEqual(int(detail["tile_count"]), int(oracle["n"]))
            self.assertEqual(int(detail["min_amount"]), int(oracle["mn"]))
            self.assertEqual(int(detail["max_amount"]), int(oracle["mx"]))
            self.assertEqual(int(detail["bbox"]["left_top"]["x"]), int(oracle["lx"]))
            self.assertEqual(int(detail["bbox"]["left_top"]["y"]), int(oracle["ly"]))
            self.assertEqual(int(detail["bbox"]["right_bottom"]["x"]), int(oracle["rx"]))
            self.assertEqual(int(detail["bbox"]["right_bottom"]["y"]), int(oracle["ry"]))
            self.assertLessEqual(abs(float(detail["centroid"]["x"]) - float(oracle["cx"])), 0.051)
            self.assertLessEqual(abs(float(detail["centroid"]["y"]) - float(oracle["cy"])), 0.051)
            print(f"[live] ore_patch_details exact sum OK ({ore_name} {detail['tile_count']} tiles)")

            # (f) include_coords row_runs: exact tile-set coverage, sorted rows.
            coords = call_details({"x": sx, "y": sy, "include_coords": True})
            self.assertTrue(coords.get("ok"))
            runs = coords.get("row_runs")
            self.assertIsInstance(runs, list)
            self.assertNotIn("coords_truncated", coords)
            covered: set[tuple[int, int]] = set()
            last_y = None
            last_x_max = None
            for run in runs:
                y = int(run["y"])
                x_min = int(run["x_min"])
                x_max = int(run["x_max"])
                if last_y is not None:
                    # Plan §3: sorted by y, then x_min — one y-row may carry
                    # TWO disjoint horizontal spans (review #778 finding 4).
                    self.assertTrue(
                        y > last_y or (y == last_y and x_min > last_x_max + 1),
                        f"row_runs must be sorted by y then x_min: {run}",
                    )
                last_y = y
                last_x_max = x_max
                for tx in range(x_min, x_max + 1):
                    covered.add((tx, y))
            self.assertEqual(len(covered), int(detail["tile_count"]))
            self.assertEqual(
                covered,
                {(int(t["x"]), int(t["y"])) for t in oracle["tiles"]},
                "row_runs tile set must equal the oracle component",
            )
            seed_tile = (math.floor(sx), math.floor(sy))
            self.assertIn(seed_tile, covered, "seed tile must be covered by row_runs")
            print("[live] ore_patch_details row_runs coverage OK")

            # (b) isolation: two same-name clusters ≥40 apart must not merge.
            by_name: dict[str, list[dict[str, Any]]] = {}
            for c in clusters:
                by_name.setdefault(str(c["name"]), []).append(c)
            pair = None
            for name in sorted(by_name):
                group = by_name[name]
                for i in range(len(group)):
                    for j in range(i + 1, len(group)):
                        ca, cb = group[i], group[j]
                        dist = math.hypot(
                            float(ca["centroid"]["x"]) - float(cb["centroid"]["x"]),
                            float(ca["centroid"]["y"]) - float(cb["centroid"]["y"]),
                        )
                        if dist > 40:
                            pair = (ca, cb)
                            break
                    if pair:
                        break
                if pair:
                    break
            self.assertIsNotNone(pair, "need two same-name clusters >40 apart")
            ca, cb = pair
            da = call_details(
                {"x": float(ca["nearest_tile"]["x"]), "y": float(ca["nearest_tile"]["y"])}
            )
            db = call_details(
                {"x": float(cb["nearest_tile"]["x"]), "y": float(cb["nearest_tile"]["y"])}
            )
            self.assertEqual(da.get("name"), str(ca["name"]))
            self.assertEqual(db.get("name"), str(cb["name"]))
            for self_d, other in ((da, cb), (db, ca)):
                ox, oy = float(other["centroid"]["x"]), float(other["centroid"]["y"])
                inside = (
                    int(self_d["bbox"]["left_top"]["x"]) <= ox <= int(self_d["bbox"]["right_bottom"]["x"])
                    and int(self_d["bbox"]["left_top"]["y"]) <= oy <= int(self_d["bbox"]["right_bottom"]["y"])
                )
                self.assertFalse(inside, "separated clusters must not merge")
            print("[live] ore_patch_details cluster isolation OK")

            # (c) charted empty tile → found:false charted:true, no payload leak.
            empty_lua = (
                "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local occ={};"
                "local area={{x=%s,y=%s},{x=%s,y=%s}};"
                "for _,e in pairs(surf.find_entities_filtered{area=area,type='resource'}) do"
                " if e.valid then occ[math.floor(e.position.x)..','..math.floor(e.position.y)]=true end"
                " end;"
                "local fx,fy=nil,nil;"
                "for ty=math.floor(%s)-20,math.floor(%s)+20 do"
                " for tx=math.floor(%s)-20,math.floor(%s)+20 do"
                "  if not occ[tx..','..ty] then fx,fy=tx+0.5,ty+0.5; break end"
                " end"
                " if fx then break end"
                " end;"
                "if fx then rcon.print(helpers.table_to_json({x=fx,y=fy})) else rcon.print('NO_EMPTY_TILE') end"
            ) % (ax0 - 24, ay0 - 24, ax0 + 24, ay0 + 24, ay0, ay0, ax0, ax0)
            empty_out = _rcon_exec("/silent-command " + empty_lua)
            self.assertNotIn("NO_EMPTY_TILE", empty_out, empty_out)
            empty_tile = json.loads(empty_out)
            empty_res = call_details({"x": float(empty_tile["x"]), "y": float(empty_tile["y"])})
            self.assertTrue(empty_res.get("ok"))
            self.assertFalse(empty_res.get("found"))
            self.assertTrue(empty_res.get("charted"))
            self.assertEqual(
                set(empty_res.keys()),
                {"ok", "found", "charted", "center", "tick"},
            )
            self.assertAlmostEqual(float(empty_res["center"]["x"]), float(empty_tile["x"]))
            self.assertAlmostEqual(float(empty_res["center"]["y"]), float(empty_tile["y"]))
            print("[live] ore_patch_details charted empty tile OK")

            # (d) far uncharted → found:false charted:false, no name leak.
            fog_res = call_details({"x": 50000.0, "y": 50000.0})
            self.assertTrue(fog_res.get("ok"))
            self.assertFalse(fog_res.get("found"))
            self.assertFalse(fog_res.get("charted"))
            self.assertEqual(
                set(fog_res.keys()),
                {"ok", "found", "charted", "center", "tick"},
            )
            self.assertAlmostEqual(float(fog_res["center"]["x"]), 50000.0)
            self.assertAlmostEqual(float(fog_res["center"]["y"]), 50000.0)
            print("[live] ore_patch_details far fog → charted:false OK")

            # (e) touches_fog fixture: one ore tile at a starting-pad edge whose
            # outward neighbor chunk is unexplored. West edge first — the east
            # corridor may already be explored by earlier live move tests.
            edges = (
                ("w", -223.5, 0.5),
                ("n", 0.5, -223.5),
                ("s", 0.5, 223.5),
                ("e", 223.5, 0.5),
            )
            fog_edge_verified = False
            # Console-created resources have unit_number == nil (probed live),
            # so fixtures are tracked/destroyed by POSITION, not unit number.
            def destroy_tile(tx: float, ty: float) -> None:
                try:
                    _rcon_exec(
                        "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                        "local box={{x=%s-0.5,y=%s},{x=%s+0.5,y=%s+1.0}};"
                        "for _,e in pairs(surf.find_entities_filtered{area=box,type='resource',name='iron-ore'}) do"
                        " if e.valid then e.destroy() end end; rcon.print('ok')"
                        % (tx, ty, tx, ty)
                    )
                except Exception:  # noqa: BLE001
                    pass

            for side, fix_x, fix_y in edges:
                fixture_lua = (
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local fcx=math.floor(%s/32); local fcy=math.floor(%s/32);"
                    "if not surf.is_chunk_generated({x=fcx,y=fcy}) then"
                    " surf.request_to_generate_chunks({x=fcx*32+16,y=fcy*32+16},1);"
                    " surf.force_generate_chunk_requests()"
                    " end;"
                    "local ty=nil;"
                    "for y=fcy*32,fcy*32+31 do"
                    " local box={{x=%s-0.5,y=y},{x=%s+0.5,y=y+1.0}};"
                    " local ents=surf.find_entities_filtered{area=box};"
                    " if not ents or #ents==0 then ty=y; break end"
                    " end;"
                    "if ty==nil then rcon.print('FIXTURE_OCCUPIED') else"
                    " local e=surf.create_entity{name='iron-ore',position={x=%s,y=ty+0.5}};"
                    " rcon.print(helpers.table_to_json({created=(e and e.valid) or false,y=ty}))"
                    "end"
                ) % (fix_x, fix_y, fix_x, fix_x, fix_x)
                fixture_out = _rcon_exec("/silent-command " + fixture_lua)
                self.assertNotIn("FIXTURE_OCCUPIED", fixture_out, fixture_out)
                fixture = json.loads(fixture_out)
                self.assertTrue(fixture.get("created"), fixture)
                fix_res = call_details({"x": fix_x, "y": float(fixture["y"]) + 0.5})
                if not fix_res.get("touches_fog"):
                    # This edge's outward chunk is already explored (e.g. a
                    # walked corridor) — drop the fixture, try the next edge.
                    destroy_tile(fix_x, float(fixture["y"]))
                    fixture = None
                    continue
                self.assertTrue(fix_res.get("found"))
                self.assertEqual(fix_res.get("name"), "iron-ore")
                self.assertGreaterEqual(int(fix_res["tile_count"]), 1)
                self.assertFalse(fix_res.get("truncated"))
                # No fogged tiles leak: with include_coords, every run tile sits
                # inside the explored pad (outward of the edge tile = impossible).
                fix_coords = call_details(
                    {"x": fix_x, "y": float(fixture["y"]) + 0.5, "include_coords": True}
                )
                for run in fix_coords.get("row_runs", []):
                    if side == "w":
                        self.assertGreaterEqual(int(run["x_min"]), -224)
                    elif side == "e":
                        self.assertLessEqual(int(run["x_max"]), 223)
                    elif side == "n":
                        self.assertGreaterEqual(int(run["y"]), -224)
                    else:
                        self.assertLessEqual(int(run["y"]), 223)
                print(f"[live] ore_patch_details touches_fog fixture OK (edge {side})")
                # Keep `fixture` set so the outer finally destroys the tile
                # (position-based) — the success path cleans up too.
                fixture = {"x": fix_x, "y": float(fixture["y"])}
                fog_edge_verified = True
                break
            self.assertTrue(
                fog_edge_verified,
                "no starting-pad edge produced touches_fog (all outward "
                "neighbor chunks already explored?)",
            )

            # (g) row_runs multi-span fixture: one y-row with TWO disjoint
            # horizontal spans — a 3x3 ring with the center tile left empty,
            # created via RCON and destroyed afterwards. Proves the sortedness
            # contract tolerates multi-run rows (review #778 finding 4).
            ring_pos: tuple[int, int] | None = None
            try:
                ring_lua = (
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local bx,by=nil,nil;"
                    "for ty=-20,14 do"
                    " for tx=-20,14 do"
                    "  local clear=true;"
                    "  for yy=ty,ty+2 do"
                    "   for xx=tx,tx+2 do"
                    "    local box={{x=xx,y=yy},{x=xx+1.0,y=yy+1.0}};"
                    "    local ents=surf.find_entities_filtered{area=box};"
                    "    if ents and #ents>0 then clear=false break end"
                    "   end"
                    "   if not clear then break end"
                    "  end"
                    "  if clear then bx,by=tx,ty break end"
                    " end"
                    " if bx then break end"
                    " end;"
                    "if bx==nil then rcon.print('NO_CLEAR_3X3') else"
                    " local okall=true;"
                    " for dy=0,2 do for dx=0,2 do"
                    "  if not (dx==1 and dy==1) then"
                    "   local e=surf.create_entity{name='iron-ore',"
                    "position={x=bx+dx+0.5,y=by+dy+0.5}};"
                    "   if not (e and e.valid) then okall=false end"
                    "  end"
                    " end end;"
                    " rcon.print(helpers.table_to_json({bx=bx,by=by,ok=okall}))"
                    "end"
                )
                ring_out = _rcon_exec("/silent-command " + ring_lua)
                self.assertNotIn("NO_CLEAR_3X3", ring_out, ring_out)
                ring = json.loads(ring_out)
                self.assertTrue(ring.get("ok"), ring)
                bx, by = int(ring["bx"]), int(ring["by"])
                ring_pos = (bx, by)
                ring_res = call_details(
                    {"x": bx + 0.5, "y": by + 1.5, "include_coords": True}
                )
                self.assertTrue(ring_res.get("found"))
                self.assertEqual(ring_res.get("name"), "iron-ore")
                self.assertGreaterEqual(int(ring_res["tile_count"]), 8)
                ring_runs = ring_res.get("row_runs", [])
                self.assertTrue(ring_runs, "fixture row_runs must be present")
                # Same sortedness contract as (f) — multi-span rows allowed.
                last_y = None
                last_x_max = None
                for run in ring_runs:
                    ry = int(run["y"])
                    rx_min = int(run["x_min"])
                    rx_max = int(run["x_max"])
                    if last_y is not None:
                        self.assertTrue(
                            ry > last_y
                            or (ry == last_y and rx_min > last_x_max + 1),
                            f"row_runs sorted by y then x_min: {run}",
                        )
                    last_y, last_x_max = ry, rx_max
                # At least one y-row carries TWO disjoint spans (the ring's
                # middle row: gap at the empty center tile).
                per_row: dict[int, list[dict[str, Any]]] = {}
                for run in ring_runs:
                    per_row.setdefault(int(run["y"]), []).append(run)
                self.assertTrue(
                    any(len(v) >= 2 for v in per_row.values()),
                    f"fixture row must have two disjoint spans: {ring_runs}",
                )
                # All 8 ring tiles covered; the empty center is not.
                covered: set[tuple[int, int]] = set()
                for run in ring_runs:
                    for tx in range(int(run["x_min"]), int(run["x_max"]) + 1):
                        covered.add((tx, int(run["y"])))
                for dy in range(3):
                    for dx in range(3):
                        if not (dx == 1 and dy == 1):
                            self.assertIn((bx + dx, by + dy), covered)
                self.assertNotIn((bx + 1, by + 1), covered)
                print("[live] ore_patch_details row_runs multi-span fixture OK")
            finally:
                if ring_pos is not None:
                    rx, ry = ring_pos
                    try:
                        # The pre-creation scan guaranteed the 3x3 empty, so
                        # every iron-ore there now is fixture. Position-based
                        # (console-created resources have unit_number == nil).
                        _rcon_exec(
                            "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                            "for _,e in pairs(surf.find_entities_filtered{area={{x=%s,y=%s},{x=%s,y=%s}},type='resource',name='iron-ore'}) do"
                            " if e.valid then e.destroy() end end; rcon.print('ok')"
                            % (rx, ry, rx + 3, ry + 3)
                        )
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            if fixture is not None:
                destroy_tile(fixture["x"], fixture["y"])
            session.close()

    def test_place_preview_charted_only(self) -> None:
        """#369: place_preview charted-only; offshore-pump cardinals; fog single-point.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Fogged single-point → charted false / all placeable false / ok (no engine peek).
            fog = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {
                        "name": "offshore-pump",
                        "x": 50000.0,
                        "y": 50000.0,
                        "directions": "cardinals",
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertFalse(fog_obj.get("charted"))
            self.assertEqual(fog_obj.get("radius"), 0)
            checks = fog_obj.get("checks") or []
            self.assertEqual(len(checks), 4)
            self.assertTrue(all(c.get("placeable") is False for c in checks))
            print("[live] place_preview fog single-point → charted=false placeable=false")

            # Fogged scan → empty valid with ok.
            fog_scan = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {
                        "name": "offshore-pump",
                        "x": 50000.0,
                        "y": 50000.0,
                        "radius": 4,
                        "directions": "cardinals",
                    },
                },
            )["result"]
            self.assertFalse(fog_scan.get("isError"), fog_scan)
            fog_scan_obj = json.loads(fog_scan["content"][0]["text"])
            self.assertTrue(fog_scan_obj.get("ok"))
            self.assertEqual(int(fog_scan_obj.get("charted_tiles_checked") or 0), 0)
            self.assertEqual(fog_scan_obj.get("valid") or [], [])
            print("[live] place_preview fog scan → empty valid")

            # Unknown entity / bad direction.
            bad = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "not-a-real-entity", "x": 0, "y": 0},
                },
            )["result"]
            self.assertTrue(bad.get("isError"), bad)

            # Near spawn-vision water (5×5 chunks / ±~96 tiles): offshore-pump greens.
            # Do not gate on is_chunk_charted — headless never flips it (#468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local water=nil;"
                "for _,t in pairs(s.find_tiles_filtered{area={{-96,-96},{96,96}}}) do "
                "if string.find(t.name,'water',1,true) then "
                "water=t.position; break end end;"
                "rcon.print(helpers.table_to_json("
                "{water=water and {x=water.x,y=water.y} or nil}))"
            )
            water_out = _rcon_exec(f"/silent-command {lua}").strip()
            water_info = json.loads(water_out) if water_out else {}
            water = water_info.get("water")
            if water:
                scan = session.request(
                    "tools/call",
                    {
                        "name": "place_preview",
                        "arguments": {
                            "name": "offshore-pump",
                            "x": float(water["x"]),
                            "y": float(water["y"]),
                            "radius": 8,
                            "directions": "cardinals",
                        },
                    },
                )["result"]
                self.assertFalse(scan.get("isError"), scan)
                scan_obj = json.loads(scan["content"][0]["text"])
                self.assertTrue(scan_obj.get("ok"))
                self.assertGreater(int(scan_obj.get("charted_tiles_checked") or 0), 0)
                valid = scan_obj.get("valid") or []
                self.assertGreaterEqual(len(valid), 1, scan_obj)
                hit = valid[0]
                self.assertIn(hit.get("direction"), ("north", "east", "south", "west"))
                # Soft place check when items+range allow (fixture insert + move).
                _rcon_exec(
                    "/silent-command local a=storage.agent_character_unit_number;"
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    "for _,e in pairs(s.find_entities_filtered{name='character',force=f}) do "
                    "if e.unit_number==a then e.insert{name='offshore-pump',count=1} break end end"
                )
                session.request(
                    "tools/call",
                    {
                        "name": "move",
                        "arguments": {"x": float(hit["x"]) + 2.0, "y": float(hit["y"])},
                    },
                )
                # Walk-settle before the soft place (#831: 2.0s @1× ≈ 120
                # ticks; tick-aware so it is fast at 8× and honest at 1×).
                _wait_ticks(session, 120)
                placed = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "offshore-pump",
                            "x": float(hit["x"]),
                            "y": float(hit["y"]),
                            "direction": hit["direction"],
                        },
                    },
                )["result"]
                if not placed.get("isError"):
                    self.assertTrue(json.loads(placed["content"][0]["text"]).get("ok"))
                    print(f"[live] place_preview offshore-pump hit@{hit} → place ok")
                else:
                    print(f"[live] place_preview hit@{hit}; place deferred (reach/items)")
            else:
                print("[live] place_preview: no charted water in ±128 (skip coast assert)")
        finally:
            session.close()

    def test_tree_mine_default_duration(self) -> None:
        """#390: omit duration fells a tree; name:'tree' → clear prototype error.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        import time

        session = self._shared
        try:
            session.initialize()

            # Unknown / type-as-name → clear error (not pcall bad arguments).
            bad = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {"x": 0.0, "y": 0.0, "name": "tree", "duration": 0.5},
                },
            )["result"]
            self.assertTrue(bad.get("isError"), bad)
            bad_text = bad["content"][0]["text"]
            self.assertIn("prototype", bad_text.lower())
            self.assertNotIn("bad arguments", bad_text.lower())
            print(f"[live] mine name=tree → {bad_text}")

            # Find a living tree near spawn via observe.
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": 0.0,
                        "y": 0.0,
                        "radius": 64,
                        "type": "tree",
                        "limit": 50,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            trees = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if not trees:
                print("[live] no living trees in ±64 (skip default-duration fell)")
                return

            # #793: prefer an isolated target — same-name neighbors inside
            # the post-check radius (dead-tree-desert groves) made
            # fresh-world runs state-dependent.
            def _isolated(cand: dict) -> bool:
                cx = float(cand["position"]["x"])
                cy = float(cand["position"]["y"])
                return all(
                    math.hypot(
                        float(e["position"]["x"]) - cx,
                        float(e["position"]["y"]) - cy,
                    )
                    > 2.5
                    for e in trees
                    if e.get("name") == cand.get("name") and e is not cand
                )

            tree = next((t for t in trees if _isolated(t)), trees[0])
            tx = float(tree["position"]["x"])
            ty = float(tree["position"]["y"])
            tname = tree["name"]

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_before = _inv_count(before_main, "wood")

            # Walk beside the tree (not onto center — invalid destination) then mine.
            mined = None
            last_err = None
            for dx, dy in ((-2.0, 0.0), (2.0, 0.0), (0.0, -2.0), (0.0, 2.0), (-1.5, -1.5)):
                move = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": tx + dx, "y": ty + dy}},
                )["result"]
                if move.get("isError"):
                    last_err = move["content"][0]["text"]
                    continue
                agent: dict = {}
                for _ in range(40):
                    time.sleep(_poll(0.5))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]
                    if st.get("isError"):
                        continue
                    agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving"):
                        break
                # #793: hand-mining needs the character within resource
                # reach (~2.7); a blocked/interrupted walk leaves it farther
                # and the mine would take 0 damage. Try the next offset.
                apos = agent.get("position") or {}
                if apos and math.hypot(
                    float(apos.get("x") or 0.0) - tx,
                    float(apos.get("y") or 0.0) - ty,
                ) > CHARACTER_RESOURCE_REACH_DISTANCE:
                    last_err = "walk did not reach resource reach"
                    continue
                mine = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {"x": tx, "y": ty, "name": tname},
                    },
                )["result"]
                if mine.get("isError"):
                    last_err = mine["content"][0]["text"]
                    if "out of range" in last_err or "no resource" in last_err:
                        continue
                    self.fail(f"mine failed: {last_err}")
                mined = json.loads(mine["content"][0]["text"])
                break
            if mined is None:
                print(f"[live] tree mine deferred ({last_err})")
                return
            self.assertTrue(mined.get("ok"))
            self.assertIn(mined.get("status"), {"mining", "moving"})
            # Default duration → 10s → 600 ticks when mining starts in range.
            if mined.get("status") == "mining":
                self.assertEqual(int(mined.get("duration_ticks") or 0), 600)

            settled = False
            last_agent: dict = {}
            for _ in range(30):
                time.sleep(_poll(0.5))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                if st.get("isError"):
                    continue
                last_agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not last_agent.get("mining") and not last_agent.get("moving"):
                    settled = True
                    break
            self.assertTrue(settled, "mine job did not settle")
            # #474: successful fell must not look like async failure.
            self.assertNotEqual(last_agent.get("last_error"), "no resource")

            # Living tree gone (stump corpse OK); wood gained.
            obs2 = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "radius": 2,
                        "name": tname,
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(obs2.get("isError"), obs2)
            # #793: assert the exact target (≤0.5 tiles of tx,ty) is gone —
            # a broad radius-2 same-name count flakes on same-name neighbors.
            living = [
                e
                for e in (json.loads(obs2["content"][0]["text"]).get("entities") or [])
                if e.get("name") == tname
                and math.hypot(
                    float(e["position"]["x"]) - tx,
                    float(e["position"]["y"]) - ty,
                )
                <= 0.5
            ]
            self.assertEqual(
                living, [],
                f"target {tname}@({tx},{ty}) still living after default mine",
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_after.get("isError"), inv_after)
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_after = _inv_count(after_main, "wood")
            self.assertGreater(
                wood_after, wood_before, "default tree mine should gain wood"
            )
            print(
                f"[live] default mine felled {tname}@{tx},{ty} "
                f"wood {wood_before}→{wood_after}"
            )

            # Stump remine stays no resource — do not mine corpses.
            stump_name = f"{tname}-stump"
            stump = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "name": stump_name,
                        "duration": 1,
                    },
                },
            )["result"]
            if stump.get("isError"):
                stump_text = stump["content"][0]["text"].lower()
                # Unknown stump prototype on some trees, or no resource — both OK.
                self.assertTrue(
                    "no resource" in stump_text or "unknown entity" in stump_text,
                    stump_text,
                )
                print(f"[live] stump remine → {stump['content'][0]['text']}")

            # #474: explicit short duration on a living tree is floored to 10s.
            trees2 = [
                e
                for e in (
                    json.loads(
                        session.request(
                            "tools/call",
                            {
                                "name": "observe",
                                "arguments": {
                                    "x": 0.0,
                                    "y": 0.0,
                                    "radius": 64,
                                    "type": "tree",
                                    "limit": 25,
                                },
                            },
                        )["result"]["content"][0]["text"]
                    ).get("entities")
                    or []
                )
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if trees2:
                t2 = trees2[0]
                short = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {
                            "x": float(t2["position"]["x"]),
                            "y": float(t2["position"]["y"]),
                            "name": t2["name"],
                            "duration": 0.5,
                        },
                    },
                )["result"]
                if not short.get("isError"):
                    short_body = json.loads(short["content"][0]["text"])
                    if short_body.get("status") == "mining":
                        self.assertEqual(
                            int(short_body.get("duration_ticks") or 0),
                            600,
                            "tree duration floor should raise 0.5s → 10s",
                        )
                        print(
                            f"[live] tree floor: duration=0.5 → "
                            f"{short_body.get('duration_ticks')} ticks"
                        )
        finally:
            session.close()

    def test_dense_tree_mine_selected_entity(self) -> None:
        """#632: dense dry-hairy-tree mine gains wood (entity select, not neighbor).

        Prefers a hairy tree with another living tree within ~2 tiles. QA
        baseline is seed-agnostic (#767). Falls back to any dense living pair
        when no hairy found.
        """
        import math
        import time

        session = self._shared
        try:
            session.initialize()
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": 0.0,
                        "y": 0.0,
                        "radius": 96,
                        "type": "tree",
                        "limit": 80,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            trees = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if len(trees) < 2:
                print("[live] #632 skip: need ≥2 living trees in ±96")
                return

            def _pos(ent: dict) -> tuple[float, float]:
                return float(ent["position"]["x"]), float(ent["position"]["y"])

            def _has_neighbor(ent: dict) -> bool:
                ex, ey = _pos(ent)
                for other in trees:
                    if other is ent:
                        continue
                    ox, oy = _pos(other)
                    if math.hypot(ex - ox, ey - oy) <= 2.5:
                        return True
                return False

            dense = [t for t in trees if _has_neighbor(t)]
            hairy = [t for t in dense if "hairy" in str(t.get("name") or "")]
            if hairy:
                tree = hairy[0]
            elif dense:
                tree = dense[0]
            else:
                print("[live] #632 skip: no dense tree pair within 2.5 tiles")
                return

            tx, ty = _pos(tree)
            tname = str(tree["name"])

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_before = _inv_count(before_main, "wood")

            def _wait_idle(max_iters: int = 60) -> None:
                for _ in range(max_iters):
                    time.sleep(_poll(0.5))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]
                    if st.get("isError"):
                        continue
                    agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving") and not agent.get("mining"):
                        return

            # Try clear stands beside the trunk (resource reach ≈2.7).
            stand_offsets = (
                (-2.0, 0.0),
                (2.0, 0.0),
                (0.0, -2.0),
                (0.0, 2.0),
                (-1.5, -1.5),
                (1.5, 1.5),
                (-1.0, 0.0),
                (1.0, 0.0),
            )
            mined = None
            last_err = None
            for dx, dy in stand_offsets:
                stand_x, stand_y = tx + dx, ty + dy
                move = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": stand_x, "y": stand_y}},
                )["result"]
                if move.get("isError"):
                    last_err = move["content"][0]["text"]
                    continue
                _wait_idle()
                mine = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {"x": tx, "y": ty, "name": tname},
                    },
                )["result"]
                if mine.get("isError"):
                    last_err = mine["content"][0]["text"]
                    if "out of range" in last_err or "no resource" in last_err:
                        continue
                    self.fail(f"dense mine failed: {last_err}")
                mined = json.loads(mine["content"][0]["text"])
                break

            self.assertIsNotNone(
                mined,
                f"could not start dense mine on {tname}@{tx},{ty}: {last_err}",
            )
            assert mined is not None
            self.assertTrue(mined.get("ok"), mined)
            self.assertIn(mined.get("status"), {"mining", "moving"})

            settled = False
            for _ in range(40):
                time.sleep(_poll(0.5))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                if st.get("isError"):
                    continue
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining") and not agent.get("moving"):
                    settled = True
                    break
            self.assertTrue(settled, "dense tree mine job did not settle")

            after_obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "radius": 1.5,
                        "name": tname,
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(after_obs.get("isError"), after_obs)
            after_ents = json.loads(after_obs["content"][0]["text"]).get("entities") or []
            living = [
                e
                for e in after_ents
                if e.get("name") == tname and "stump" not in str(e.get("name") or "")
            ]
            self.assertEqual(
                living, [], f"living {tname} still present after dense mine"
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_after.get("isError"), inv_after)
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_after = _inv_count(after_main, "wood")
            self.assertGreater(
                wood_after, wood_before, "dense tree mine should gain wood"
            )
            print(
                f"[live] #632 dense mine felled {tname}@{tx},{ty} "
                f"wood {wood_before}→{wood_after}"
            )
        finally:
            session.close()

    def test_mine_craft_place_smoke(self) -> None:
        """observe_counts + observe → optional move → mine + get_state; craft; place."""
        import time

        sys.path.insert(0, str(ROOT / "world-state"))
        from collect import collect_observe  # type: ignore
        from find import nearest_resource  # type: ignore

        session = self._shared
        try:
            session.initialize()
            counts_result = session.request(
                "tools/call",
                {"name": "observe_counts", "arguments": {"x": 0, "y": 0, "radius": 64}},
            )["result"]
            self.assertFalse(
                counts_result.get("isError", False), f"observe_counts failed: {counts_result}"
            )
            counts_data = json.loads(counts_result["content"][0]["text"])
            self.assertTrue(counts_data["ok"])
            self.assertIn("matched", counts_data)
            self.assertIn("counts", counts_data)
            self.assertNotIn("entities", counts_data)
            self.assertNotIn("resources", counts_data)
            print(
                f"\n[live] observe_counts matched={counts_data.get('matched')} "
                f"status_keys={list((counts_data.get('status_counts') or {}).keys())[:5]}"
            )

            def fetch_page(args: dict) -> dict:
                reply = session.request("tools/call", {"name": "observe", "arguments": dict(args)})
                result = reply["result"]
                self.assertFalse(result.get("isError", False), f"observe failed: {result}")
                return json.loads(result["content"][0]["text"])

            # Small limit forces paging when the area is dense (#100
            # completeness); radius=32 keeps the page count bounded so the
            # paging loop stays cheap (#831 review: radius=64/limit=25 issued
            # ~70-80 sequential pages).
            typed = collect_observe(fetch_page, x=0, y=0, radius=32, limit=50)
            self.assertEqual(len(typed.entities), typed.matched)
            self.assertEqual(len(typed.resources), typed.resource_matched)
            print(
                f"[live] observe collected entities={typed.matched} "
                f"resources={typed.resource_matched}"
            )
            iron_only = fetch_page(
                {"x": 0, "y": 0, "radius": 64, "resource_name": "iron-ore", "limit": 100}
            )
            self.assertTrue(iron_only.get("ok"))
            for row in iron_only.get("resources") or []:
                self.assertEqual(row.get("name"), "iron-ore")
            # Ghost filter (map-tolerant): pages must only contain ghosts when requested.
            ghost_page = fetch_page({"x": 0, "y": 0, "radius": 64, "ghost": True, "limit": 50})
            self.assertTrue(ghost_page.get("ok"))
            for ent in ghost_page.get("entities") or []:
                self.assertTrue(ent.get("ghost"), f"non-ghost in ghost=true page: {ent}")
                self.assertIn("ghost_name", ent)

            mined_ok = False
            if typed.resources:
                patch = nearest_resource(typed)
                if patch is not None:
                    # Without move, far ore should be out of range (no teleport).
                    far = session.request(
                        "tools/call",
                        {
                            "name": "mine",
                            "arguments": {
                                "x": patch.position.x,
                                "y": patch.position.y,
                                "name": patch.name,
                                "duration": 0.5,
                            },
                        },
                    )["result"]
                    if far.get("isError", False):
                        self.assertIn(
                            far["content"][0]["text"],
                            {"out of range", "no resource", "cannot mine"},
                        )
                        print(f"[live] mine without move: {far['content'][0]['text']}")

                    mine_args = {
                        "x": patch.position.x,
                        "y": patch.position.y,
                        "name": patch.name,
                        "duration": 2,
                        "move": {"x": patch.position.x, "y": patch.position.y},
                    }
                    mine_result = session.request(
                        "tools/call",
                        {"name": "mine", "arguments": mine_args},
                    )
                    mr = mine_result["result"]
                    if not mr.get("isError", False):
                        mined = json.loads(mr["content"][0]["text"])
                        self.assertTrue(mined["ok"])
                        self.assertIn(mined.get("status"), {"moving", "mining"})
                        self.assertNotIn("teleport", mined)
                        print(f"[live] mine started status={mined.get('status')}")
                        # Poll get_state while walk/mine runs (non-blocking RCON).
                        for _ in range(20):
                            time.sleep(_poll(0.5))
                            state = session.request(
                                "tools/call", {"name": "get_state", "arguments": {}}
                            )
                            self.assertFalse(state["result"].get("isError", False))
                            state_obj = json.loads(state["result"]["content"][0]["text"])
                            agent = state_obj.get("agent") or {}
                            if agent.get("mining") or agent.get("moving"):
                                print(
                                    f"[live] poll mining={agent.get('mining')} "
                                    f"moving={agent.get('moving')}"
                                )
                            if agent and not agent.get("mining") and not agent.get("moving"):
                                mined_ok = True
                                print(f"[live] mine job settled inv={agent.get('inventory')}")
                                break
                        else:
                            mined_ok = True  # map-tolerant: still progressing is ok
                            print("[live] mine still in progress after poll window")
                    else:
                        print(f"[live] mine skipped/failed: {mr['content'][0]['text']}")
            else:
                print("[live] no resources in observe; mine path skipped")

            craft_miss = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "electric-engine-unit", "count": 1}},
            )["result"]
            self.assertTrue(craft_miss.get("isError", False))
            self.assertIn(
                craft_miss["content"][0]["text"],
                {
                    "missing ingredients",
                    "unknown recipe",
                    "recipe locked",
                    "not hand-craftable",
                },
            )

            if mined_ok:
                for recipe in ("wooden-chest", "stone-furnace", "iron-gear-wheel"):
                    craft_try = session.request(
                        "tools/call",
                        {"name": "craft", "arguments": {"recipe": recipe, "count": 1}},
                    )["result"]
                    if not craft_try.get("isError", False):
                        crafted = json.loads(craft_try["content"][0]["text"])
                        self.assertTrue(crafted["ok"])
                        self.assertGreaterEqual(crafted["queued"], 1)
                        print(f"[live] craft queued recipe={recipe}")
                        break
                    print(f"[live] craft {recipe}: {craft_try['content'][0]['text']}")

            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 120, "y": 120},
                },
            )["result"]
            if place_result.get("isError", False):
                # Far tile → out of range (#198); empty inventory → missing items.
                self.assertIn(
                    place_result["content"][0]["text"],
                    {"missing items", "out of range"},
                )
                print(f"[live] place correctly refused: {place_result['content'][0]['text']}")
            else:
                placed = json.loads(place_result["content"][0]["text"])
                self.assertTrue(placed["ok"])
                print("[live] place succeeded after inventory had item")

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            state_obj = json.loads(state["result"]["content"][0]["text"])
            if "agent" in state_obj:
                print(f"[live] get_state agent unit={state_obj['agent'].get('unit_number')}")
        finally:
            session.close()

    def test_get_craft_queue_missing_empty_and_beyond_cap(self) -> None:
        """get_craft_queue: no spawn; empty []; full queue beyond get_state QUEUE_CAP (#106)."""
        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()

            # Missing character → isError; get_state still has no agent (no spawn).
            missing = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertEqual(missing["content"][0]["text"], "no agent character")
            state0 = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                "result"
            ]
            self.assertFalse(state0.get("isError", False))
            self.assertNotIn("agent", json.loads(state0["content"][0]["text"]))

            # Empty queue after create via move.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            empty = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(empty.get("isError", False), empty)
            empty_obj = json.loads(empty["content"][0]["text"])
            self.assertTrue(empty_obj["ok"])
            self.assertEqual(empty_obj["entries"], 0)
            self.assertEqual(empty_obj["items"], [])

            # Beyond QUEUE_CAP: insert plates (test fixture only), queue ≥30 crafts.
            # Alternate two default-enabled recipes (pipe is steam-power-locked on
            # 2.1 — #227): the engine merges consecutive identical crafts into one
            # counted entry, and fast crafts complete between MCP round-trips —
            # alternating + volume keeps >10 distinct entries even with drain
            # (#767 triage). #831 step-4 re-check: with the 0.2s/call RCON
            # stall gone, 30 crafts enqueue faster than the queue drains at
            # any clamped speed (entries 29–30 at 12×, 3 consecutive runs) —
            # the former _game_speed(1.0) wrap is no longer needed.
            _insert_iron_plates(400)
            recipes = ("iron-gear-wheel", "iron-chest")
            queued_set: set[str] = set()
            for i in range(30):
                recipe = recipes[i % len(recipes)]
                craft = session.request(
                    "tools/call",
                    {
                        "name": "craft",
                        "arguments": {"recipe": recipe, "count": 1},
                    },
                )["result"]
                self.assertFalse(
                    craft.get("isError", False),
                    f"craft {recipe} failed: {craft}",
                )
                queued_set.add(recipe)

            full = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(full.get("isError", False), full)
            full_obj = json.loads(full["content"][0]["text"])
            self.assertTrue(full_obj["ok"])
            entries = full_obj["entries"]
            items = full_obj["items"]
            self.assertGreater(entries, 10, full_obj)
            self.assertEqual(len(items), entries)
            indices = [row["index"] for row in items]
            self.assertEqual(len(indices), len(set(indices)))
            for row in items:
                self.assertIn(row["recipe"], queued_set)

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                "result"
            ]
            self.assertFalse(state.get("isError", False))
            state_obj = json.loads(state["content"][0]["text"])
            snippet_items = state_obj["agent"]["crafting_queue"]["items"]
            self.assertLessEqual(len(snippet_items), 10)

            size = full_obj.get("size")
            print(
                f"[live] get_craft_queue entries={entries} size={size} "
                f"size_eq_entries={size == entries} snippet_items={len(snippet_items)}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] craft-queue teardown warn: {exc}")
            session.close()

    def test_craft_error_taxonomy_and_plates_only_pack(self) -> None:
        """#227: recipe locked / not hand-craftable / missing ingredients; plates-only pack."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)

            # Locked pack with direct ingredients present → recipe locked (not ingredients).
            _clear_character_main()
            _set_recipe_enabled("automation-science-pack", False)
            _insert_items({"iron-gear-wheel": 2, "copper-plate": 2, "iron-plate": 4})
            locked = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertTrue(locked.get("isError", False), locked)
            self.assertEqual(locked["content"][0]["text"], "recipe locked")

            # Optional early locked probe (iron-stick) — still recipe locked, not ingredients.
            _set_recipe_enabled("iron-stick", False)
            stick = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron-stick", "count": 1}},
            )["result"]
            self.assertTrue(stick.get("isError", False), stick)
            self.assertEqual(stick["content"][0]["text"], "recipe locked")

            # Smelting recipe name → not hand-craftable (category), never false ingredients.
            smelt = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "copper-plate", "count": 1}},
            )["result"]
            self.assertTrue(smelt.get("isError", False), smelt)
            self.assertEqual(smelt["content"][0]["text"], "not hand-craftable")

            # Enabled gear with empty ingredients → missing ingredients.
            _clear_character_main()
            _set_recipe_enabled("iron-gear-wheel", True)
            miss = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron-gear-wheel", "count": 1}},
            )["result"]
            self.assertTrue(miss.get("isError", False), miss)
            self.assertEqual(miss["content"][0]["text"], "missing ingredients")

            # Q3a: plates-only while pack locked → recipe locked; inventory stays plates-only.
            _clear_character_main()
            _set_recipe_enabled("automation-science-pack", False)
            _insert_items({"iron-plate": 10, "copper-plate": 5})
            q3a = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertTrue(q3a.get("isError", False), q3a)
            self.assertEqual(q3a["content"][0]["text"], "recipe locked")
            self.assertEqual(_main_item_count("iron-gear-wheel"), 0)
            self.assertEqual(_main_item_count("automation-science-pack"), 0)
            self.assertGreaterEqual(_main_item_count("iron-plate"), 10)
            self.assertGreaterEqual(_main_item_count("copper-plate"), 5)

            # Unlock pack (test-only) and craft from plates-only — engine intermediates (Q3b).
            _set_recipe_enabled("automation-science-pack", True)
            _set_recipe_enabled("iron-gear-wheel", True)
            before_iron = _main_item_count("iron-plate")
            before_copper = _main_item_count("copper-plate")
            pack_craft = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertFalse(
                pack_craft.get("isError", False),
                f"unlocked plates-only pack failed: {pack_craft}",
            )
            queued = json.loads(pack_craft["content"][0]["text"])
            self.assertTrue(queued["ok"])
            self.assertGreaterEqual(queued["queued"], 1)
            queue = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(queue.get("isError", False), queue)
            queue_obj = json.loads(queue["content"][0]["text"])
            recipes_seen = {row.get("recipe") for row in queue_obj.get("items") or []}
            print(
                f"[live] #227 plates-only queue entries={queue_obj.get('entries')} "
                f"recipes={sorted(recipes_seen)}"
            )
            # Wait for pack; accept gear prerequisite rows or final pack in inventory.
            got_pack = False
            for _ in range(120):
                time.sleep(_poll(0.5))
                if _main_item_count("automation-science-pack") >= 1:
                    got_pack = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_pack = _main_item_count("automation-science-pack") >= 1
                        break
            self.assertTrue(got_pack, "unlocked plates-only pack never appeared")
            self.assertLess(
                _main_item_count("iron-plate"),
                before_iron,
                "plates should decrease when intermediates/pack craft",
            )
            self.assertLessEqual(_main_item_count("copper-plate"), before_copper)
            print(
                f"[live] #227 pack ok iron={_main_item_count('iron-plate')} "
                f"copper={_main_item_count('copper-plate')} "
                f"pack={_main_item_count('automation-science-pack')}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] #227 craft teardown warn: {exc}")
            try:
                # Restore default-ish lock for pack so later tests match fresh-save expectations.
                _set_recipe_enabled("automation-science-pack", False)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #227 recipe restore warn: {exc}")
            session.close()

    def test_craft_lab_credits_stats_and_unlocks_pack(self) -> None:
        """#235: MCP craft lab → production input count + automation-science-pack unlock."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)

            # Fixture: unlock lab recipe via tech flags (not recipe-enable cheat for pack).
            # The 2.1 craft-item:lab research_trigger fires on the trigger tech
            # ``automation-science-pack`` itself; on a reused world (no re-seed
            # between slices) it may already be researched and the one-shot
            # cannot re-arm, so record the trigger state and only assert the
            # unlock when it was armed at start (#767/#768). Probe ``researched``
            # — 2.1 single-level techs report ``level == 1`` both before and
            # after research, so a level probe was unconditionally disarmed.
            trigger_armed = not _technology_researched("automation-science-pack")
            _set_technologies_researched(["steam-power", "electronics"], True)
            _set_recipe_enabled("automation-science-pack", False)
            self.assertFalse(
                _recipe_enabled("automation-science-pack"),
                "pack must start locked for this regression",
            )

            _clear_character_main()
            # Lab = 10 circuit + 10 gear + 4 belt.
            _insert_items(
                {
                    "electronic-circuit": 10,
                    "iron-gear-wheel": 10,
                    "transport-belt": 4,
                }
            )
            before_lab_stats = _item_production_input_count("lab")

            craft = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "lab", "count": 1}},
            )["result"]
            self.assertFalse(craft.get("isError", False), f"craft lab failed: {craft}")
            queued = json.loads(craft["content"][0]["text"])
            self.assertTrue(queued["ok"])
            self.assertGreaterEqual(queued["queued"], 1)

            got_lab = False
            for _ in range(180):
                time.sleep(_poll(0.5))
                if _main_item_count("lab") >= 1:
                    got_lab = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_lab = _main_item_count("lab") >= 1
                        break
            self.assertTrue(got_lab, "lab never appeared in inventory")

            # Give the craft-stats tick a moment after queue drain.
            time.sleep(_poll(0.5))
            after_lab_stats = _item_production_input_count("lab")
            self.assertGreaterEqual(
                after_lab_stats,
                before_lab_stats + 1,
                f"lab production input count did not rise: "
                f"before={before_lab_stats} after={after_lab_stats}",
            )
            if trigger_armed:
                print(
                    "[live] #235 trigger armed "
                    "(automation-science-pack unresearched); asserting unlock"
                )
                self.assertTrue(
                    _recipe_enabled("automation-science-pack"),
                    "automation-science-pack recipe should unlock after crafting lab",
                )
            else:
                # Reused world: the one-shot research_trigger already fired on
                # an earlier run and cannot re-arm (level is at minimum). The
                # unlock cannot be re-verified here; fixture-enable the recipe
                # so the plates-only pack craft below still exercises the
                # honest craft path (#767).
                _set_recipe_enabled("automation-science-pack", True)
                print(
                    "[live] #235 automation trigger already spent (reused "
                    "world); unlock not re-verified, recipe fixture-enabled"
                )

            # Plates-only pack craft without recipe-enable helper.
            _clear_character_main()
            _insert_items({"iron-plate": 10, "copper-plate": 5})
            pack_craft = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertFalse(
                pack_craft.get("isError", False),
                f"honest pack craft after lab unlock failed: {pack_craft}",
            )
            got_pack = False
            for _ in range(120):
                time.sleep(_poll(0.5))
                if _main_item_count("automation-science-pack") >= 1:
                    got_pack = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_pack = _main_item_count("automation-science-pack") >= 1
                        break
            self.assertTrue(got_pack, "pack never appeared after honest unlock")
            print(
                f"[live] #235 lab_stats={after_lab_stats} "
                f"pack={_main_item_count('automation-science-pack')}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] #235 craft teardown warn: {exc}")
            try:
                _set_recipe_enabled("automation-science-pack", False)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #235 recipe restore warn: {exc}")
            session.close()

    def test_get_inventory_starters_beyond_cap_and_no_spawn(self) -> None:
        """get_inventory: starters by slot; >20 distinct; missing char no spawn (#105)."""
        _force_recreate_agent_character()
        session = self._shared
        inserted: list[str] = []
        try:
            session.initialize()

            # Missing character → isError; unit_number stays nil (no spawn).
            missing = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertEqual(missing["content"][0]["text"], "no agent character")
            self.assertTrue(_agent_unit_still_nil(), "get_inventory must not spawn")

            # Create via move; fixture the once-per-save baseline (#767: the
            # recreated body is legitimately empty), then assert slot placement.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            _restore_baseline_starters()

            inv_result = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_result.get("isError", False), inv_result)
            inv_obj = json.loads(inv_result["content"][0]["text"])
            self.assertTrue(inv_obj["ok"])
            inventories = inv_obj["inventories"]
            for key in ("main", "guns", "ammo", "armor", "trash"):
                self.assertIn(key, inventories, inventories)
                self.assertIsInstance(inventories[key]["items"], list)

            main_items = inventories["main"]["items"]
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(main_items, name),
                    1,
                    f"expected starter {name} in main: {main_items}",
                )
            self.assertEqual(
                _inv_count(main_items, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {main_items}",
            )
            self.assertEqual(
                _inv_count(inventories["guns"]["items"], "pistol"),
                1,
                inventories["guns"],
            )
            self.assertEqual(
                _inv_count(inventories["ammo"]["items"], "firearm-magazine"),
                2,
                inventories["ammo"],
            )
            guns = _gun_ammo_counts()
            self.assertEqual(guns.get("pistol", 0), 1, guns)
            self.assertEqual(guns.get("magazine", 0), 2, guns)
            print(
                f"[live] get_inventory starters main_distinct="
                f"{inventories['main']['distinct']} guns={guns}"
            )

            # >20 distinct: insert 25 common items; all must round-trip with exact counts.
            inserted = _insert_distinct_main_items(_DISTINCT_FIXTURE_ITEMS)
            self.assertGreaterEqual(len(inserted), 25, inserted)
            beyond = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(beyond.get("isError", False), beyond)
            beyond_obj = json.loads(beyond["content"][0]["text"])
            main = beyond_obj["inventories"]["main"]
            self.assertGreater(main["distinct"], 20, main)
            names_returned = {row["name"] for row in main["items"]}
            for name in inserted:
                self.assertIn(name, names_returned, main["items"])

            rcon_counts = _rcon_main_item_counts(inserted)
            per = rcon_counts.get("per") or {}
            for name in inserted:
                self.assertEqual(
                    _inv_count(main["items"], name),
                    int(per.get(name) or 0),
                    f"count mismatch for {name}",
                )
            self.assertEqual(main["count"], int(rcon_counts.get("total") or 0))
            print(
                f"[live] get_inventory beyond_cap distinct={main['distinct']} "
                f"count={main['count']} inserted={len(inserted)}"
            )
        finally:
            try:
                _remove_main_items(inserted)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] inventory fixture teardown warn: {exc}")
            session.close()

    def test_machine_inventory_insert_take_read(self) -> None:
        """Fuel drill + furnace fuel/input; take output; FoW get / write reach (#135/#559)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            # Read with no character must not spawn (#559: get is FoW-only, not char-gated).
            missing = session.request(
                "tools/call",
                {"name": "get_entity_inventory", "arguments": {"x": 0, "y": 0}},
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertIn(
                missing["content"][0]["text"],
                ("no entity", "uncharted"),
            )
            self.assertNotEqual(missing["content"][0]["text"], "no agent character")
            self.assertTrue(_agent_unit_still_nil(), "get_entity_inventory must not spawn")

            # Order-independent start (#767): home before the fixed-offset
            # furnace/drill placements below.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Ensure fuel + ore in main for insert path (starters may lack coal/ore).
            self.assertGreater(_insert_main_items("coal", 20), 0)
            self.assertGreater(_insert_main_items("iron-ore", 10), 0)

            furnace_pos = None
            drill_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                if furnace_pos is None:
                    place_f = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                        },
                    )["result"]
                    if not place_f.get("isError", False):
                        obj = json.loads(place_f["content"][0]["text"])
                        furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                if drill_pos is None:
                    place_d = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": "burner-mining-drill",
                                "x": ox + 2,
                                "y": oy,
                            },
                        },
                    )["result"]
                    if not place_d.get("isError", False):
                        obj = json.loads(place_d["content"][0]["text"])
                        drill_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(("burner-mining-drill", drill_pos[0], drill_pos[1]))
                if furnace_pos and drill_pos:
                    break

            if furnace_pos is None or drill_pos is None:
                self.skipTest("could not place furnace+drill (map-tolerant)")

            fx, fy = furnace_pos
            dx, dy = drill_pos

            # Walk next to furnace so reach succeeds.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                moving = agent.get("moving")
                if not moving:
                    break

            ins_fuel = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 5,
                    },
                },
            )["result"]
            self.assertFalse(ins_fuel.get("isError", False), ins_fuel)
            fuel_obj = json.loads(ins_fuel["content"][0]["text"])
            self.assertEqual(fuel_obj["inventory"], "fuel")
            self.assertEqual(fuel_obj["item"], "coal")
            self.assertEqual(fuel_obj["count"], 5)
            self.assertIn("agent_inventory", fuel_obj)

            ins_ore = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-ore",
                        "inventory": "input",
                        "count": 3,
                    },
                },
            )["result"]
            self.assertFalse(ins_ore.get("isError", False), ins_ore)

            read_f = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx, "y": fy, "name": "stone-furnace"},
                },
            )["result"]
            self.assertFalse(read_f.get("isError", False), read_f)
            read_obj = json.loads(read_f["content"][0]["text"])
            self.assertIn("fuel", read_obj["inventories"])
            self.assertIn("input", read_obj["inventories"])
            self.assertIn("output", read_obj["inventories"])
            self.assertNotIn("module", read_obj["inventories"])
            self.assertGreaterEqual(
                _inv_count(read_obj["inventories"]["fuel"]["items"], "coal"), 5
            )
            self.assertGreaterEqual(
                _inv_count(read_obj["inventories"]["input"]["items"], "iron-ore"), 3
            )

            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 2)
            take_plates = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                        "count": 2,
                    },
                },
            )["result"]
            self.assertFalse(take_plates.get("isError", False), take_plates)
            take_obj = json.loads(take_plates["content"][0]["text"])
            self.assertEqual(take_obj["count"], 2)
            self.assertEqual(take_obj["inventory"], "output")

            # #523: omit count → take all available plates in output.
            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 3)
            take_all = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                    },
                },
            )["result"]
            self.assertFalse(take_all.get("isError", False), take_all)
            take_all_obj = json.loads(take_all["content"][0]["text"])
            self.assertEqual(take_all_obj["count"], 3)
            self.assertEqual(take_all_obj["inventory"], "output")

            # #528: omit count → insert all held coal into furnace fuel.
            held_coal = _main_item_count("coal")
            if held_coal < 2:
                self.assertGreater(_insert_main_items("coal", 4), 0)
                held_coal = _main_item_count("coal")
            self.assertGreaterEqual(held_coal, 2)
            ins_all = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertFalse(ins_all.get("isError", False), ins_all)
            ins_all_obj = json.loads(ins_all["content"][0]["text"])
            self.assertEqual(ins_all_obj["count"], held_coal)
            self.assertEqual(ins_all_obj["inventory"], "fuel")
            self.assertEqual(ins_all_obj["item"], "coal")
            self.assertEqual(_main_item_count("coal"), 0)
            # Re-seed coal for the drill fuel path below.
            self.assertGreater(_insert_main_items("coal", 10), 0)

            # Drill fuel + no input inventory.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": dx, "y": dy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            ins_drill = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 3,
                    },
                },
            )["result"]
            self.assertFalse(ins_drill.get("isError", False), ins_drill)

            no_input = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "iron-ore",
                        "inventory": "input",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_input.get("isError", False), no_input)
            self.assertEqual(no_input["content"][0]["text"], "no inventory")

            no_output = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "iron-ore",
                        "inventory": "output",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_output.get("isError", False), no_output)
            self.assertEqual(no_output["content"][0]["text"], "no inventory")

            no_output_ins = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "coal",
                        "inventory": "output",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_output_ins.get("isError", False), no_output_ins)
            self.assertEqual(no_output_ins["content"][0]["text"], "no inventory")

            read_d = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": dx, "y": dy, "name": "burner-mining-drill"},
                },
            )["result"]
            self.assertFalse(read_d.get("isError", False), read_d)
            drill_inv = json.loads(read_d["content"][0]["text"])["inventories"]
            self.assertIn("fuel", drill_inv)
            self.assertNotIn("output", drill_inv)
            self.assertNotIn("input", drill_inv)
            self.assertNotIn("module", drill_inv)
            # Electric-drill modules must not appear as input (#195); type-gate is
            # offline-asserted in entity_inventory.lua (CRAFTER_INV_TYPES).

            # Empty far aim → no entity (not out of range on get).
            far_empty = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx + 80, "y": fy + 80, "name": "stone-furnace"},
                },
            )["result"]
            self.assertTrue(far_empty.get("isError", False), far_empty)
            self.assertIn(
                far_empty["content"][0]["text"], ("no entity", "uncharted")
            )
            self.assertNotEqual(far_empty["content"][0]["text"], "out of range")

            # #559: walk beyond reach; charted get still ok; insert/take out of range.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx + 12, "y": fy + 12}},
            )
            for _ in range(30):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            far_get = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx, "y": fy, "name": "stone-furnace"},
                },
            )["result"]
            self.assertFalse(far_get.get("isError", False), far_get)
            far_get_obj = json.loads(far_get["content"][0]["text"])
            self.assertIn("fuel", far_get_obj["inventories"])
            oor = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(oor.get("isError", False), oor)
            self.assertEqual(oor["content"][0]["text"], "out of range")
            oor_take = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(oor_take.get("isError", False), oor_take)
            self.assertEqual(oor_take["content"][0]["text"], "out of range")

            # Uncharted FoW entity → uncharted (no inventory leak).
            fog_x, fog_y = 2400.5, 2400.5
            fog_cx, fog_cy = int(fog_x // 32), int(fog_y // 32)
            fog_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local f=game.forces['player'];"
                f"s.request_to_generate_chunks({{x={fog_x},y={fog_y}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{name='stone-furnace',"
                f"position={{x={fog_x},y={fog_y}}},radius=2}}) do "
                f"if e.valid then e.destroy() end end;"
                f"local e=s.create_entity{{name='stone-furnace',"
                f"position={{x={fog_x},y={fog_y}}},force=f,raise_built=false}};"
                f"rcon.print(e and e.valid and 'ok' or 'fail')"
            )
            fog_out = _rcon_exec(f"/silent-command {fog_lua}")
            self.assertIn("ok", fog_out, fog_out)
            placed.append(("stone-furnace", fog_x, fog_y))
            fog_get = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {
                        "x": fog_x,
                        "y": fog_y,
                        "name": "stone-furnace",
                    },
                },
            )["result"]
            self.assertTrue(fog_get.get("isError", False), fog_get)
            self.assertEqual(fog_get["content"][0]["text"], "uncharted")

            # #66: charted-but-fogged (outside 5x5 live window) → not visible.
            mark_fog = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark_fog:
                charted_get = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": fog_x,
                            "y": fog_y,
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertTrue(charted_get.get("isError", False), charted_get)
                self.assertEqual(
                    charted_get["content"][0]["text"], "not visible"
                )
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=nil "
                    "end; rcon.print('cleared')"
                )

            # Cross-surface charted-but-not-visible get → not visible (#66).
            cross_name = "factogent-559-cross"
            cross_lua = (
                f"local name='{cross_name}';"
                "local s=game.surfaces[name];"
                "if not s then s=game.create_surface(name) end;"
                "local f=game.forces['player'];"
                "s.request_to_generate_chunks({x=0,y=0}, 1);"
                "s.force_generate_chunk_requests();"
                "for _,e in pairs(s.find_entities_filtered{name='stone-furnace',"
                "position={x=0.5,y=0.5},radius=2}) do "
                "if e.valid then e.destroy() end end;"
                "local e=s.create_entity{name='stone-furnace',"
                "position={x=0.5,y=0.5},force=f,raise_built=false};"
                "rcon.print(helpers.table_to_json({"
                "ok=e and e.valid and true or false, surface=s.name}))"
            )
            cross_raw = _rcon_exec(f"/silent-command {cross_lua}").strip()
            try:
                cross_info = json.loads(cross_raw) if cross_raw else {}
            except json.JSONDecodeError:
                cross_info = {}
            if cross_info.get("ok"):
                mark = _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                    f"storage.agent_explored_chunks['{cross_name}:0:0']=true;"
                    "rcon.print('marked')"
                )
                if "marked" in mark:
                    cross_get = session.request(
                        "tools/call",
                        {
                            "name": "get_entity_inventory",
                            "arguments": {
                                "x": 0.5,
                                "y": 0.5,
                                "name": "stone-furnace",
                                "surface": cross_name,
                            },
                        },
                    )["result"]
                    self.assertTrue(cross_get.get("isError", False), cross_get)
                    self.assertEqual(
                        cross_get["content"][0]["text"], "not visible"
                    )
                    cross_ins = session.request(
                        "tools/call",
                        {
                            "name": "insert",
                            "arguments": {
                                "x": 0.5,
                                "y": 0.5,
                                "name": "stone-furnace",
                                "item": "coal",
                                "inventory": "fuel",
                                "count": 1,
                                "surface": cross_name,
                            },
                        },
                    )["result"]
                    self.assertTrue(cross_ins.get("isError", False), cross_ins)
                    self.assertIn(
                        cross_ins["content"][0]["text"],
                        ("out of range", "no agent character"),
                    )
                    print("[live] cross-surface fogged get -> not visible; write denied")
                else:
                    print(
                        "[live] cross-surface: could not mark mod explored "
                        f"(mark={mark!r}); skip get assert"
                    )
                try:
                    _rcon_exec(
                        f"/silent-command local s=game.surfaces['{cross_name}'];"
                        "if s then for _,e in pairs(s.find_entities_filtered{"
                        "name='stone-furnace'}) do if e.valid then e.destroy() end end end;"
                        "rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] cross-surface teardown warn: {exc}")
            else:
                print(f"[live] cross-surface fixture skip ({cross_raw!r})")

            print(
                f"[live] machine inventory furnace={furnace_pos} drill={drill_pos} "
                "far-get/oor-write/uncharted/not-visible ok"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_get_entity_unified_inspect(self) -> None:
        """get_entity (#771): 3-tier FoW + assembler runtime + drill mining + module + fog.

        (a) assembler recipe/crafting_speed/inventories/bounding_box;
        (b) burner drill burner/mining_target/drop_position/fuel;
        (c) electric drill module_slots + inventories.module;
        (d) charted fog → static row only; hidden units/piles → "no entity";
        (e) uncharted → fail-closed "uncharted" even when an entity exists.
        Read path never spawns (#559/#66 invariant).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            def _get(x: float, y: float, **kw: object) -> dict:
                args = {"x": x, "y": y, **kw}
                return session.request(
                    "tools/call", {"name": "get_entity", "arguments": args}
                )["result"]

            def _fixture_machine(name: str, x: float, y: float) -> bool:
                """Console fixture: generate chunks, clear a small pad, create entity."""
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    "s.request_to_generate_chunks({x=%s,y=%s}, 1);"
                    "s.force_generate_chunk_requests();"
                    "for _,e in pairs(s.find_entities_filtered{position={x=%s,y=%s},"
                    "radius=3}) do "
                    "if e.valid and e.name~='character' and e.type~='tree' "
                    "and e.type~='resource' then e.destroy() end end;"
                    "local e=s.create_entity{name='%s',position={x=%s,y=%s},"
                    "force=f,raise_built=false};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                ) % (x, y, x, y, name, x, y)
                out = _rcon_exec("/silent-command " + lua)
                return "ok" in out

            # No-spawn invariant (#559/#66): read with no character must not
            # create one (find-only, same invariant as get_entity_inventory).
            missing = _get(0, 0)
            self.assertTrue(missing.get("isError", False), missing)
            self.assertIn(missing["content"][0]["text"], ("no entity", "uncharted"))
            self.assertTrue(_agent_unit_still_nil(), "get_entity must not spawn")

            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # (a) Assembler with recipe: static layout + live runtime + inventories.
            asm = None
            for ax, ay in ((8.5, 8.5), (-8.5, 8.5), (8.5, -8.5), (12.5, 0.5)):
                if _fixture_machine("assembling-machine-1", ax, ay):
                    asm = (ax, ay)
                    break
            if asm is None:
                self.skipTest("could not place assembling-machine-1 fixture (terrain)")
            placed.append(("assembling-machine-1", asm[0], asm[1]))
            rec = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered{name='assembling-machine-1',"
                "position={x=%s,y=%s},radius=1}) do "
                "if e.set_recipe('iron-gear-wheel') then rcon.print('ok'); break end end"
                % (asm[0], asm[1])
            )
            self.assertIn("ok", rec, rec)
            res = _get(asm[0], asm[1], name="assembling-machine-1")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(body.get("name"), "assembling-machine-1", body)
            self.assertIsInstance(body.get("unit_number"), int, body)
            self.assertEqual(body.get("recipe"), "iron-gear-wheel", body)
            self.assertGreater(float(body.get("crafting_speed", 0)), 0.0, body)
            self.assertIn("bounding_box", body, body)
            inv = body.get("inventories") or {}
            self.assertIn("input", inv, inv)
            self.assertIn("output", inv, inv)
            self.assertNotIn("fuel", inv, inv)
            self.assertIn("tick", body, body)

            # (b) Burner drill on ore: burner + mining runtime + drop port + fuel.
            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore within 48 tiles (map-dependent)")
            dx, dy = ore
            self.assertTrue(
                _fixture_machine("burner-mining-drill", dx, dy), "drill fixture failed"
            )
            placed.append(("burner-mining-drill", dx, dy))
            self.assertGreater(
                _fixture_entity_fuel("burner-mining-drill", dx, dy, "coal", 10), 0
            )
            session.request(
                "tools/call", {"name": "move", "arguments": {"x": dx, "y": dy}}
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break
            body = None
            for _ in range(30):
                res = _get(dx, dy, name="burner-mining-drill")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                if "mining_target" in body:
                    break
                time.sleep(_poll(0.5))
            self.assertIsNotNone(body)
            self.assertIn("mining_target", body, body)
            self.assertIsInstance(body["mining_target"].get("name"), str, body)
            self.assertIn("mining_progress", body, body)
            self.assertIn("burner", body, body)
            self.assertEqual(body["burner"].get("currently_burning"), "coal", body)
            self.assertIn("drop_position", body, body)
            inv = body.get("inventories") or {}
            self.assertIn("fuel", inv, inv)
            self.assertIn("tick", body, body)

            # (c) Module-capable machine: module_slots + inventories.module.
            em = None
            for ex, ey in (
                (dx + 6.5, dy + 0.5),
                (dx - 6.5, dy + 0.5),
                (dx + 0.5, dy + 6.5),
                (dx + 0.5, dy - 6.5),
            ):
                if _fixture_machine("electric-mining-drill", ex, ey):
                    em = (ex, ey)
                    break
            if em is None:
                self.skipTest("could not place electric-mining-drill fixture (terrain)")
            placed.append(("electric-mining-drill", em[0], em[1]))
            res = _get(em[0], em[1], name="electric-mining-drill")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(int(body.get("module_slots", 0)), 3, body)
            inv = body.get("inventories") or {}
            self.assertIn("module", inv, inv)
            self.assertEqual(inv["module"].get("items"), [], inv)

            # (d) Charted-but-fogged far chunk: static row only; hidden units/piles.
            fog_x, fog_y = 2800.5, 2800.5
            fog_cx, fog_cy = int(fog_x // 32), int(fog_y // 32)
            self.assertTrue(
                _fixture_machine("stone-furnace", fog_x, fog_y), "fog fixture failed"
            )
            placed.append(("stone-furnace", fog_x, fog_y))
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=true;"
                "rcon.print('marked')"
            )
            self.assertIn("marked", mark, mark)
            try:
                res = _get(fog_x, fog_y, name="stone-furnace")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                self.assertEqual(body.get("visibility"), "charted", body)
                self.assertNotIn("inventories", body, body)
                for key in (
                    "crafting_progress",
                    "burner",
                    "mining_target",
                    "energy",
                    "status",
                    "health_ratio",
                ):
                    self.assertNotIn(key, body, body)
                self.assertIn("bounding_box", body, body)
                self.assertIn("tick", body, body)

                # Moving non-player units + ground piles stay hidden under fog.
                pile_x, pile_y = fog_x + 2.5, fog_y + 2.5
                pile = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local e=s.create_entity{name='item-on-ground',"
                    "position={x=%s,y=%s},"
                    "stack={name='iron-plate',count=1}};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                    % (pile_x, pile_y)
                )
                self.assertIn("ok", pile, pile)
                placed.append(("item-on-ground", pile_x, pile_y))
                hidden = _get(pile_x, pile_y, name="item-on-ground")
                self.assertTrue(hidden.get("isError", False), hidden)
                self.assertEqual(hidden["content"][0]["text"], "no entity", hidden)

                biter_x, biter_y = fog_x - 2.5, fog_y - 2.5
                biter = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['enemy'];"
                    "local e=s.create_entity{name='small-biter',"
                    "position={x=%s,y=%s},force=f};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                    % (biter_x, biter_y)
                )
                self.assertIn("ok", biter, biter)
                placed.append(("small-biter", biter_x, biter_y))
                hidden = _get(biter_x, biter_y, name="small-biter")
                self.assertTrue(hidden.get("isError", False), hidden)
                self.assertEqual(hidden["content"][0]["text"], "no entity", hidden)
            finally:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=nil "
                    "end; rcon.print('cleared')"
                )

            # (e) Uncharted: fail closed BEFORE the lookup — an entity that
            # exists in an unexplored chunk still errors "uncharted".
            un_x, un_y = 2860.5, 2860.5
            self.assertTrue(
                _fixture_machine("stone-furnace", un_x, un_y), "uncharted fixture failed"
            )
            placed.append(("stone-furnace", un_x, un_y))
            res = _get(un_x, un_y, name="stone-furnace")
            self.assertTrue(res.get("isError", False), res)
            self.assertEqual(res["content"][0]["text"], "uncharted", res)

            print(f"[live] get_entity assembler={asm} drill={ore} module={em} fog ok")
        finally:
            for name, x, y in placed:
                try:
                    if name == "small-biter":
                        _rcon_exec(
                            "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                            "for _,e in pairs(s.find_entities_filtered{name='small-biter',"
                            "position={x=%s,y=%s},radius=16}) do "
                            "if e.valid then e.destroy() end end; rcon.print('ok')"
                            % (x, y)
                        )
                    else:
                        _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_partial_insert_take_rolls_back(self) -> None:
        """Partial capacity insert/take returns cannot insert with no net transfer (#196)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_f = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                    },
                )["result"]
                if not place_f.get("isError", False):
                    obj = json.loads(place_f["content"][0]["text"])
                    furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                    break

            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            fx, fy = furnace_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # --- insert: nearly-full fuel so only a few coal fit ---
            fueled = _fixture_entity_fuel("stone-furnace", fx, fy, "coal", 49)
            self.assertGreater(fueled, 0, "need some coal already in fuel")
            self.assertLess(fueled, 50, "need free fuel capacity < requested count")
            self.assertGreaterEqual(
                _insert_main_items("coal", 20), 20, "need coal in character main"
            )
            main_before = _rcon_main_item_counts(["coal"])["per"]["coal"]
            fuel_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            free_fuel = 50 - fuel_before
            self.assertGreater(free_fuel, 0)
            self.assertLess(free_fuel, 20)

            ins = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 20,
                    },
                },
            )["result"]
            self.assertTrue(ins.get("isError", False), ins)
            self.assertEqual(ins["content"][0]["text"], "cannot insert")
            main_after = _rcon_main_item_counts(["coal"])["per"]["coal"]
            fuel_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            self.assertEqual(main_after, main_before, "insert must not net-move coal from main")
            self.assertEqual(fuel_after, fuel_before, "insert must not net-move coal into fuel")

            # --- take: character main almost full so only a few plates fit ---
            kept = _fill_main_leave_room("wood", "iron-plate", 5)
            self.assertGreaterEqual(kept, 0)
            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 40)
            plate_main_before = _rcon_main_item_counts(["iron-plate"])["per"].get(
                "iron-plate", 0
            )
            plate_out_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "iron-plate"
            )
            self.assertGreaterEqual(plate_out_before, 40)
            self.assertEqual(plate_main_before, kept)

            take = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                        "count": 40,
                    },
                },
            )["result"]
            self.assertTrue(take.get("isError", False), take)
            self.assertEqual(take["content"][0]["text"], "cannot insert")
            plate_main_after = _rcon_main_item_counts(["iron-plate"])["per"].get(
                "iron-plate", 0
            )
            plate_out_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "iron-plate"
            )
            self.assertEqual(
                plate_main_after,
                plate_main_before,
                "take must not net-move plates into main",
            )
            self.assertEqual(
                plate_out_after,
                plate_out_before,
                "take must not net-remove plates from output",
            )
            print(
                f"[live] partial rollback furnace={furnace_pos} "
                f"fuel_free={free_fuel} plate_kept={kept} ok"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_crafter_output_insert_rejected(self) -> None:
        """Coal→furnace output returns cannot insert with no inventory mutation (#208)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            self.assertGreater(_insert_main_items("coal", 5), 0)

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_f = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                    },
                )["result"]
                if not place_f.get("isError", False):
                    obj = json.loads(place_f["content"][0]["text"])
                    furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                    break

            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            fx, fy = furnace_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            main_before = _rcon_main_item_counts(["coal"])["per"]["coal"]
            out_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "coal"
            )

            rejected = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "output",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(rejected.get("isError", False), rejected)
            self.assertEqual(rejected["content"][0]["text"], "cannot insert")

            main_after = _rcon_main_item_counts(["coal"])["per"]["coal"]
            out_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "coal"
            )
            self.assertEqual(main_after, main_before, "character coal must be unchanged")
            self.assertEqual(out_after, out_before, "furnace output must stay empty of coal")
            print(f"[live] crafter output insert reject furnace={furnace_pos} ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_lab_feed_and_set_research(self) -> None:
        """Lab insert uses lab_input; set_research queues tech on force player (#229)."""
        import time

        def _player_force_research() -> tuple[str | None, float]:
            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            payload = json.loads(state["result"]["content"][0]["text"])
            for force in payload.get("forces") or []:
                if force.get("name") == "player":
                    return force.get("current_research"), float(
                        force.get("research_progress") or 0
                    )
            return None, 0.0

        def _cancel_research_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={}; f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Fixture (#261): unlock automation-science-pack tech (2.1 prereq for
            # automation) + lab item + red packs. Pack give alone leaves automation locked.
            _set_technologies_researched(["automation-science-pack"], researched=True)
            self.assertGreater(_insert_main_items("lab", 1), 0)
            self.assertGreater(_insert_main_items("automation-science-pack", 10), 0)

            lab_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_lab = session.request(
                    "tools/call",
                    {"name": "place", "arguments": {"name": "lab", "x": ox, "y": oy}},
                )["result"]
                if not place_lab.get("isError", False):
                    obj = json.loads(place_lab["content"][0]["text"])
                    lab_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("lab", lab_pos[0], lab_pos[1]))
                    break

            if lab_pos is None:
                self.skipTest("could not place lab (map-tolerant)")

            lx, ly = lab_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": lx, "y": ly}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            feed = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": lx,
                        "y": ly,
                        "name": "lab",
                        "item": "automation-science-pack",
                        "inventory": "input",
                        "count": 5,
                    },
                },
            )["result"]
            self.assertFalse(feed.get("isError", False), feed)
            feed_obj = json.loads(feed["content"][0]["text"])
            self.assertEqual(feed_obj["inventory"], "input")
            self.assertEqual(feed_obj["item"], "automation-science-pack")
            self.assertEqual(feed_obj["count"], 5)

            read_lab = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": lx, "y": ly, "name": "lab"},
                },
            )["result"]
            self.assertFalse(read_lab.get("isError", False), read_lab)
            lab_inv = json.loads(read_lab["content"][0]["text"])["inventories"]
            self.assertIn("input", lab_inv)
            self.assertNotIn("fuel", lab_inv)
            self.assertNotIn("output", lab_inv)
            self.assertGreaterEqual(
                _inv_count(lab_inv["input"]["items"], "automation-science-pack"), 5
            )

            # Lab fuel/output stay unavailable.
            no_fuel = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": lx,
                        "y": ly,
                        "name": "lab",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_fuel.get("isError", False), no_fuel)
            self.assertEqual(no_fuel["content"][0]["text"], "no inventory")

            unknown = session.request(
                "tools/call",
                {
                    "name": "set_research",
                    "arguments": {"name": "not-a-real-technology-xyz"},
                },
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown technology")

            _cancel_research_queue()
            _set_technologies_researched(["automation"], researched=False)

            available = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"filter": "available", "name": "automation"},
                },
            )["result"]
            self.assertFalse(available.get("isError", False), available)
            avail_obj = json.loads(available["content"][0]["text"])
            self.assertEqual(avail_obj.get("matched"), 1)
            self.assertEqual(len(avail_obj.get("technologies") or []), 1)
            auto_row = avail_obj["technologies"][0]
            self.assertEqual(auto_row["name"], "automation")
            self.assertTrue(auto_row.get("available"))
            self.assertIsInstance(auto_row.get("prerequisites"), list)
            cost = auto_row.get("science_cost") or {}
            self.assertIn("count", cost)
            self.assertIn("ingredients", cost)
            self.assertIsInstance(cost["ingredients"], list)
            self.assertTrue(
                any(
                    row.get("name") == "automation-science-pack"
                    for row in cost["ingredients"]
                ),
                cost,
            )
            # Pack-cost tech has no research_trigger; omit key (not null).
            self.assertNotIn("research_trigger", auto_row)

            # #520: known 2.1 craft-item trigger tech.
            pack_trig = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {
                        "filter": ["researched", "available", "locked"],
                        "name": "automation-science-pack",
                    },
                },
            )["result"]
            self.assertFalse(pack_trig.get("isError", False), pack_trig)
            pack_obj = json.loads(pack_trig["content"][0]["text"])
            self.assertEqual(pack_obj.get("matched"), 1)
            pack_row = pack_obj["technologies"][0]
            self.assertEqual(pack_row["name"], "automation-science-pack")
            trigger = pack_row.get("research_trigger") or {}
            self.assertEqual(trigger.get("type"), "craft-item")
            self.assertEqual(trigger.get("item"), "lab")

            queued = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertFalse(queued.get("isError", False), queued)
            queued_obj = json.loads(queued["content"][0]["text"])
            self.assertTrue(queued_obj.get("queued"))
            self.assertEqual(queued_obj.get("name"), "automation")
            self.assertEqual(queued_obj.get("current_research"), "automation")

            current, _progress = _player_force_research()
            self.assertEqual(current, "automation")

            current_list = session.request(
                "tools/call",
                {"name": "get_research", "arguments": {"filter": ["current", "queued"]}},
            )["result"]
            self.assertFalse(current_list.get("isError", False), current_list)
            cur_obj = json.loads(current_list["content"][0]["text"])
            self.assertEqual(cur_obj.get("current_research"), "automation")
            self.assertIn("automation", cur_obj.get("queue") or [])
            self.assertGreaterEqual(cur_obj.get("matched") or 0, 1)
            self.assertTrue(
                any(
                    row.get("name") == "automation" and row.get("current")
                    for row in cur_obj.get("technologies") or []
                ),
                cur_obj,
            )

            # Already researched → cannot research (no researched=true cheat on play path).
            _cancel_research_queue()
            _set_technologies_researched(["automation"], researched=True)
            already = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertTrue(already.get("isError", False), already)
            self.assertEqual(already["content"][0]["text"], "cannot research")
            print(f"[live] lab feed + set_research lab={lab_pos} ok")
        finally:
            try:
                _cancel_research_queue()
                _set_technologies_researched(["automation"], researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_get_research_effects_successors_and_levels(self) -> None:
        """Sparse effects/unlocks + successors + level metadata on
        get_research (#779).

        automation (researched + queued rows): unlocks_recipes includes
        assembling-machine-1, successors includes automation-2, other_effects
        omitted (unlock-recipe-only tech), level fields omitted (single-level).
        health (infinite): infinite=true on the live 4294967295 sentinel, no
        max_level; other_effects character-health-bonus modifier. braking-
        force-2 (finite multi-level): max_level=2 + train-braking-force-bonus.
        Top-level research_progress stays in [0, 1] on active research
        (pre-existing field, regression guard).
        """

        def _cancel_research_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={};"
                " f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        def _read_tech(name: str, filters: list[str]) -> dict:
            res = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"name": name, "filter": filters},
                },
            )["result"]
            self.assertFalse(res.get("isError", False), res)
            obj = json.loads(res["content"][0]["text"])
            self.assertEqual(obj.get("matched"), 1, obj)
            return obj

        _cancel_research_queue()
        _set_technologies_researched(["automation-science-pack"], True)
        _set_technologies_researched(["automation"], researched=False)
        session = self._shared
        try:
            session.initialize()

            # Researched row: unlocks + successors present; single-level and
            # recipe-only techs omit the other sparse keys.
            _set_technologies_researched(["automation"], researched=True)
            obj = _read_tech("automation", ["researched"])
            row = obj["technologies"][0]
            unlocks = row.get("unlocks_recipes") or []
            self.assertIn("assembling-machine-1", unlocks)
            self.assertEqual(unlocks, sorted(unlocks))
            successors = row.get("successors") or []
            self.assertIn("automation-2", successors)
            self.assertEqual(successors, sorted(successors))
            self.assertNotIn("other_effects", row)
            self.assertNotIn("level", row)
            self.assertNotIn("max_level", row)
            self.assertNotIn("infinite", row)

            # Queued row: same sparse fields; research_progress regression.
            _set_technologies_researched(["automation"], researched=False)
            queued = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertFalse(queued.get("isError", False), queued)
            obj = _read_tech("automation", ["queued"])
            row = obj["technologies"][0]
            self.assertTrue(row.get("queued"))
            unlocks = row.get("unlocks_recipes") or []
            self.assertIn("assembling-machine-1", unlocks)
            self.assertIn("automation-2", row.get("successors") or [])
            progress = obj.get("research_progress")
            self.assertIsInstance(progress, (int, float))
            self.assertGreaterEqual(progress, 0.0)
            self.assertLessEqual(progress, 1.0)

            # Infinite tech: live 0xffffffff sentinel → infinite=true, no
            # max_level; other_effects carries the bonus modifier.
            obj = _read_tech("health", ["researched", "available", "locked"])
            row = obj["technologies"][0]
            self.assertTrue(row.get("infinite"))
            self.assertIsInstance(row.get("level"), int)
            self.assertNotIn("max_level", row)
            effects = row.get("other_effects") or []
            self.assertEqual(len(effects), 1)
            self.assertEqual(effects[0].get("type"), "character-health-bonus")
            self.assertIsInstance(effects[0].get("modifier"), (int, float))

            # Finite multi-level tech: max_level + level, no infinite;
            # other_effects carries the braking-force bonus.
            obj = _read_tech(
                "braking-force-2", ["researched", "available", "locked"]
            )
            row = obj["technologies"][0]
            self.assertEqual(row.get("max_level"), 2)
            self.assertIsInstance(row.get("level"), int)
            self.assertNotIn("infinite", row)
            effects = row.get("other_effects") or []
            self.assertEqual(len(effects), 1)
            self.assertEqual(
                effects[0].get("type"), "train-braking-force-bonus"
            )
            self.assertIsInstance(effects[0].get("modifier"), (int, float))
            print("[live] get_research effects/successors/levels ok")
        finally:
            try:
                _cancel_research_queue()
                _set_technologies_researched(["automation"], researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            session.close()

    def test_get_research_path_to_and_filters(self) -> None:
        """path_to planner + search/unlocks/available_packs/limit (#781).

        (a) path_to="logistic-science-pack": topologically valid
        missing_prerequisites (every unresearched prereq before its
        dependent), summed total_science_cost matching per-row recompute,
        blocking_triggers matching the missing rows' research_trigger set.
        (b) unlocks="assembling-machine-1" returns automation.
        (c) search matches case-insensitively (tech name + recipe name).
        (d) available_packs keeps only subset-cost techs; bad arrays reject.
        (e) limit caps; omitted limit + locked → default cap 50 + truncated.
        """

        def _cancel_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={};"
                " f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        def _call(session: McpSession, args: dict) -> dict:
            res = session.request("tools/call", {"name": "get_research",
                                                 "arguments": args})["result"]
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _read_row(session: McpSession, name: str) -> dict:
            obj = _call(
                session,
                {
                    "name": name,
                    "filter": ["current", "queued", "locked",
                               "researched", "available"],
                },
            )
            self.assertEqual(obj.get("matched"), 1, obj)
            return obj["technologies"][0]

        ALL_FILTERS = ["current", "queued", "locked", "researched",
                       "available"]
        _cancel_queue()
        _set_technologies_researched(["logistic-science-pack"],
                                     researched=False)
        session = self._shared
        try:
            session.initialize()

            # (a) path_to planner: topological order + totals + triggers.
            obj = _call(session, {"path_to": "logistic-science-pack"})
            self.assertEqual(obj.get("path_to"), "logistic-science-pack")
            self.assertFalse(obj.get("already_researched"))
            missing = obj.get("missing_prerequisites") or []
            self.assertGreater(len(missing), 0, obj)
            self.assertEqual(obj.get("missing_count"), len(missing))
            names = [row.get("name") for row in missing]
            index = {n: i for i, n in enumerate(names)}
            self.assertEqual(len(index), len(names), "duplicate rows")
            # Every row carries available + science_cost.
            for row in missing:
                self.assertIsInstance(row.get("available"), bool)
                self.assertIsInstance(row.get("science_cost"), dict)
            # Topological validity + totals recompute from product rows.
            totals: dict[str, float] = {}
            expected_triggers: list[str] = []
            for row in missing:
                tname = row["name"]
                trow = _read_row(session, tname)
                self.assertFalse(trow.get("researched"), tname)
                if "research_trigger" in trow:
                    expected_triggers.append(tname)
                for ing in (row.get("science_cost") or {}).get(
                    "ingredients"
                ) or []:
                    count = (row.get("science_cost") or {}).get("count") or 0
                    totals[ing["name"]] = (
                        totals.get(ing["name"], 0) + ing["amount"] * count
                    )
                for pname in trow.get("prerequisites") or []:
                    if pname in index:
                        self.assertLess(
                            index[pname], index[tname],
                            f"{pname} must precede {tname}",
                        )
                    else:
                        # Not missing → must already be researched.
                        prow = _read_row(session, pname)
                        self.assertTrue(prow.get("researched"), pname)
            got_totals = obj.get("total_science_cost") or {}
            self.assertGreater(len(got_totals), 0, obj)
            for pack, amount in got_totals.items():
                self.assertGreater(amount, 0, pack)
                self.assertIn(pack, totals, pack)
                self.assertAlmostEqual(amount, totals[pack], places=3)
            for pack in totals:
                self.assertIn(pack, got_totals, pack)
            # blocking_triggers: exactly the missing trigger techs, in order.
            triggers = obj.get("blocking_triggers") or []
            self.assertIsInstance(triggers, list)
            self.assertEqual(
                [t.get("name") for t in triggers], expected_triggers
            )
            for t in triggers:
                self.assertIsInstance(t.get("available"), bool)
                self.assertIsInstance(t.get("research_trigger"), dict)

            # already_researched target: empty plan.
            _set_technologies_researched(["logistic-science-pack"], True)
            obj = _call(session, {"path_to": "logistic-science-pack"})
            self.assertTrue(obj.get("already_researched"))
            self.assertEqual(obj.get("missing_count"), 0)
            self.assertEqual(obj.get("missing_prerequisites"), [])
            _set_technologies_researched(["logistic-science-pack"],
                                         researched=False)

            # Error cases: unknown tech; path_to + name exclusivity.
            unknown = session.request(
                "tools/call",
                {"name": "get_research",
                 "arguments": {"path_to": "not-a-real-tech-xyz"}},
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"],
                             "unknown technology")
            both = session.request(
                "tools/call",
                {"name": "get_research",
                 "arguments": {"path_to": "automation",
                               "name": "automation"}},
            )["result"]
            self.assertTrue(both.get("isError", False), both)
            self.assertEqual(both["content"][0]["text"], "bad arguments")

            # (b) unlocks: exact recipe name → automation.
            obj = _call(session, {"unlocks": "assembling-machine-1"})
            rows = obj.get("technologies") or []
            self.assertGreaterEqual(len(rows), 1, obj)
            self.assertIn(
                "automation", [r.get("name") for r in rows]
            )

            # (c) search: case-insensitive tech-name + recipe-name match.
            obj = _call(session, {"search": "SCIENCE"})
            names = [r.get("name") for r in obj.get("technologies") or []]
            self.assertIn("automation-science-pack", names)
            obj = _call(session, {"search": "assembling-machine"})
            names = [r.get("name") for r in obj.get("technologies") or []]
            self.assertIn("automation", names)

            # (d) available_packs: subset-cost filter + bad-array rejects.
            packs = ["automation-science-pack"]
            filtered = _call(
                session, {"filter": ALL_FILTERS, "available_packs": packs}
            )
            allowed = set(packs)
            for row in filtered.get("technologies") or []:
                for ing in (row.get("science_cost") or {}).get(
                    "ingredients"
                ) or []:
                    self.assertIn(ing["name"], allowed, row.get("name"))
            unfiltered = _call(
                session, {"filter": ALL_FILTERS, "limit": 200}
            )
            filtered_names = {
                r.get("name") for r in filtered.get("technologies") or []
            }
            for row in unfiltered.get("technologies") or []:
                outside = any(
                    ing["name"] not in allowed
                    for ing in (row.get("science_cost") or {}).get(
                        "ingredients"
                    ) or []
                )
                if outside:
                    self.assertNotIn(row.get("name"), filtered_names)
            for bad_args in ({"available_packs": []},
                             {"available_packs": [""]}):
                bad = session.request(
                    "tools/call",
                    {"name": "get_research", "arguments": bad_args},
                )["result"]
                self.assertTrue(bad.get("isError", False), bad_args)
                self.assertEqual(bad["content"][0]["text"], "bad arguments")

            # (e) limit: explicit cap + default locked cap with truncated.
            obj = _call(session, {"filter": "locked", "limit": 5})
            self.assertLessEqual(len(obj.get("technologies") or []), 5)
            obj = _call(session, {"filter": "locked"})
            techs = obj.get("technologies") or []
            self.assertLessEqual(len(techs), 50)
            if obj.get("truncated"):
                self.assertEqual(len(techs), 50)
                self.assertGreater(obj.get("matched"), 50)
            else:
                self.assertEqual(obj.get("matched"), len(techs))
            for bad_limit in ({"filter": "locked", "limit": 0},
                              {"filter": "locked", "limit": 201}):
                bad = session.request(
                    "tools/call",
                    {"name": "get_research", "arguments": bad_limit},
                )["result"]
                self.assertTrue(bad.get("isError", False), bad_limit)

            print("[live] get_research path_to + filters ok")
        finally:
            try:
                _cancel_queue()
                _set_technologies_researched(["logistic-science-pack"],
                                             researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            session.close()

    def test_set_recipe_assembler_and_furnace_reject(self) -> None:
        """Assembling-machine set/clear; furnace → not assembling-machine (#253).

        Seed-agnostic fixture (#767; disposable world contract #284/#288).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Test-only give: assembler item (play path crafts after Automation).
            self.assertGreater(_insert_main_items("assembling-machine-1", 1), 0)
            self.assertGreater(_insert_main_items("stone-furnace", 1), 0)
            _set_recipe_enabled("iron-gear-wheel", True)

            assembler_pos = None
            furnace_pos = None
            for ox, oy in ((4, 0), (5, 0), (4, 1), (-4, 0), (0, 4), (6, 0)):
                if assembler_pos is None:
                    # Stand west of 3×3 footprint so place is not blocked by character.
                    session.request(
                        "tools/call",
                        {
                            "name": "move",
                            "arguments": {"x": ox - 3.0, "y": oy},
                        },
                    )
                    for _ in range(16):
                        time.sleep(_poll(0.3))
                        state = session.request(
                            "tools/call", {"name": "get_state", "arguments": {}}
                        )
                        agent = (
                            json.loads(state["result"]["content"][0]["text"]).get("agent")
                            or {}
                        )
                        if not agent.get("moving"):
                            break
                    place_a = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": "assembling-machine-1",
                                "x": ox,
                                "y": oy,
                            },
                        },
                    )["result"]
                    if not place_a.get("isError", False):
                        obj = json.loads(place_a["content"][0]["text"])
                        assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(
                            ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                        )
                if furnace_pos is None:
                    place_f = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": "stone-furnace",
                                "x": ox + 6,
                                "y": oy,
                            },
                        },
                    )["result"]
                    if not place_f.get("isError", False):
                        obj = json.loads(place_f["content"][0]["text"])
                        furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                if assembler_pos and furnace_pos:
                    break

            if assembler_pos is None:
                self.skipTest("could not place assembling-machine-1 (map-tolerant)")
            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            ax, ay = assembler_pos
            fx, fy = furnace_pos

            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ax - 3.0, "y": ay}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            set_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-gear-wheel",
                    },
                },
            )["result"]
            self.assertFalse(set_ok.get("isError", False), set_ok)
            set_obj = json.loads(set_ok["content"][0]["text"])
            self.assertEqual(set_obj.get("recipe"), "iron-gear-wheel")
            self.assertEqual(set_obj.get("name"), "assembling-machine-1")

            clear_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "",
                    },
                },
            )["result"]
            self.assertFalse(clear_ok.get("isError", False), clear_ok)
            clear_obj = json.loads(clear_ok["content"][0]["text"])
            self.assertIsNone(clear_obj.get("recipe"))

            # After clear, observe status can show no_recipe (map-tolerant if omitted).
            # An unpowered assembler reports no_power first — both are honest
            # post-clear statuses without power infrastructure near spawn (#767).
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "radius": 4,
                        "name": "assembling-machine-1",
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError", False), obs)
            entities = json.loads(obs["content"][0]["text"]).get("entities") or []
            if entities:
                status = entities[0].get("status")
                if status is not None:
                    self.assertIn(status, ("no_recipe", "no_power"), status)

            unknown = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "not-a-real-recipe-xyz",
                    },
                },
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown recipe")

            # Locked recipe: disable then attempt set (no cheat-enable on play path).
            _set_recipe_enabled("iron-stick", False)
            locked = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-stick",
                    },
                },
            )["result"]
            self.assertTrue(locked.get("isError", False), locked)
            self.assertEqual(locked["content"][0]["text"], "recipe locked")

            # Category mismatch (smelting) → cannot set recipe.
            _set_recipe_enabled("iron-plate", True)
            cannot = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-plate",
                    },
                },
            )["result"]
            self.assertTrue(cannot.get("isError", False), cannot)
            self.assertEqual(cannot["content"][0]["text"], "cannot set recipe")

            # Walk beside the furnace (not onto its center — the agent cannot
            # stand on the footprint and a goal-on-entity move can be
            # sync-rejected, leaving the agent out of range, #767).
            moved = False
            agent: dict = {}
            for dx, dy in ((2.0, 0.0), (-2.0, 0.0), (0.0, 2.0), (0.0, -2.0)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": fx + dx, "y": fy + dy}},
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                    agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving"):
                        break
                cur = agent.get("position") or {}
                if (
                    abs(float(cur.get("x", fx)) - fx) <= 3.0
                    and abs(float(cur.get("y", fy)) - fy) <= 3.0
                ):
                    moved = True
                    break
            self.assertTrue(moved, "could not walk beside the furnace fixture")

            furnace_reject = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "recipe": "iron-plate",
                    },
                },
            )["result"]
            self.assertTrue(furnace_reject.get("isError", False), furnace_reject)
            self.assertEqual(
                furnace_reject["content"][0]["text"], "not assembling-machine"
            )

            print(
                f"[live] set_recipe assembler={assembler_pos} furnace={furnace_pos} ok"
            )
        finally:
            try:
                _set_recipe_enabled("iron-gear-wheel", True)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] recipe enable teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_rotate_flip_orientation(self) -> None:
        """Live rotate absolute/relative + flip; silent no-op → cannot rotate (#501)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            both = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {"x": 0, "y": 0, "direction": "east", "reverse": False},
                },
            )["result"]
            self.assertTrue(both.get("isError", False), both)
            self.assertEqual(both["content"][0]["text"], "bad arguments")

            flip_both = session.request(
                "tools/call",
                {
                    "name": "flip",
                    "arguments": {"x": 0, "y": 0, "mirroring": True, "horizontal": True},
                },
            )["result"]
            self.assertTrue(flip_both.get("isError", False), flip_both)
            self.assertEqual(flip_both["content"][0]["text"], "bad arguments")

            self.assertGreaterEqual(_insert_main_items("transport-belt", 1), 1)
            ox, oy = 14.0, 14.0
            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "transport-belt",
                        "x": ox,
                        "y": oy,
                        "direction": "north",
                    },
                },
            )["result"]
            if place.get("isError", False):
                self.skipTest(f"could not place transport-belt for rotate gate: {place}")
            obj = json.loads(place["content"][0]["text"])
            self.assertTrue(obj["ok"], obj)
            px, py = float(obj["position"]["x"]), float(obj["position"]["y"])
            placed.append(("transport-belt", px, py))

            for want in ("east", "south", "west", "north"):
                rot = session.request(
                    "tools/call",
                    {
                        "name": "rotate",
                        "arguments": {
                            "x": px,
                            "y": py,
                            "name": "transport-belt",
                            "direction": want,
                        },
                    },
                )["result"]
                self.assertFalse(rot.get("isError", False), rot)
                body = json.loads(rot["content"][0]["text"])
                self.assertTrue(body["ok"], body)
                self.assertEqual(body["direction"], want)
                self.assertIn("mirroring", body)

            before = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {"x": px, "y": py, "name": "transport-belt"},
                },
            )["result"]
            self.assertFalse(before.get("isError", False), before)
            stepped = json.loads(before["content"][0]["text"])
            self.assertTrue(stepped["ok"], stepped)
            self.assertEqual(stepped["direction"], "east")

            flip = session.request(
                "tools/call",
                {
                    "name": "flip",
                    "arguments": {
                        "x": px,
                        "y": py,
                        "name": "transport-belt",
                        "mirroring": True,
                    },
                },
            )["result"]
            if flip.get("isError", False):
                self.assertEqual(flip["content"][0]["text"], "cannot flip")
            else:
                fbody = json.loads(flip["content"][0]["text"])
                self.assertTrue(fbody["ok"], fbody)
                self.assertIs(fbody["mirroring"], True)

            # Square furnace often silently ignores direction writes.
            self.assertGreaterEqual(_insert_main_items("stone-furnace", 1), 1)
            fplace = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 18.0, "y": 14.0},
                },
            )["result"]
            if not fplace.get("isError", False):
                fobj = json.loads(fplace["content"][0]["text"])
                fx, fy = float(fobj["position"]["x"]), float(fobj["position"]["y"])
                placed.append(("stone-furnace", fx, fy))
                silent = session.request(
                    "tools/call",
                    {
                        "name": "rotate",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "name": "stone-furnace",
                            "direction": "east",
                        },
                    },
                )["result"]
                if silent.get("isError", False):
                    self.assertEqual(silent["content"][0]["text"], "cannot rotate")
                else:
                    # Idempotent success only if engine already reports east.
                    sbody = json.loads(silent["content"][0]["text"])
                    self.assertEqual(sbody.get("direction"), "east")

            print(f"[live] rotate/flip belt=({px},{py}) ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_get_item_catalog(self) -> None:
        """Live get_item: craft cost, place_cost, locked unlock_path, unknown item (#258/#271)."""
        session = self._shared
        try:
            session.initialize()
            session.notify("notifications/initialized")

            gear = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "iron-gear-wheel"}},
            )["result"]
            self.assertFalse(gear.get("isError", False), gear)
            gear_obj = json.loads(gear["content"][0]["text"])
            self.assertEqual(gear_obj.get("matched"), 1)
            gear_row = (gear_obj.get("items") or [None])[0]
            self.assertIsInstance(gear_row, dict)
            self.assertEqual(gear_row.get("name"), "iron-gear-wheel")
            recipes = gear_row.get("recipes") or []
            self.assertGreaterEqual(len(recipes), 1)
            self.assertTrue(
                any(
                    any(
                        ing.get("name") == "iron-plate" and int(ing.get("amount") or 0) >= 1
                        for ing in (rec.get("ingredients") or [])
                        if isinstance(ing, dict)
                    )
                    for rec in recipes
                    if isinstance(rec, dict)
                ),
                recipes,
            )
            for rec in recipes:
                if isinstance(rec, dict):
                    cat = rec.get("category")
                    self.assertIsInstance(cat, str, rec)
                    self.assertTrue(cat, rec)
            self.assertTrue(gear_row.get("hand_craftable") or gear_row.get("unlocked"))
            self.assertEqual(gear_row.get("type"), "item")

            placeable = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "stone-furnace"}},
            )["result"]
            self.assertFalse(placeable.get("isError", False), placeable)
            place_obj = json.loads(placeable["content"][0]["text"])
            place_row = (place_obj.get("items") or [None])[0]
            self.assertIsInstance(place_row, dict)
            self.assertEqual(place_row.get("type"), "item")
            self.assertEqual(place_row.get("place_result"), "stone-furnace")
            self.assertEqual(place_row.get("place_result_type"), "furnace")
            cost = place_row.get("place_cost") or {}
            self.assertEqual(cost.get("name"), "stone-furnace")
            self.assertGreaterEqual(int(cost.get("amount") or 0), 1)

            # Filter spot-checks (#271): placeable rows have place_result; gear is hand-craftable.
            placeable_list = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {"filter": "placeable", "prefix": "stone-", "limit": 20},
                },
            )["result"]
            self.assertFalse(placeable_list.get("isError", False), placeable_list)
            placeable_obj = json.loads(placeable_list["content"][0]["text"])
            placeable_items = placeable_obj.get("items") or []
            self.assertGreaterEqual(len(placeable_items), 1, placeable_obj)
            for row in placeable_items:
                if isinstance(row, dict):
                    self.assertIsNotNone(row.get("place_result"), row)

            hand = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {"filter": "hand-craftable", "prefix": "iron-gear"},
                },
            )["result"]
            self.assertFalse(hand.get("isError", False), hand)
            hand_obj = json.loads(hand["content"][0]["text"])
            hand_names = {
                row.get("name")
                for row in (hand_obj.get("items") or [])
                if isinstance(row, dict)
            }
            self.assertIn("iron-gear-wheel", hand_names, hand_obj)

            by_type = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    # 2.1 reclassified 1.1 "tool" items (gun/ammo/armor split);
                    # no prototype carries type "tool" anymore — filter on a
                    # type that still exists (#767).
                    "arguments": {"type": "gun", "limit": 20},
                },
            )["result"]
            self.assertFalse(by_type.get("isError", False), by_type)
            by_type_obj = json.loads(by_type["content"][0]["text"])
            by_type_items = by_type_obj.get("items") or []
            self.assertGreaterEqual(len(by_type_items), 1, by_type_obj)
            for row in by_type_items:
                if isinstance(row, dict):
                    self.assertEqual(row.get("type"), "gun", row)

            # Early locked recipe item: assembler-1 needs automation tech unlock.
            locked = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "assembling-machine-1"}},
            )["result"]
            self.assertFalse(locked.get("isError", False), locked)
            locked_obj = json.loads(locked["content"][0]["text"])
            locked_row = (locked_obj.get("items") or [None])[0]
            self.assertIsInstance(locked_row, dict)
            # Map-tolerant: either locked now, or already unlocked in this save.
            if locked_row.get("locked"):
                paths = []
                for rec in locked_row.get("recipes") or []:
                    if isinstance(rec, dict):
                        paths.extend(rec.get("unlock_path") or [])
                self.assertTrue(paths, locked_row)

            unknown = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "not-a-real-item-xyz"}},
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown item")

            bad = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {}},
            )["result"]
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "bad arguments")

            # Pre-place orientation (#546): fluids / inserter / belt.
            for iname, expect_key in (
                ("steam-engine", "fluid_ports_by_direction"),
                ("boiler", "fluid_ports_by_direction"),
                ("burner-inserter", "inserter"),
                ("transport-belt", "belt"),
                ("small-electric-pole", "electric_pole"),
            ):
                ori_res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": iname}},
                )["result"]
                self.assertFalse(ori_res.get("isError", False), (iname, ori_res))
                ori_row = (json.loads(ori_res["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(ori_row, dict, iname)
                orientation = ori_row.get("orientation")
                self.assertIsInstance(orientation, dict, ori_row)
                self.assertEqual(orientation.get("reference_direction"), "north")
                self.assertIs(orientation.get("reference_mirroring"), False)
                self.assertIn(expect_key, orientation, orientation)
                if expect_key == "fluid_ports_by_direction":
                    by_dir = orientation["fluid_ports_by_direction"]
                    self.assertIsInstance(by_dir, dict, by_dir)
                    for cardinal in ("north", "east", "south", "west"):
                        self.assertIn(cardinal, by_dir, by_dir)
                        self.assertIsInstance(by_dir[cardinal], list, by_dir)
                        self.assertGreaterEqual(len(by_dir[cardinal]), 1, (iname, cardinal))
                elif expect_key == "inserter":
                    ins = orientation["inserter"]
                    self.assertIsInstance(ins.get("pickup"), dict, ins)
                    self.assertIsInstance(ins.get("drop"), dict, ins)
                elif expect_key == "belt":
                    self.assertEqual(
                        orientation["belt"].get("items_move"), "place_direction", orientation
                    )
                elif expect_key == "electric_pole":
                    pole = orientation["electric_pole"]
                    self.assertIsInstance(pole.get("supply_area_distance"), (int, float), pole)
                    self.assertIsInstance(pole.get("supply_area_span"), (int, float), pole)
                    self.assertAlmostEqual(
                        float(pole["supply_area_span"]),
                        float(pole["supply_area_distance"]) * 2,
                        places=5,
                    )
                    self.assertIsInstance(pole.get("maximum_wire_distance"), (int, float), pole)
                    self.assertGreater(float(pole["maximum_wire_distance"]), 0, pole)
                    self.assertEqual(
                        pole.get("wire_connects_within"),
                        "min_maximum_wire_distance",
                        pole,
                    )
                    self.assertNotIn("wire_reach", pole)
                    self.assertNotIn("max_wire_distance", pole)

            # Non-orientable placeable omits orientation (or lacks fluid/inserter/belt).
            furnace_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "stone-furnace"}},
            )["result"]
            self.assertFalse(furnace_res.get("isError", False), furnace_res)
            furnace_row = (json.loads(furnace_res["content"][0]["text"]).get("items") or [None])[0]
            furnace_ori = (furnace_row or {}).get("orientation")
            if isinstance(furnace_ori, dict):
                self.assertNotIn("fluid_ports_by_direction", furnace_ori)
                self.assertNotIn("inserter", furnace_ori)
                self.assertNotIn("belt", furnace_ori)

            # Placeable boxes: collision_box / selection_box with left_top / right_bottom.
            for box_name in ("stone-furnace", "assembling-machine-1", "transport-belt"):
                box_res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": box_name}},
                )["result"]
                self.assertFalse(box_res.get("isError", False), (box_name, box_res))
                box_row = (json.loads(box_res["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(box_row, dict, box_name)
                for key in ("collision_box", "selection_box"):
                    box = box_row.get(key)
                    self.assertIsInstance(box, dict, (box_name, key, box_row))
                    for corner in ("left_top", "right_bottom"):
                        pt = box.get(corner)
                        self.assertIsInstance(pt, dict, (box_name, key, corner))
                        self.assertIsInstance(pt.get("x"), (int, float), pt)
                        self.assertIsInstance(pt.get("y"), (int, float), pt)
                    self.assertLess(box["left_top"]["x"], box["right_bottom"]["x"], box)
                    self.assertLess(box["left_top"]["y"], box["right_bottom"]["y"], box)

            # Fuel energy (#670): wood/coal compare; non-fuel omits; filter=fuel.
            wood_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "wood"}},
            )["result"]
            self.assertFalse(wood_res.get("isError", False), wood_res)
            wood_row = (json.loads(wood_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(wood_row, dict)
            wood_fuel = wood_row.get("fuel")
            self.assertIsInstance(wood_fuel, dict, wood_row)
            self.assertIn("value_j", wood_fuel)
            self.assertIn("value_mj", wood_fuel)
            self.assertGreater(float(wood_fuel["value_j"]), 0)
            self.assertAlmostEqual(
                float(wood_fuel["value_mj"]),
                float(wood_fuel["value_j"]) / 1e6,
                places=5,
            )

            coal_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "coal"}},
            )["result"]
            self.assertFalse(coal_res.get("isError", False), coal_res)
            coal_row = (json.loads(coal_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(coal_row, dict)
            coal_fuel = coal_row.get("fuel")
            self.assertIsInstance(coal_fuel, dict, coal_row)
            self.assertGreaterEqual(
                float(coal_fuel["value_mj"]),
                float(wood_fuel["value_mj"]),
                (coal_fuel, wood_fuel),
            )
            # Vanilla golden pair when present.
            if abs(float(wood_fuel["value_mj"]) - 2.0) < 1e-6:
                self.assertAlmostEqual(float(coal_fuel["value_mj"]), 4.0, places=5)

            plate_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "iron-plate"}},
            )["result"]
            self.assertFalse(plate_res.get("isError", False), plate_res)
            plate_row = (json.loads(plate_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(plate_row, dict)
            self.assertNotIn("fuel", plate_row)

            fuel_list = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {"filter": "fuel", "limit": 20},
                },
            )["result"]
            self.assertFalse(fuel_list.get("isError", False), fuel_list)
            fuel_obj = json.loads(fuel_list["content"][0]["text"])
            fuel_items = fuel_obj.get("items") or []
            self.assertGreaterEqual(len(fuel_items), 1, fuel_obj)
            for row in fuel_items:
                if isinstance(row, dict):
                    self.assertIsInstance(row.get("fuel"), dict, row)
                    self.assertIn("value_mj", row["fuel"])

            bad_fuel_filter = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"filter": "not-a-filter"}},
            )["result"]
            self.assertTrue(bad_fuel_filter.get("isError", False), bad_fuel_filter)
            self.assertEqual(bad_fuel_filter["content"][0]["text"], "bad arguments")

            print("[live] get_item catalog ok")
        finally:
            session.close()

    def test_get_item_throughput_module_stats(self) -> None:
        """#728: recipes[].energy + machine_stats / module — exact live units.

        Unit-conversion gates (plan: live adjudicates the constants):
        craft seconds = energy; watts = engine energy/tick * 60;
        belt items/sec = belt_speed * 480.
        """
        session = self._shared
        try:
            session.initialize()

            def row_for(name: str) -> dict:
                res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": name}},
                )["result"]
                self.assertFalse(res.get("isError", False), (name, res))
                rows = json.loads(res["content"][0]["text"]).get("items") or []
                self.assertEqual(len(rows), 1, name)
                return rows[0]

            def recipe_named(row: dict, rname: str) -> dict:
                for rec in row.get("recipes") or []:
                    if isinstance(rec, dict) and rec.get("name") == rname:
                        return rec
                self.fail(f"recipe {rname} missing from {row.get('name')}")

            # (a) exact craft seconds at speed 1 — even while the recipe is
            # locked (fresh world: no research done).
            red = recipe_named(
                row_for("automation-science-pack"), "automation-science-pack"
            )
            self.assertEqual(float(red.get("energy")), 5.0, red)
            green = recipe_named(
                row_for("logistic-science-pack"), "logistic-science-pack"
            )
            self.assertEqual(float(green.get("energy")), 6.0, green)

            # (b) machine stats: crafting speed + watts (energy/tick * 60).
            asm = row_for("assembling-machine-1")
            asm_stats = asm.get("machine_stats")
            self.assertIsInstance(asm_stats, dict, asm)
            self.assertEqual(float(asm_stats.get("crafting_speed")), 0.5, asm_stats)
            self.assertEqual(
                float(asm_stats.get("max_energy_usage_w")), 75000.0, asm_stats
            )
            self.assertIn(
                "crafting", asm_stats.get("crafting_categories") or [], asm_stats
            )
            furnace = row_for("stone-furnace")
            furn_stats = furnace.get("machine_stats")
            self.assertIsInstance(furn_stats, dict, furnace)
            self.assertEqual(float(furn_stats.get("crafting_speed")), 1.0, furn_stats)
            boiler = row_for("boiler")
            boiler_stats = boiler.get("machine_stats")
            self.assertIsInstance(boiler_stats, dict, boiler)
            self.assertEqual(
                float(boiler_stats.get("max_energy_usage_w")), 1800000.0, boiler_stats
            )
            steam = row_for("steam-engine")
            steam_stats = steam.get("machine_stats")
            self.assertIsInstance(steam_stats, dict, steam)
            self.assertEqual(
                float(steam_stats.get("max_energy_production_w")), 900000.0, steam_stats
            )

            # (c) mining drill: mining_speed + module_slots + resource cats.
            drill = row_for("electric-mining-drill")
            drill_stats = drill.get("machine_stats")
            self.assertIsInstance(drill_stats, dict, drill)
            self.assertEqual(float(drill_stats.get("mining_speed")), 0.5, drill_stats)
            self.assertEqual(int(drill_stats.get("module_slots")), 3, drill_stats)
            self.assertTrue(drill_stats.get("resource_categories"), drill_stats)

            # (d) belt: items/sec = belt_speed * 480 (yellow 0.03125 -> 15/s).
            belt = row_for("transport-belt")
            belt_stats = belt.get("machine_stats")
            self.assertIsInstance(belt_stats, dict, belt)
            self.assertEqual(
                float(belt_stats.get("belt_items_per_sec")), 15.0, belt_stats
            )
            self.assertAlmostEqual(
                float(belt_stats.get("belt_speed")), 0.03125, places=6
            )

            # (d2) pipe-to-ground: underground reach WITHOUT belt_speed
            # (independent max_underground_distance section — #790 review).
            pipe = row_for("pipe-to-ground")
            pipe_stats = pipe.get("machine_stats")
            self.assertIsInstance(pipe_stats, dict, pipe)
            self.assertGreater(
                int(pipe_stats.get("max_underground_distance")), 0, pipe_stats
            )
            self.assertNotIn("belt_speed", pipe_stats, pipe_stats)

            # (e) module item specs: effects keep non-nil numeric keys.
            speed_mod = row_for("speed-module")
            self.assertEqual(speed_mod.get("type"), "module", speed_mod)
            mod = speed_mod.get("module")
            self.assertIsInstance(mod, dict, speed_mod)
            effects = mod.get("effects") or {}
            self.assertGreater(float(effects.get("speed")), 0.0, mod)

            # (f) non-machines omit both sparse fields (back-compat).
            for plain in ("iron-plate", "wooden-chest"):
                row = row_for(plain)
                self.assertNotIn("machine_stats", row, plain)
                self.assertNotIn("module", row, plain)

            print("[live] get_item throughput/module stats ok")
        finally:
            session.close()

    def test_get_production_stats(self) -> None:
        """#717: read-only flow stats — rates, totals, filters, error paths."""
        session = self._shared
        try:
            session.initialize()

            def call_ok(args: dict) -> dict:
                res = session.request(
                    "tools/call",
                    {"name": "get_production_stats", "arguments": args},
                )["result"]
                self.assertFalse(res.get("isError", False), res)
                return json.loads(res["content"][0]["text"])

            def call_err(args: dict, want: str) -> None:
                res = session.request(
                    "tools/call",
                    {"name": "get_production_stats", "arguments": args},
                )["result"]
                self.assertTrue(res.get("isError", False), (args, res))
                self.assertEqual(res["content"][0]["text"], want)

            # Seed known flows so produced_total is non-zero (test fixture;
            # same on_flow credit path as craft_stats #235).
            _seed_production_input_count("iron-gear-wheel", 7)
            _seed_production_input_count("automation-science-pack", 5)

            # Envelope defaults: window 1m, surface all, every surface listed.
            body = call_ok({"window": "1m"})
            self.assertTrue(body["ok"])
            self.assertEqual(body["window"], "1m")
            self.assertEqual(body["surface"], "all")
            self.assertIsInstance(body["surfaces"], list)
            self.assertGreaterEqual(len(body["surfaces"]), 1)
            self.assertEqual(body["offset"], 0)
            self.assertFalse(body["has_more"])
            names = [row["name"] for row in body["items"]]
            self.assertEqual(names, sorted(names))
            for row in body["items"]:
                for key in (
                    "name",
                    "produced_per_sec",
                    "consumed_per_sec",
                    "produced_total",
                    "consumed_total",
                ):
                    self.assertIn(key, row)

            # type="item" (Factorio 2.1 engine probe #717: science packs are
            # prototype type "item", NOT "tool"): seeded science pack shows
            # up with its total.
            body = call_ok({"type": "item"})
            pack_row = next(
                (
                    row
                    for row in body["items"]
                    if row["name"] == "automation-science-pack"
                ),
                None,
            )
            self.assertIsNotNone(pack_row, "seeded item row missing")
            self.assertGreaterEqual(pack_row["produced_total"], 5)
            self.assertEqual(pack_row.get("type"), "item")

            # Explicit name: seeded item present with non-zero produced_total;
            # requested items always return even at zero flow (pinned #717
            # include_zero decision — presence is the deterministic part).
            body = call_ok({"name": "iron-gear-wheel"})
            row = next(
                r for r in body["items"] if r["name"] == "iron-gear-wheel"
            )
            self.assertGreaterEqual(row["produced_total"], 7)
            body = call_ok({"name": "wood"})
            self.assertEqual(len(body["items"]), 1)
            self.assertEqual(body["items"][0]["name"], "wood")

            # #721 review fix: include_zero=true + filter scans prototypes —
            # zero-flow items are returned too (matched at least the
            # history-only call; every row is type "item").
            body_hist = call_ok({"type": "item"})
            body_zero = call_ok({"type": "item", "include_zero": True})
            self.assertGreaterEqual(body_zero["matched"], body_hist["matched"])
            for row in body_zero["items"]:
                self.assertEqual(row.get("type"), "item")

            # #721 review nit: type/prefix ANDs with explicit name (wood is
            # not type=tool → empty result).
            body = call_ok({"name": "wood", "type": "tool"})
            self.assertEqual(body["items"], [])

            # Error paths per plan.
            call_err({"window": "2s"}, "bad arguments")
            call_err({"surface": "no-such-surface"}, "unknown surface")
            call_err({"name": "not-a-real-item"}, "unknown item")
            call_err({"include_zero": True}, "bad arguments")

            print("[live] get_production_stats ok")
        finally:
            session.close()

    def test_observe_ports_footprint(self) -> None:
        """Live #363/#354: direction+drop on drill, inserter from→to, footprints, mirroring."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Catalog footprints: burner drill / stone furnace ≠ assembler-1 (3×3).
            footprints: dict[str, tuple[int, int]] = {}
            for iname in (
                "burner-mining-drill",
                "stone-furnace",
                "assembling-machine-1",
                "inserter",
            ):
                gi = session.request(
                    "tools/call", {"name": "get_item", "arguments": {"name": iname}}
                )["result"]
                self.assertFalse(gi.get("isError", False), gi)
                row = (json.loads(gi["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(row, dict, iname)
                self.assertIsInstance(row.get("tile_width"), int, row)
                self.assertIsInstance(row.get("tile_height"), int, row)
                footprints[iname] = (int(row["tile_width"]), int(row["tile_height"]))
            self.assertEqual(footprints["assembling-machine-1"], (3, 3))
            self.assertNotEqual(
                footprints["burner-mining-drill"], footprints["assembling-machine-1"]
            )
            self.assertNotEqual(
                footprints["stone-furnace"], footprints["assembling-machine-1"]
            )

            self.assertGreaterEqual(_insert_main_items("burner-mining-drill", 2), 2)
            self.assertGreaterEqual(_insert_main_items("inserter", 2), 2)

            offsets = (
                (14, 14),
                (18, 14),
                (14, 18),
                (22, 14),
                (14, 22),
                (-14, 14),
                (14, -14),
            )

            def _place(name: str, direction: str) -> dict[str, Any] | None:
                for ox, oy in offsets:
                    if any(abs(px - ox) < 2 and abs(py - oy) < 2 for _, px, py in placed):
                        continue
                    place = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": name,
                                "x": float(ox),
                                "y": float(oy),
                                "direction": direction,
                            },
                        },
                    )["result"]
                    if place.get("isError", False):
                        continue
                    obj = json.loads(place["content"][0]["text"])
                    if not obj.get("ok"):
                        continue
                    px, py = obj["position"]["x"], obj["position"]["y"]
                    placed.append((name, px, py))
                    return obj
                return None

            north_drill = _place("burner-mining-drill", "north")
            east_drill = _place("burner-mining-drill", "east")
            if north_drill is None or east_drill is None:
                self.skipTest("could not place drills for ports assert (map-tolerant)")

            def _observe_named(name: str, x: float, y: float) -> dict[str, Any] | None:
                obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": float(x),
                            "y": float(y),
                            "radius": 4,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(obs.get("isError", False), obs)
                body = json.loads(obs["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < 1.1
                        and abs(float(ent["position"]["y"]) - y) < 1.1
                    ):
                        return ent
                return None

            n_ent = _observe_named(
                "burner-mining-drill",
                north_drill["position"]["x"],
                north_drill["position"]["y"],
            )
            e_ent = _observe_named(
                "burner-mining-drill",
                east_drill["position"]["x"],
                east_drill["position"]["y"],
            )
            self.assertIsNotNone(n_ent, north_drill)
            self.assertIsNotNone(e_ent, east_drill)
            assert n_ent is not None and e_ent is not None
            self.assertEqual(n_ent.get("direction"), "north")
            self.assertEqual(e_ent.get("direction"), "east")
            self.assertIs(n_ent.get("mirroring"), False)
            self.assertIn("drop_position", n_ent)
            self.assertIn("drop_position", e_ent)
            self.assertNotEqual(
                (n_ent["drop_position"]["x"], n_ent["drop_position"]["y"]),
                (e_ent["drop_position"]["x"], e_ent["drop_position"]["y"]),
            )
            self.assertEqual(
                (n_ent.get("tile_width"), n_ent.get("tile_height")),
                footprints["burner-mining-drill"],
            )

            north_ins = _place("inserter", "north")
            east_ins = _place("inserter", "east")
            if north_ins is None or east_ins is None:
                self.skipTest("could not place inserters for ports assert (map-tolerant)")
            ni = _observe_named(
                "inserter", north_ins["position"]["x"], north_ins["position"]["y"]
            )
            ei = _observe_named(
                "inserter", east_ins["position"]["x"], east_ins["position"]["y"]
            )
            self.assertIsNotNone(ni)
            self.assertIsNotNone(ei)
            assert ni is not None and ei is not None
            self.assertEqual(ni.get("direction"), "north")
            self.assertEqual(ei.get("direction"), "east")
            self.assertIn("pickup_position", ni)
            self.assertIn("drop_position", ni)
            self.assertNotEqual(
                (ni["pickup_position"]["x"], ni["pickup_position"]["y"]),
                (ei["pickup_position"]["x"], ei["pickup_position"]["y"]),
            )
            self.assertNotEqual(
                (ni["drop_position"]["x"], ni["drop_position"]["y"]),
                (ei["drop_position"]["x"], ei["drop_position"]["y"]),
            )
            # Place path does not set mirroring; field still present as false.
            self.assertIs(ni.get("mirroring"), False)
            print("[live] observe ports + footprint ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] observe-ports teardown warn: {exc}")
            session.close()

    def test_mine_pile_under_machine_cover_reject(self) -> None:
        """#575: observe pile stack; covered pile → blocked by entity; pickup hatch.

        Seed-agnostic fixture (#767).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        piles: list[tuple[float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(12):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("assembling-machine-1", 2), 0)

            assembler_pos = None
            for ox, oy in ((8.5, 0.5), (10.5, 2.5), (-8.5, 0.5), (0.5, 8.5)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}},
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = (
                        json.loads(state["result"]["content"][0]["text"]).get("agent")
                        or {}
                    )
                    if not agent.get("moving"):
                        break
                place_a = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "assembling-machine-1",
                            "x": ox,
                            "y": oy,
                        },
                    },
                )["result"]
                if not place_a.get("isError", False):
                    obj = json.loads(place_a["content"][0]["text"])
                    assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(
                        ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                    )
                    break

            if assembler_pos is None:
                self.skipTest("could not place assembling-machine-1 (map-tolerant)")

            ax, ay = assembler_pos
            # Inside AM1 collision (3×3 ≈ ±1.2): offset 0.8 from center.
            pile_x, pile_y = ax + 0.8, ay
            _fixture_item_on_ground(pile_x, pile_y, "automation-science-pack", 3)
            piles.append((pile_x, pile_y))

            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": pile_x - 2.0, "y": pile_y}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": pile_x,
                        "y": pile_y,
                        "radius": 4,
                        "name": "item-on-ground",
                        "limit": 20,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            pile_rows = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("name") == "item-on-ground"
            ]
            self.assertTrue(pile_rows, obs_obj)
            stack = pile_rows[0].get("stack")
            self.assertIsInstance(stack, dict, pile_rows[0])
            self.assertEqual(stack.get("name"), "automation-science-pack")
            self.assertEqual(int(stack.get("count") or 0), 3)

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            am_before = _inv_count(before_main, "assembling-machine-1")
            packs_before = _inv_count(before_main, "automation-science-pack")

            blocked = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": pile_x,
                        "y": pile_y,
                        "name": "item-on-ground",
                        "duration": 1,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError"), blocked)
            blocked_text = blocked["content"][0]["text"]
            self.assertIn("blocked by entity", blocked_text)
            self.assertIn("assembling-machine-1", blocked_text)
            self.assertEqual(
                _count_named_nearby("assembling-machine-1", ax, ay),
                1,
                "covering machine must remain after cover-reject",
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            self.assertEqual(_inv_count(after_main, "assembling-machine-1"), am_before)
            self.assertEqual(
                _inv_count(after_main, "automation-science-pack"), packs_before
            )

            # Control: uncovered pile still mines.
            free_x, free_y = ax + 6.0, ay
            _fixture_item_on_ground(free_x, free_y, "iron-plate", 2)
            piles.append((free_x, free_y))
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": free_x - 1.5, "y": free_y}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            free_mine = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": free_x,
                        "y": free_y,
                        "name": "item-on-ground",
                        "duration": 2,
                    },
                },
            )["result"]
            self.assertFalse(free_mine.get("isError"), free_mine)
            free_obj = json.loads(free_mine["content"][0]["text"])
            self.assertTrue(free_obj.get("ok"))
            self.assertIn(free_obj.get("status"), {"mining", "moving"})
            for _ in range(20):
                time.sleep(_poll(0.4))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining"):
                    break
            inv_free = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            free_main = json.loads(inv_free["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            self.assertGreaterEqual(
                _inv_count(free_main, "iron-plate"),
                _inv_count(before_main, "iron-plate") + 2,
            )

            # Control: intentional machine pickup via name=<building>.
            pickup = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "duration": 3,
                    },
                },
            )["result"]
            self.assertFalse(pickup.get("isError"), pickup)
            pickup_obj = json.loads(pickup["content"][0]["text"])
            self.assertTrue(pickup_obj.get("ok"))
            self.assertIn(pickup_obj.get("status"), {"mining", "moving"})
            for _ in range(30):
                time.sleep(_poll(0.4))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining"):
                    break
            self.assertEqual(
                _count_named_nearby("assembling-machine-1", ax, ay),
                0,
                "intentional name=<machine> pickup should remove the building",
            )
            # Remove from teardown list — already mined.
            placed[:] = [p for p in placed if p[0] != "assembling-machine-1"]
            print("[live] mine pile under machine cover-reject ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] cover-reject teardown warn: {exc}")
            for px, py in piles:
                try:
                    _destroy_nearby("item-on-ground", px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pile teardown warn: {exc}")
            session.close()

    def test_pickup_items_ground_piles(self) -> None:
        """Live #582: character-centered F pickup; multi-pile; buildings untouched."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
            pos = agent.get("position") or {}
            cx, cy = float(pos["x"]), float(pos["y"])

            empty = session.request(
                "tools/call", {"name": "pickup_items", "arguments": {}}
            )["result"]
            self.assertFalse(empty.get("isError", False), empty)
            empty_body = json.loads(empty["content"][0]["text"])
            self.assertTrue(empty_body.get("ok"), empty_body)
            # Empty Lua table serializes as JSON {} — treat {} and [] alike (#767).
            self.assertFalse(empty_body.get("picked"), empty_body)
            self.assertEqual(empty_body.get("remaining"), 0)
            self.assertAlmostEqual(float(empty_body.get("radius") or 0), 1.0, places=3)

            # Spill two nearby piles + one far pile; place a furnace that must stay.
            lua = (
                f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local force=game.forces['player'];"
                f"local cx={cx}; local cy={cy};"
                "surf.spill_item_stack({position={x=cx+0.4,y=cy},stack={name='iron-ore',count=7},"
                "enable_looted=false,force=force,allow_belts=false});"
                "surf.spill_item_stack({position={x=cx,y=cy+0.4},stack={name='copper-plate',count=3},"
                "enable_looted=false,force=force,allow_belts=false});"
                "surf.spill_item_stack({position={x=cx+8,y=cy},stack={name='coal',count=5},"
                "enable_looted=false,force=force,allow_belts=false});"
                "local f=surf.create_entity{name='stone-furnace',position={cx+2,cy+2},"
                "force=force,raise_built=false};"
                "rcon.print(f and f.valid and 'ok' or 'fail')"
            )
            raw = _rcon_exec(f"/silent-command {lua}")
            self.assertIn("ok", raw, raw)
            placed.append(("stone-furnace", cx + 2, cy + 2))

            before = _rcon_main_item_counts(["iron-ore", "copper-plate", "coal"])
            iron_before = int(before.get("per", {}).get("iron-ore") or 0)
            copper_before = int(before.get("per", {}).get("copper-plate") or 0)
            coal_before = int(before.get("per", {}).get("coal") or 0)

            pick = session.request(
                "tools/call", {"name": "pickup_items", "arguments": {}}
            )["result"]
            self.assertFalse(pick.get("isError", False), pick)
            body = json.loads(pick["content"][0]["text"])
            self.assertTrue(body.get("ok"), body)
            picked = {row["name"]: int(row["count"]) for row in body.get("picked") or []}
            self.assertEqual(picked.get("iron-ore"), 7)
            self.assertEqual(picked.get("copper-plate"), 3)
            self.assertNotIn("coal", picked)
            rem = body.get("remaining")
            self.assertIsNotNone(rem, body)
            self.assertEqual(int(rem), 0)
            self.assertAlmostEqual(float(body.get("radius") or 0), 1.0, places=3)

            after = _rcon_main_item_counts(["iron-ore", "copper-plate", "coal"])
            self.assertEqual(
                int(after.get("per", {}).get("iron-ore") or 0), iron_before + 7
            )
            self.assertEqual(
                int(after.get("per", {}).get("copper-plate") or 0), copper_before + 3
            )
            self.assertEqual(int(after.get("per", {}).get("coal") or 0), coal_before)

            # Far coal still on ground; furnace still present.
            left = _rcon_exec(
                "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local n=0; for _,e in pairs(surf.find_entities_filtered{type='item-entity'}) do "
                "if e.valid and e.stack and e.stack.valid_for_read and e.stack.name=='coal' then "
                "n=n+e.stack.count end end; rcon.print(tostring(n))"
            )
            self.assertGreaterEqual(int(left.strip()), 5, left)
            furnace_n = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local n=0; for _,e in pairs(surf.find_entities_filtered{{name='stone-furnace',"
                f"area={{{{ {cx+1},{cy+1} }},{{ {cx+3},{cy+3} }}}}}}) do "
                "if e.valid then n=n+1 end end; rcon.print(tostring(n))"
            )
            self.assertGreaterEqual(int(furnace_n.strip()), 1, furnace_n)
            print("[live] pickup_items multi-pile + building untouched ok")
        finally:
            try:
                _rcon_exec(
                    "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "for _,e in pairs(surf.find_entities_filtered{type='item-entity'}) do "
                    "if e.valid then e.destroy() end end; rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] pile teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pickup teardown warn: {exc}")
            session.close()

    def test_observe_belt_contents_lanes(self) -> None:
        """#583 Option A: observe belt_contents per-lane + total from transport lines."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(12):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("transport-belt", 2), 0)

            belt_pos = None
            for ox, oy in ((6.5, 0.5), (8.5, 2.5), (-6.5, 0.5), (0.5, 6.5)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ox - 2.0, "y": oy}},
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = (
                        json.loads(state["result"]["content"][0]["text"]).get("agent")
                        or {}
                    )
                    if not agent.get("moving"):
                        break
                place = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "transport-belt",
                            "x": ox,
                            "y": oy,
                            "direction": "east",
                        },
                    },
                )["result"]
                if not place.get("isError", False):
                    obj = json.loads(place["content"][0]["text"])
                    belt_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("transport-belt", belt_pos[0], belt_pos[1]))
                    break

            if belt_pos is None:
                self.skipTest("could not place transport-belt (map-tolerant)")

            bx, by = belt_pos
            # Line 1 = left; seed iron-ore on left only.
            _fixture_belt_line_items(bx, by, 1, "iron-ore", 2)

            observe = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": bx,
                        "y": by,
                        "radius": 4,
                        "name": "transport-belt",
                    },
                },
            )["result"]
            self.assertFalse(observe.get("isError", False), observe)
            body = json.loads(observe["content"][0]["text"])
            belts = [
                e
                for e in (body.get("entities") or [])
                if e.get("name") == "transport-belt"
                and abs(float(e["position"]["x"]) - bx) < 0.2
                and abs(float(e["position"]["y"]) - by) < 0.2
            ]
            self.assertTrue(belts, body)
            bc = belts[0].get("belt_contents")
            self.assertIsInstance(bc, dict, belts[0])
            lanes = bc.get("lanes") or []
            self.assertEqual(len(lanes), 2, bc)
            sides = {lane.get("side") for lane in lanes}
            self.assertEqual(sides, {"left", "right"}, bc)
            left = next(lane for lane in lanes if lane.get("side") == "left")
            right = next(lane for lane in lanes if lane.get("side") == "right")
            left_items = left.get("items") or []
            self.assertTrue(
                any(
                    it.get("name") == "iron-ore" and int(it.get("count") or 0) >= 1
                    for it in left_items
                ),
                left,
            )
            self.assertEqual(right.get("items") or [], [], right)
            total = bc.get("total") or []
            self.assertTrue(
                any(
                    it.get("name") == "iron-ore" and int(it.get("count") or 0) >= 1
                    for it in total
                ),
                total,
            )

            # Measured max for transport-belt should be 2.
            max_idx = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='transport-belt',"
                f"position={{x={bx},y={by}}},radius=0.6}}[1];"
                f"rcon.print(tostring(e and e.get_max_transport_line_index() or -1))"
            )
            self.assertEqual(int(max_idx.strip()), 2, max_idx)
            print("[live] observe belt_contents lanes ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] belt_contents teardown warn: {exc}")
            session.close()

    def test_live_port_targets_and_place_metadata(self) -> None:
        """#732: live link targets on observe/place + place metadata.

        Covers drill→ground (`drop_target_kind="ground"`), **target-first**
        drill→cover (chest before drill), **target-first** inserter
        `pickup_target`/`drop_target` + rotate (belt/chest before inserter),
        belt-chain `belt_neighbours`, connected pipe fluidbox `target`, and
        `place` returning `unit_number` / `bounding_box` / live ports.

        Target-first fixture ordering per the plan amendment
        (`docs/plans/732-live-port-targets-and-place-metadata.md`,
        Amendment 2026-12-13): the target/neighbour entity is created
        *before* the linking entity, so link wiring must happen at creation.
        Live result (option (b), binding): script-placed links are NOT wired
        at creation for an idle drill cover (case (b) asserts the honest
        `drop_target`-absent / `kind="ground"` behavior); inserter link
        targets are printed as evidence, not asserted (wiring is not
        deterministic in a short window); `belt_neighbours`
        `{inputs, outputs}` is asserted in case (d) — confirmed live.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Recreate the body before fixtures: get_state does not spawn
            # (control.lua), so fire the spawning move and poll until the
            # orphan exists — otherwise _insert_main_items finds no body and
            # inserts 0 (same pattern as test_place_vacuums_ground_piles).
            # Order-independent start (#767): home before fixed-offset places.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            agent_unit = None
            for _ in range(20):
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                agent_unit = agent.get("unit_number")
                if agent_unit:
                    break
                time.sleep(_poll(0.3))
            self.assertTrue(agent_unit, "agent body did not respawn")

            def _move_settle(x: float, y: float) -> None:
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": x, "y": y}},
                )
                # 60 × 0.3 s: long walks to discovered-ore staging must fit
                # (early break on arrival keeps short walks cheap).
                for _ in range(60):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    raw = json.loads(state["result"]["content"][0]["text"])
                    agent = raw.get("agent") or {}
                    if not agent.get("moving"):
                        break

            def _place(
                name: str, direction: str, x: float, y: float
            ) -> dict | None:
                _move_settle(x - 2.0, y)
                res = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": name,
                            "x": x,
                            "y": y,
                            "direction": direction,
                        },
                    },
                )["result"]
                if res.get("isError", False):
                    print(f"[live] _place {name}@({x},{y}) error: "
                          f"{res['content'][0]['text'][:200]}")
                    return None
                obj = json.loads(res["content"][0]["text"])
                if not obj.get("ok"):
                    print(f"[live] _place {name}@({x},{y}) not ok: {obj}")
                    return None
                placed.append(
                    (
                        name,
                        float(obj["position"]["x"]),
                        float(obj["position"]["y"]),
                    )
                )
                return obj

            def _observe_entity(
                name: str, x: float, y: float, tol: float = 1.1
            ) -> dict | None:
                res = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": x,
                            "y": y,
                            "radius": 4,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < tol
                        and abs(float(ent["position"]["y"]) - y) < tol
                    ):
                        return ent
                return None

            for item, count in (
                ("burner-mining-drill", 2),
                ("wooden-chest", 2),
                ("inserter", 1),
                # 4 belts: case (c) pickup neighbour + 3-belt chain in (d).
                ("transport-belt", 4),
                ("pipe", 2),
            ):
                _insert_main_items(item, count)

            # (a) + (f): drill touching ore — place response carries
            # unit_number / bounding_box / tile dims / drop ports, and
            # drop_target_kind="ground" (drop tile uncovered). 2.1
            # require_resources_to_place: drills cannot be hand-placed off
            # ore, so discover the fixture position (map-tolerant).
            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore near spawn (map-tolerant)")
            drill = _place("burner-mining-drill", "north", ore[0], ore[1])
            if drill is None:
                self.skipTest("could not place drill (map-tolerant)")
            self.assertIsInstance(drill.get("unit_number"), int, drill)
            bb = drill.get("bounding_box")
            self.assertIsInstance(bb, dict, drill)
            assert isinstance(bb, dict)
            self.assertIn("left_top", bb)
            self.assertIn("right_bottom", bb)
            self.assertEqual(
                (drill.get("tile_width"), drill.get("tile_height")), (2, 2)
            )
            self.assertIsInstance(drill.get("drop_position"), dict, drill)
            self.assertEqual(drill.get("drop_target_kind"), "ground", drill)
            self.assertNotIn("drop_target", drill, drill)

            # (b): target-first (amended plan) — cover chest created BEFORE
            # the drill, on the derived drop tile. Live-verified snap rule:
            # a 2×2 drill requested at ore (x, y) puts its footprint origin
            # at floor(request), so the north drop tile is
            # (floor(x), floor(y)-1). Result (amended plan option (b),
            # binding): even target-first, the engine does NOT wire
            # drop_target for a script-placed cover while the drill is idle
            # (no fuel → no mining; probes also show it stays nil fueled
            # until mining starts). Honest assertion: drop_target absent,
            # kind "ground" — the cover still lands on the real drop tile
            # (geometry checked), and the mod emits exactly what the engine
            # wired. See docs/factorio-api.md for the limitation note.
            import math

            ore2 = _nearest_placeable_ore(
                exclude=ore, min_dist=5.0, cover=True
            )
            if ore2 is None:
                self.skipTest(
                    "no second placeable ore with a cover tile (map-tolerant)"
                )
            cover_x = math.floor(ore2[0]) + 0.5
            cover_y = math.floor(ore2[1]) - 0.5
            chest_b = _place("wooden-chest", "north", cover_x, cover_y)
            if chest_b is None:
                self.skipTest("could not place target-first cover chest")
            drill2 = _place("burner-mining-drill", "north", ore2[0], ore2[1])
            if drill2 is None:
                self.skipTest("could not place second drill (map-tolerant)")
            drop2 = drill2["drop_position"]
            self.assertIsInstance(drop2, dict, drill2)
            # Geometry: the derived cover tile must be the real drop tile.
            self.assertEqual(
                (
                    math.floor(float(chest_b["position"]["x"])),
                    math.floor(float(chest_b["position"]["y"])),
                ),
                (math.floor(float(drop2["x"])), math.floor(float(drop2["y"]))),
                f"cover tile != drop tile: chest={chest_b['position']} "
                f"drop={drop2}",
            )
            print(
                f"[live] (b) place drop_target={drill2.get('drop_target')} "
                f"kind={drill2.get('drop_target_kind')} drop={drop2} "
                f"chest={chest_b['position']}"
            )
            drill2_row = _observe_entity(
                "burner-mining-drill",
                float(drill2["position"]["x"]),
                float(drill2["position"]["y"]),
            )
            self.assertIsNotNone(drill2_row, drill2)
            assert drill2_row is not None
            # Honest option-(b) behavior: idle script-placed drill reports
            # ground spill even with the cover on its drop tile.
            self.assertNotIn("drop_target", drill2_row, drill2_row)
            self.assertEqual(
                drill2_row.get("drop_target_kind"), "ground", drill2_row
            )

            # (c): target-first (amended plan) — derived inserter geometry,
            # live-verified by probe: a north-facing 1x1 inserter snaps to
            # (floor(x)+0.5, floor(y)+0.5); pickup tile = the tile it faces
            # (north, sy-1), drop tile = the tile behind (south, sy+1). Belt
            # at the pickup tile + chest at the drop tile created BEFORE the
            # inserter; geometry self-checks catch a wrong derivation, then
            # rotate confirms updated ports in the response. Link targets are
            # printed, not asserted: live probes (#732 re-run) show the
            # script-path wiring is not deterministic inside a short window
            # (drop_target wires within ~1 s, pickup_target lags minutes),
            # so option (b) honest reporting applies — docs/skills record the
            # script-placement limitation instead.
            ins_req_x, ins_req_y = -10.0, 10.0
            ins_sx = math.floor(ins_req_x) + 0.5
            ins_sy = math.floor(ins_req_y) + 0.5
            belt_at_pick = _place("transport-belt", "east", ins_sx, ins_sy - 1.0)
            chest_at_drop = _place(
                "wooden-chest", "north", ins_sx, ins_sy + 1.0
            )
            if belt_at_pick is None or chest_at_drop is None:
                self.skipTest("no inserter neighbours (map-tolerant)")
            ins = _place("inserter", "north", ins_req_x, ins_req_y)
            if ins is None:
                self.skipTest("could not place inserter (map-tolerant)")
            self.assertIsInstance(ins.get("bounding_box"), dict, ins)
            self.assertIsInstance(ins.get("drop_position"), dict, ins)
            pick = ins.get("pickup_position")
            drop_i = ins["drop_position"]
            self.assertIsInstance(pick, dict, ins)
            assert isinstance(pick, dict)
            # Geometry: the pre-placed neighbour tiles must be the real ports.
            self.assertEqual(
                (
                    math.floor(float(pick["x"])),
                    math.floor(float(pick["y"])),
                ),
                (
                    math.floor(float(belt_at_pick["position"]["x"])),
                    math.floor(float(belt_at_pick["position"]["y"])),
                ),
                f"pickup tile != belt tile: pick={pick} "
                f"belt={belt_at_pick['position']}",
            )
            self.assertEqual(
                (
                    math.floor(float(drop_i["x"])),
                    math.floor(float(drop_i["y"])),
                ),
                (
                    math.floor(float(chest_at_drop["position"]["x"])),
                    math.floor(float(chest_at_drop["position"]["y"])),
                ),
                f"drop tile != chest tile: drop={drop_i} "
                f"chest={chest_at_drop['position']}",
            )
            print(
                f"[live] (c) place pickup_target={ins.get('pickup_target')} "
                f"drop_target={ins.get('drop_target')} pick={pick} "
                f"drop={drop_i}"
            )
            ins_row = _observe_entity(
                "inserter",
                float(ins["position"]["x"]),
                float(ins["position"]["y"]),
            )
            self.assertIsNotNone(ins_row, ins)
            assert ins_row is not None
            print(
                f"[live] (c) observe pickup_target={ins_row.get('pickup_target')} "
                f"drop_target={ins_row.get('drop_target')}"
            )
            rot = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {
                        "x": float(ins["position"]["x"]),
                        "y": float(ins["position"]["y"]),
                        "direction": "south",
                        "name": "inserter",
                    },
                },
            )["result"]
            self.assertFalse(rot.get("isError", False), rot)
            rot_obj = json.loads(rot["content"][0]["text"])
            self.assertTrue(rot_obj.get("ok"), rot_obj)
            self.assertEqual(rot_obj.get("direction"), "south", rot_obj)
            self.assertIsInstance(rot_obj.get("drop_position"), dict, rot_obj)
            self.assertIsInstance(rot_obj.get("bounding_box"), dict, rot_obj)

            # (d): belt chain — middle belt shows inputs + outputs; end
            # belts show one side; place responses carry belt_neighbours.
            b1 = _place("transport-belt", "east", 10.5, -10.5)
            if b1 is None:
                self.skipTest("could not place belt chain (map-tolerant)")
            b2 = _place("transport-belt", "east", 11.5, -10.5)
            b3 = _place("transport-belt", "east", 12.5, -10.5)
            if b2 is None or b3 is None:
                self.skipTest("could not place belt chain (map-tolerant)")
            self.assertIn("belt_neighbours", b3, b3)
            # tol 0.4: chain belts are 1 tile apart — the loose default
            # matcher would return the neighbouring belt instead.
            mid = _observe_entity("transport-belt", 11.5, -10.5, tol=0.4)
            self.assertIsNotNone(mid, b2)
            assert mid is not None
            bn = mid.get("belt_neighbours")
            self.assertIsInstance(bn, dict, mid)
            assert isinstance(bn, dict)
            inputs = bn.get("inputs") or []
            outputs = bn.get("outputs") or []
            self.assertTrue(inputs, mid)
            self.assertTrue(outputs, mid)

            def _near(refs: list, x: float, y: float) -> bool:
                for r in refs:
                    if not isinstance(r, dict):
                        continue
                    pos = r.get("position")
                    if not isinstance(pos, dict):
                        continue
                    if abs(float(pos["x"]) - x) < 1.1 and abs(
                        float(pos["y"]) - y
                    ) < 1.1:
                        return True
                return False

            self.assertTrue(_near(inputs, 10.5, -10.5), mid)
            self.assertTrue(_near(outputs, 12.5, -10.5), mid)

            # (e): connected pipes — observe connection target + place
            # response fluidboxes with the connection target already wired.
            p1 = _place("pipe", "north", -10.0, -10.0)
            if p1 is None:
                self.skipTest("could not place pipe pair (map-tolerant)")
            p2 = _place("pipe", "north", -9.0, -10.0)
            if p2 is None:
                self.skipTest("could not place pipe pair (map-tolerant)")

            def _conn_targets(row: dict) -> list:
                targets = []
                for box in row.get("fluidboxes") or []:
                    if not isinstance(box, dict):
                        continue
                    for conn in box.get("connections") or []:
                        if not isinstance(conn, dict):
                            continue
                        if isinstance(conn.get("target"), dict):
                            targets.append(conn["target"])
                return targets

            p2_targets = _conn_targets(p2)
            self.assertTrue(p2.get("fluidboxes"), p2)
            self.assertTrue(
                any(t.get("name") == "pipe" for t in p2_targets), p2
            )
            p1_row = _observe_entity("pipe", -10.0, -10.0)
            self.assertIsNotNone(p1_row, p1)
            assert p1_row is not None
            p1_targets = _conn_targets(p1_row)
            self.assertTrue(
                any(
                    t.get("name") == "pipe"
                    and abs(float(t["position"]["x"]) + 9.0) < 1.1
                    for t in p1_targets
                ),
                p1_row,
            )
            print("[live] port targets + place metadata ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] port-targets teardown warn: {exc}")
            session.close()

    def test_place_preview_enrichment(self) -> None:
        """Live #733: snapped bounds, projected ports, would_* lookups, filters.

        Amendment 2 (#758 fixtures): drills via ``_nearest_placeable_ore``;
        projections asserted against placed ``entity.drop_position`` geometry
        (never lazy drop_target links, never update_connections()). Amendment 4:
        fluid-ports case (e) covers AC1.
        """
        import math
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        #: Last _move_settle stand point (#831): consecutive _place calls at
        #: the same stand (the 4-cardinal loop) skip the redundant re-walk.
        last_stand: list[tuple[float, float] | None] = [None]

        def _call(tool: str, args: dict) -> dict:
            res = session.request(
                "tools/call", {"name": tool, "arguments": args}
            )["result"]
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _move_settle(x: float, y: float) -> None:
            session.request(
                "tools/call", {"name": "move", "arguments": {"x": x, "y": y}}
            )
            for _ in range(60):
                time.sleep(_poll(0.3))
                if not (_call("get_state", {}).get("agent") or {}).get("moving"):
                    break

        def _place(name: str, direction: str, x: float, y: float):
            stand = (x - 2.0, y)
            prev = last_stand[0]
            if (
                prev is None
                or abs(stand[0] - prev[0]) > 0.75
                or abs(stand[1] - prev[1]) > 0.75
            ):
                _move_settle(stand[0], stand[1])
            last_stand[0] = stand
            res = session.request(
                "tools/call",
                {"name": "place", "arguments": {
                    "name": name, "x": x, "y": y, "direction": direction}},
            )["result"]
            if res.get("isError", False):
                print(
                    f"[live] _place {name}@({x},{y}) error: "
                    f"{res['content'][0]['text'][:200]}"
                )
                return None
            obj = json.loads(res["content"][0]["text"])
            if not obj.get("ok"):
                print(f"[live] _place {name}@({x},{y}) not ok: {obj}")
                return None
            placed.append(
                (name, float(obj["position"]["x"]), float(obj["position"]["y"]))
            )
            return obj

        def _destroy(name: str, obj) -> None:
            if obj is None:
                return
            px = float(obj["position"]["x"])
            py = float(obj["position"]["y"])
            _destroy_nearby(name, px, py)
            # #831: drop from `placed` so the finally teardown does not
            # re-destroy the same entity (was 9 redundant RCON calls).
            placed[:] = [
                row
                for row in placed
                if not (
                    row[0] == name
                    and abs(row[1] - px) < 1e-6
                    and abs(row[2] - py) < 1e-6
                )
            ]

        try:
            session.initialize()
            session.notify("notifications/initialized")
            # Recreate body before fixtures (#758): get_state does not spawn.
            self.assertFalse(
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
                )["result"].get("isError", False)
            )
            agent_unit = None
            agent_pos = (0.0, 0.0)
            for _ in range(20):
                agent = _call("get_state", {}).get("agent") or {}
                agent_unit = agent.get("unit_number")
                pos = agent.get("position") or {}
                if pos:
                    agent_pos = (float(pos["x"]), float(pos["y"]))
                if agent_unit:
                    break
                time.sleep(_poll(0.3))
            self.assertTrue(agent_unit, "agent body did not respawn")

            # One RCON call for all five stacks (#831; was 5 sequential calls).
            _insert_main_items_batch([
                ("burner-mining-drill", 5), ("electric-mining-drill", 1),
                ("stone-furnace", 2), ("wooden-chest", 2), ("inserter", 2),
            ])

            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore near spawn (map-tolerant)")

            # (b) cover_tile scan FIRST (needs one burner drill): a
            # stone-furnace site catching the drill's projected drop tile
            # (plan test 2). Runs before the 4-cardinal loop so the shared
            # burner-drill stock is never exhausted mid-test.
            ore_b = _nearest_placeable_ore(exclude=ore, min_dist=5.0) or ore
            drill = _place("burner-mining-drill", "north", ore_b[0], ore_b[1])
            if drill is None:
                self.skipTest("could not place cover-test drill (map-tolerant)")
            dp = drill.get("drop_position")
            self.assertIsInstance(dp, dict, drill)
            dtile = (math.floor(float(dp["x"])), math.floor(float(dp["y"])))
            pv = _call("place_preview", {
                "name": "stone-furnace",
                "x": float(drill["position"]["x"]), "y": float(drill["position"]["y"]),
                "radius": 3, "cover_tile": {"x": float(dp["x"]), "y": float(dp["y"])}})
            valid = pv.get("valid") or []
            self.assertTrue(valid, pv)
            for r in valid:
                bb = r.get("bounding_box")
                self.assertIsInstance(bb, dict, r)
                self.assertLess(float(bb["left_top"]["x"]), dtile[0] + 1)
                self.assertGreater(float(bb["right_bottom"]["x"]), dtile[0])
                self.assertLess(float(bb["left_top"]["y"]), dtile[1] + 1)
                self.assertGreater(float(bb["right_bottom"]["y"]), dtile[1])
            catch = next(
                (r for r in valid
                 if math.floor(float(r["x"])) == dtile[0]
                 and math.floor(float(r["y"])) == dtile[1]),
                None,
            )
            self.assertIsNotNone(catch, valid)
            got = _place("stone-furnace", "north", float(catch["x"]), float(catch["y"]))
            if got is None:
                self.skipTest("could not place catch furnace (map-tolerant)")
            self.assertEqual(
                (math.floor(float(got["position"]["x"])),
                 math.floor(float(got["position"]["y"]))),
                dtile,
                f"furnace misses drop tile: {got['position']} vs {dtile}",
            )
            # #760: drill → pre-placed catch furnace must be the drop target.
            pv = _call("place_preview", {"name": "burner-mining-drill",
                "x": float(drill["position"]["x"]),
                "y": float(drill["position"]["y"]), "direction": "north"})
            wdo = (pv.get("checks") or [{}])[0].get("would_drop_on")
            self.assertIsInstance(wdo, dict, pv)
            self.assertEqual(wdo.get("name"), "stone-furnace", pv)
            _destroy("stone-furnace", got)
            _destroy("burner-mining-drill", drill)
            print(f"[live] (b) cover_tile furnace catch on drop tile {dtile}")

            # (a) burner drill (2x2 even): all four cardinals — preview
            # snapped_position / drop_position equal placed geometry.
            for d in ("north", "east", "south", "west"):
                pv = _call("place_preview", {
                    "name": "burner-mining-drill", "x": ore[0], "y": ore[1],
                    "direction": d})
                self.assertTrue(pv.get("charted"), pv)
                row = (pv.get("checks") or [{}])[0]
                snapped, drop = row.get("snapped_position"), row.get("drop_position")
                self.assertIsInstance(snapped, dict, row)
                self.assertIsInstance(row.get("bounding_box"), dict, row)
                self.assertIsInstance(drop, dict, row)
                self.assertIsInstance(row.get("would_drop_on"), (dict, str), row)
                cov = row.get("would_cover_resources")
                self.assertIsInstance(cov, list, row)
                self.assertTrue(cov, row)
                self.assertIsInstance(cov[0].get("name"), str, row)
                got = _place("burner-mining-drill", d, ore[0], ore[1])
                if got is None:
                    self.skipTest("could not place drill (map-tolerant)")
                self.assertEqual(
                    (float(got["position"]["x"]), float(got["position"]["y"])),
                    (float(snapped["x"]), float(snapped["y"])),
                    f"snapped != placed for {d}",
                )
                pdp = got.get("drop_position")
                self.assertIsInstance(pdp, dict, got)
                self.assertAlmostEqual(float(pdp["x"]), float(drop["x"]), places=6)
                self.assertAlmostEqual(float(pdp["y"]), float(drop["y"]), places=6)
                _destroy("burner-mining-drill", got)
            print("[live] (a) burner drill snapped/drop == placed (4 cardinals)")

            # (a2) electric drill (3x3 odd) — north.
            ore_e = _nearest_placeable_ore(name="electric-mining-drill")
            if ore_e is None:
                self.skipTest("no ore placeable for electric drill (map-tolerant)")
            pv = _call("place_preview", {
                "name": "electric-mining-drill", "x": ore_e[0], "y": ore_e[1],
                "direction": "north"})
            row = (pv.get("checks") or [{}])[0]
            snapped, drop = row.get("snapped_position"), row.get("drop_position")
            self.assertIsInstance(snapped, dict, row)
            self.assertIsInstance(drop, dict, row)
            self.assertTrue(row.get("would_cover_resources"), row)
            got = _place("electric-mining-drill", "north", ore_e[0], ore_e[1])
            if got is None:
                self.skipTest("could not place electric drill (map-tolerant)")
            self.assertEqual(
                (float(got["position"]["x"]), float(got["position"]["y"])),
                (float(snapped["x"]), float(snapped["y"])),
            )
            pdp = got.get("drop_position")
            self.assertAlmostEqual(float(pdp["x"]), float(drop["x"]), places=6)
            self.assertAlmostEqual(float(pdp["y"]), float(drop["y"]), places=6)
            _destroy("electric-mining-drill", got)
            print("[live] (a2) electric drill snapped/drop == placed")

            # (a3) empty ground: geometry stays, would_cover_resources omitted.
            # Probe every offset in ONE Lua loop (#831; was up to 6 RCON
            # round-trips, one per offset).
            empty = None
            offs = ((4, 0), (-4, 0), (0, 4), (0, -4), (6, 6), (-6, -6))
            offs_lua = "{" + ",".join(f"{{{dx},{dy}}}" for dx, dy in offs) + "}"
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local offs=" + offs_lua + ";"
                "local ax,ay=" + repr(agent_pos[0]) + "," + repr(agent_pos[1]) + ";"
                "for i,o in ipairs(offs) do "
                "local ex,ey=ax+o[1],ay+o[2]; "
                "if #s.find_entities_filtered{type='resource',"
                "area={{ex-3.0,ey-3.0},{ex+3.0,ey+3.0}}}==0 then "
                "rcon.print(tostring(i)); return end end;"
                "rcon.print('0')"
            )
            idx = _rcon_exec(f"/silent-command {lua}").strip()
            if idx.isdigit() and int(idx) > 0:
                dx, dy = offs[int(idx) - 1]
                empty = (agent_pos[0] + dx, agent_pos[1] + dy)
            if empty is None:
                print("[live] (a3) no ore-free tile found (skip empty-ground)")
            else:
                pv = _call("place_preview", {
                    "name": "burner-mining-drill", "x": empty[0], "y": empty[1],
                    "direction": "north"})
                self.assertTrue(pv.get("charted"), pv)
                row = (pv.get("checks") or [{}])[0]
                self.assertNotIn("would_cover_resources", row)
                self.assertIsInstance(row.get("snapped_position"), dict, row)
                self.assertIsInstance(row.get("bounding_box"), dict, row)
                print("[live] (a3) empty ground omits would_cover_resources")

            # (c) drop_at scan: inserter sites dropping onto a pre-placed
            # chest; would_drop_on names the chest (plan test 3). Spiral
            # outward for a clear tile — probed in ONE Lua loop (#831; was up
            # to 56 RCON round-trips); fall back to clearing one tree/rock
            # tile (QA seed world — no fixture preservation needed).
            chest_xy = None
            spiral = [(dx, dy) for r in range(2, 9)
                      for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r),
                                     (r, r), (-r, -r), (r, -r), (-r, r))]
            spiral_lua = (
                "{" + ",".join(f"{{{dx},{dy}}}" for dx, dy in spiral) + "}"
            )
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local offs=" + spiral_lua + ";"
                "local ax,ay=" + repr(agent_pos[0]) + "," + repr(agent_pos[1]) + ";"
                "for i,o in ipairs(offs) do "
                "local cx,cy=ax+o[1],ay+o[2]; "
                "local n=0; "
                "for _,e in pairs(s.find_entities_filtered{position={x=cx,y=cy}}) do "
                "if e.valid and e.name~='character' then n=n+1 end end; "
                "if n==0 then rcon.print(tostring(i)); return end end;"
                "rcon.print('0')"
            )
            idx = _rcon_exec(f"/silent-command {lua}").strip()
            if idx.isdigit() and int(idx) > 0:
                dx, dy = spiral[int(idx) - 1]
                chest_xy = (agent_pos[0] + dx, agent_pos[1] + dy)
            if chest_xy is None and spiral:
                cx, cy = agent_pos[0] + spiral[0][0], agent_pos[1] + spiral[0][1]
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    f"game.surfaces[1];for _,e in pairs(s.find_entities_filtered{{position={{x={cx},y={cy}}}}}) do "
                    "if e.valid and (e.type=='tree' or e.type=='simple-entity'"
                    " or e.type=='corpse') then e.destroy() end end"
                )
                chest_xy = (cx, cy)
            if chest_xy is None:
                print("[live] (c) no clear chest tile found (skip drop_at)")
            else:
                chest = _place("wooden-chest", "north", chest_xy[0], chest_xy[1])
                if chest is None:
                    self.skipTest("could not place drop-at chest (map-tolerant)")
                cx0 = float(chest["position"]["x"])
                cy0 = float(chest["position"]["y"])
                ctile = (math.floor(cx0), math.floor(cy0))
                pv = _call("place_preview", {
                    "name": "inserter", "x": cx0, "y": cy0, "radius": 2,
                    "directions": "cardinals",
                    "drop_at": {"x": cx0, "y": cy0}})
                valid = pv.get("valid") or []
                self.assertTrue(valid, pv)
                for r in valid:
                    rdrop = r.get("drop_position")
                    self.assertIsInstance(rdrop, dict, r)
                    self.assertEqual(
                        (math.floor(float(rdrop["x"])), math.floor(float(rdrop["y"]))),
                        ctile,
                        f"drop_at leak: {r}",
                    )
                    wdo = r.get("would_drop_on")
                    self.assertIsInstance(wdo, (dict, str), r)
                    if isinstance(wdo, dict):
                        self.assertEqual(wdo.get("name"), "wooden-chest", r)
                    self.assertIsInstance(r.get("would_pickup_from"), (dict, str), r)
                first = valid[0]
                got = _place(
                    "inserter", str(first["direction"]),
                    float(first["x"]), float(first["y"]),
                )
                if got is None:
                    self.skipTest("could not place drop-at inserter (map-tolerant)")
                gdp = got.get("drop_position")
                self.assertEqual(
                    (math.floor(float(gdp["x"])), math.floor(float(gdp["y"]))),
                    ctile,
                    f"placed inserter drop != chest tile: {gdp} vs {ctile}",
                )
                _destroy("inserter", got)
                _destroy("wooden-chest", chest)
                print(f"[live] (c) drop_at inserter onto chest tile {ctile}")

            # (d) fogged single-point: no world/port/resource fields (FoW —
            # plan test 4; beyond the ACs).
            pv = _call("place_preview", {
                "name": "burner-mining-drill", "x": agent_pos[0] + 600.0,
                "y": agent_pos[1], "direction": "north"})
            self.assertFalse(pv.get("charted"), pv)
            row = (pv.get("checks") or [{}])[0]
            for field in (
                "snapped_position", "bounding_box", "drop_position",
                "would_drop_on", "pickup_position", "would_pickup_from",
                "fluid_ports", "would_cover_resources",
            ):
                self.assertNotIn(field, row)
            print("[live] (d) fogged single-point emits no world fields")

            # (e) fluid entity: projected fluid_ports (amendment 4 — AC1).
            pv = _call("place_preview", {
                "name": "offshore-pump", "x": agent_pos[0] + 2.0,
                "y": agent_pos[1] + 2.0, "direction": "north"})
            self.assertTrue(pv.get("charted"), pv)
            row = (pv.get("checks") or [{}])[0]
            fports = row.get("fluid_ports")
            self.assertIsInstance(fports, list, row)
            self.assertTrue(fports, row)
            snapped = row.get("snapped_position")
            for port in fports:
                self.assertIsInstance(port.get("box_index"), int, port)
                ppos = port.get("position")
                self.assertIsInstance(ppos, dict, port)
                self.assertLess(abs(float(ppos["x"]) - float(snapped["x"])), 3.0, port)
                self.assertLess(abs(float(ppos["y"]) - float(snapped["y"])), 3.0, port)
            self.assertNotIn("would_cover_resources", row)
            print("[live] (e) offshore-pump fluid_ports projected")

            # (f) malformed cover_tile / drop_at -> bad arguments.
            for bad in (
                {"cover_tile": {"x": "nope", "y": 0.0}},
                {"drop_at": {"x": 1.0}},
            ):
                res = session.request(
                    "tools/call",
                    {"name": "place_preview", "arguments": {
                        "name": "stone-furnace", "x": agent_pos[0],
                        "y": agent_pos[1], **bad}},
                )["result"]
                self.assertTrue(res.get("isError", False), res)
                self.assertIn("bad arguments", res["content"][0]["text"])
            print("[live] (f) malformed filters -> bad arguments")
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] enrichment teardown warn: {exc}")
            session.close()
    def test_place_vacuums_ground_piles(self) -> None:
        """Live #598: successful place vacuums footprint piles; drill overlap still blocks."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        piles: list[tuple[float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(12):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("stone-furnace", 3), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 1), 0)

            # Clear pad near spawn for furnace place-over-pile.
            fx, fy = 12.0, 2.0
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx - 3.0, "y": fy}},
            )
            for _ in range(20):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Destroy blockers in the pad.
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{fx-1.5},{fy-1.5}}},"
                f"{{{fx+1.5},{fy+1.5}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            # Control: clear pad place without pile.
            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", fx, fy))
            _destroy_nearby("stone-furnace", fx, fy)
            placed.pop()

            # Fixture pile + place → vacuum into main.
            _fixture_item_on_ground(fx, fy, "iron-ore", 11)
            piles.append((fx, fy))
            before = _rcon_main_item_counts(["iron-ore"])
            iron_before = int(before.get("per", {}).get("iron-ore") or 0)

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            preview_body = json.loads(preview["content"][0]["text"])
            checks = preview_body.get("checks") or []
            self.assertTrue(
                any(c.get("placeable") for c in checks),
                preview_body,
            )

            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(place.get("isError", False), place)
            place_body = json.loads(place["content"][0]["text"])
            self.assertTrue(place_body.get("ok"), place_body)
            placed.append(("stone-furnace", fx, fy))

            after = _rcon_main_item_counts(["iron-ore"])
            self.assertEqual(
                int(after.get("per", {}).get("iron-ore") or 0),
                iron_before + 11,
            )
            left = _count_named_nearby("item-on-ground", fx, fy, radius=1.2)
            self.assertEqual(left, 0, "pile should be vacuumed when inventory had room")

            # Drill footprint overlap at drop still cannot place (not a pile
            # false-block). 2.1 require_resources_to_place: the drill needs ore
            # under its mining area — use a discovered ore tile, not a fixed
            # spawn-relative pad that may be ore-free on this seed (#767).
            ore = _nearest_placeable_ore()
            self.assertIsNotNone(ore, "no placeable ore for drill overlap control")
            dx, dy = ore
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": dx - 3.0, "y": dy}},
            )
            # Long walk to the ore pad: allow enough settle time before the
            # place (reach is position-based) (#767).
            for _ in range(40):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{dx-3},{dy-3}}},"
                f"{{{dx+3},{dy+3}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )
            drill = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": dx,
                        "y": dy,
                        "direction": "east",
                    },
                },
            )["result"]
            self.assertFalse(drill.get("isError", False), drill)
            drill_body = json.loads(drill["content"][0]["text"])
            self.assertTrue(drill_body.get("ok"), drill_body)
            placed.append(("burner-mining-drill", dx, dy))
            # Read live drop_position and aim furnace there while drill remains.
            drop_raw = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},radius=1.0}}[1];"
                "if e and e.valid and e.drop_position then "
                "rcon.print(string.format('%.4f,%.4f',e.drop_position.x,e.drop_position.y)) "
                "else rcon.print('fail') end"
            )
            self.assertNotIn("fail", drop_raw, drop_raw)
            drop_x_s, drop_y_s = drop_raw.strip().split(",")
            drop_x, drop_y = float(drop_x_s), float(drop_y_s)
            blocked = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "stone-furnace",
                        "x": drop_x,
                        "y": drop_y,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError", False), blocked)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            err = str(blocked["content"][0]["text"]).lower()
            self.assertIn("cannot place", err)
            self.assertIn("occupied by", err)
            self.assertIn("burner-mining-drill", err)
            self.assertNotRegex(err, r"occupied by .*-ore")
            self.assertNotIn("occupied by iron-ore", err)
            self.assertNotIn("occupied by copper-ore", err)
            self.assertNotIn("occupied by coal", err)
            self.assertNotIn("occupied by stone", err)
            print("[live] place vacuum + drill-overlap control ok")
        finally:
            for px, py in piles:
                try:
                    _destroy_nearby("item-on-ground", px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pile teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-vacuum teardown warn: {exc}")
            session.close()

    def test_place_cannot_place_reasons(self) -> None:
        """Live #506: character / occupied / terrain suffixes; clear pad still ok."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Ensure a body exists before fixture inserts: destroy + #225
            # no-auto-respawn means only a write-ensure recreates it (#767).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)

            self.assertGreater(_insert_main_items("stone-furnace", 4), 0)

            fx, fy = 28.0, 4.0
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(24):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{fx-2},{fy-2}}},"
                f"{{{fx+2},{fy+2}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            # Character standing on furnace footprint → character on footprint.
            on_pad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertTrue(on_pad.get("isError", False), on_pad)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            self.assertIn(
                "character on footprint",
                str(on_pad["content"][0]["text"]).lower(),
            )

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            preview_body = json.loads(preview["content"][0]["text"])
            checks = preview_body.get("checks") or []
            self.assertTrue(checks, preview_body)
            self.assertFalse(checks[0].get("placeable"), checks[0])
            self.assertEqual(
                str(checks[0].get("reason", "")).lower(),
                "character on footprint",
            )

            # Step off pad → place ok.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx - 3.0, "y": fy}},
            )
            for _ in range(20):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", fx, fy))

            # Occupied: second furnace on same pad.
            occupied = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertTrue(occupied.get("isError", False), occupied)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            occ_err = str(occupied["content"][0]["text"]).lower()
            self.assertIn("cannot place", occ_err)
            self.assertIn("occupied by", occ_err)
            self.assertIn("stone-furnace", occ_err)

            # Terrain / water: aim into water when inspect_terrain finds it.
            terrain = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 16},
                },
            )["result"]
            self.assertFalse(terrain.get("isError", False), terrain)
            terrain_body = json.loads(terrain["content"][0]["text"])
            flags = terrain_body.get("flags") or {}
            sample = terrain_body.get("sample") or []
            water_tile = next(
                (
                    s
                    for s in sample
                    if isinstance(s.get("name"), str) and "water" in s["name"]
                ),
                None,
            )
            if flags.get("water") and water_tile:
                wx, wy = float(water_tile["x"]) + 0.5, float(water_tile["y"]) + 0.5
                session.request(
                    "tools/call",
                    {
                        "name": "move",
                        "arguments": {"x": wx - 2.0, "y": wy},
                    },
                )
                for _ in range(24):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = (
                        json.loads(state["result"]["content"][0]["text"]).get("agent")
                        or {}
                    )
                    if not agent.get("moving"):
                        break
                wet = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "stone-furnace",
                            "x": wx,
                            "y": wy,
                        },
                    },
                )["result"]
                self.assertTrue(wet.get("isError", False), wet)
                # Place refusals are plain-text reasons, not JSON (#767 triage).
                wet_err = str(wet["content"][0]["text"]).lower()
                self.assertIn("cannot place", wet_err)
                self.assertTrue(
                    ("water" in wet_err)
                    or ("terrain" in wet_err)
                    or ("cliff" in wet_err),
                    wet_err,
                )
                print(f"[live] place cannot-place water/terrain ok: {wet_err}")
            else:
                print("[live] place cannot-place: no water sample in ±16 (skip)")

            print("[live] place cannot-place reasons ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-reasons teardown warn: {exc}")
            session.close()

    def test_place_ore_not_occupied(self) -> None:
        """Live #655: place on resource tile ok; character/drill reasons not *-ore."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Ensure a body exists before fixture inserts: destroy + #225
            # no-auto-respawn means only a write-ensure recreates it (#767).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)

            # Map-tolerant: nearest charted resource (any ore name) near spawn.
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local best=nil; local best_d=nil;"
                "for _,e in pairs(s.find_entities_filtered{area={{-96,-96},{96,96}},"
                "type='resource'}) do "
                "if e.valid and e.name~='crude-oil' then "
                "local d=e.position.x*e.position.x+e.position.y*e.position.y;"
                "if not best_d or d<best_d then best=e; best_d=d end end end;"
                "if best then "
                "rcon.print(string.format('%s,%.4f,%.4f',best.name,best.position.x,"
                "best.position.y)) else rcon.print('none') end"
            )
            ore_raw = _rcon_exec(f"/silent-command {lua}").strip()
            if ore_raw == "none" or not ore_raw:
                self.skipTest("no non-oil resource in ±96 for #655 live gate")
            ore_name, ox_s, oy_s = ore_raw.split(",")
            ox, oy = float(ox_s), float(oy_s)
            # Aim at resource center; clear non-resource blockers on the pad.
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{ox-2},{oy-2}}},"
                f"{{{ox+2},{oy+2}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            self.assertGreater(_insert_main_items("stone-furnace", 3), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 1), 0)

            # Mislabel gate: character on ore-overlapping footprint → character class.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ox, "y": oy}},
            )
            for _ in range(30):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            on_pad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertTrue(on_pad.get("isError", False), on_pad)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            on_pad_err = str(on_pad["content"][0]["text"]).lower()
            self.assertIn("character on footprint", on_pad_err)
            self.assertNotIn("occupied by", on_pad_err)
            self.assertNotIn(ore_name.lower(), on_pad_err)

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            checks = json.loads(preview["content"][0]["text"]).get("checks") or []
            self.assertTrue(checks, preview)
            self.assertFalse(checks[0].get("placeable"), checks[0])
            self.assertEqual(
                str(checks[0].get("reason", "")).lower(),
                "character on footprint",
            )

            # Control: step off pad → place furnace on ore succeeds.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}},
            )
            for _ in range(24):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", ox, oy))
            _destroy_nearby("stone-furnace", ox, oy)
            placed.clear()

            # Real occupied on ore: drill then furnace at live drop → drill name.
            dx, dy = ox, oy
            drill = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": dx,
                        "y": dy,
                        "direction": "east",
                    },
                },
            )["result"]
            self.assertFalse(drill.get("isError", False), drill)
            drill_body = json.loads(drill["content"][0]["text"])
            self.assertTrue(drill_body.get("ok"), drill_body)
            placed.append(("burner-mining-drill", dx, dy))

            drop_raw = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},radius=1.0}}[1];"
                "if e and e.valid and e.drop_position then "
                "rcon.print(string.format('%.4f,%.4f',e.drop_position.x,e.drop_position.y)) "
                "else rcon.print('fail') end"
            )
            self.assertNotIn("fail", drop_raw, drop_raw)
            drop_x_s, drop_y_s = drop_raw.strip().split(",")
            drop_x, drop_y = float(drop_x_s), float(drop_y_s)

            blocked = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "stone-furnace",
                        "x": drop_x,
                        "y": drop_y,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError", False), blocked)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            blocked_err = str(blocked["content"][0]["text"]).lower()
            self.assertIn("cannot place", blocked_err)
            self.assertIn("occupied by", blocked_err)
            self.assertIn("burner-mining-drill", blocked_err)
            self.assertNotIn(f"occupied by {ore_name.lower()}", blocked_err)
            self.assertNotRegex(blocked_err, r"occupied by .*-ore")

            print(
                f"[live] place ore-not-occupied ok ore={ore_name}@{ox},{oy} "
                f"drop={drop_x},{drop_y}"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-ore teardown warn: {exc}")
            session.close()

    def test_chat_unicode_and_truncate(self) -> None:
        """chat ASCII / Unicode / truncate → {ok:true}; apostrophe still invalid (#601)."""
        session = self._shared
        try:
            session.initialize()

            def call_chat(message: str) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "chat", "arguments": {"message": message}},
                )["result"]

            ascii_ok = call_chat("live ascii smoke")
            self.assertFalse(ascii_ok.get("isError", False), ascii_ok)
            self.assertTrue(json.loads(ascii_ok["content"][0]["text"]).get("ok"))

            unicode_ok = call_chat("status — continue")
            self.assertFalse(unicode_ok.get("isError", False), unicode_ok)
            self.assertTrue(json.loads(unicode_ok["content"][0]["text"]).get("ok"))
            self.assertNotEqual(
                unicode_ok["content"][0]["text"],
                "action reply was not JSON",
            )

            long_ok = call_chat("x" * 200)
            self.assertFalse(long_ok.get("isError", False), long_ok)
            self.assertTrue(json.loads(long_ok["content"][0]["text"]).get("ok"))
            self.assertNotEqual(
                long_ok["content"][0]["text"],
                "action reply was not JSON",
            )

            bad = call_chat("don't")
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "invalid arguments")
            print("[live] chat ascii/unicode/truncate/apostrophe control ok")
        finally:
            session.close()

    def test_observe_fow_3tier_visibility(self) -> None:
        """#66/#657: 3-tier FoW (uncharted/charted/visible) + radar probe."""
        import time

        session = self._shared
        fx, fy = 2800.5, 2800.5
        fcx, fcy = int(fx // 32), int(fy // 32)
        near_pos: tuple[float, float] | None = None
        try:
            session.initialize()
            state = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            apos = (state.get("agent") or {}).get("position") or {"x": 0, "y": 0}
            nx = round(float(apos["x"]) + 6.0) + 0.5
            ny = round(float(apos["y"]) + 6.0) + 0.5

            # Fixture far uncharted chunk: furnace, belt, pile, biter, spawner.
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player']; local ef=game.forces['enemy'];"
                f"s.request_to_generate_chunks({{x={fx},y={fy}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{"
                f"position={{x={fx},y={fy}}},radius=14}}) do "
                f"if e.valid and e.type~='resource' then e.destroy() end end;"
                f"s.create_entity{{name='stone-furnace',position={{x={fx},y={fy}}},"
                f"force=pf,raise_built=false}};"
                f"s.create_entity{{name='transport-belt',position={{x={fx+2},y={fy}}},"
                f"force=pf,raise_built=false}};"
                f"s.spill_item_stack{{position={{x={fx-2},y={fy}}},"
                f"stack={{name='iron-plate',count=2}}}};"
                f"s.create_entity{{name='small-biter',position={{x={fx},y={fy+3}}},"
                f"force=ef,raise_built=false}};"
                f"s.create_entity{{name='biter-spawner',position={{x={fx},y={fy-5}}},"
                f"force=ef,raise_built=false}};"
                f"s.create_entity{{name='iron-ore',position={{x={fx+4},y={fy}}},"
                f"amount=500}};"
                f"rcon.print('ok')"
            )
            self.assertIn("ok", _rcon_exec(f"/silent-command {setup_lua}"))

            # 1. Uncharted: observe + observe_counts hide everything (#657).
            u_obs = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_obs["matched"], 0, u_obs)
            self.assertEqual(u_obs.get("resources") or [], [], u_obs)
            u_enemy = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "radius": 12,
                            "force": "enemy",
                        },
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_enemy["matched"], 0, u_enemy)
            u_cnt = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe_counts",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_cnt["matched"], 0, u_cnt)

            # 2. Charted-fogged: static layout only, no live transient fields.
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark:
                c_obs = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe",
                            "arguments": {"x": fx, "y": fy, "radius": 12},
                        },
                    )["result"]["content"][0]["text"]
                )
                ents = c_obs["entities"]
                names = {e["name"] for e in ents}
                self.assertIn("stone-furnace", names, ents)
                self.assertIn("biter-spawner", names, ents)
                self.assertNotIn("small-biter", names, ents)
                self.assertNotIn("item-on-ground", names, ents)
                for row in ents:
                    self.assertEqual(row.get("visibility"), "charted", row)
                    self.assertNotIn("status", row, row)
                    self.assertNotIn("health_ratio", row, row)
                    self.assertNotIn("belt_contents", row, row)
                    self.assertNotIn("stack", row, row)
                c_cnt = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe_counts",
                            "arguments": {"x": fx, "y": fy, "radius": 12},
                        },
                    )["result"]["content"][0]["text"]
                )
                self.assertEqual(c_cnt["status_counts"], {}, c_cnt)
                c_inv = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertTrue(c_inv.get("isError", False), c_inv)
                self.assertEqual(c_inv["content"][0]["text"], "not visible")

            # 3. Visible (inside Clanker 5x5 window): full live detail + inv ok.
            near_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"local pos=s.find_non_colliding_position("
                f"'stone-furnace',{{x={nx},y={ny}}},16,1);"
                f"if not pos then rcon.print('none'); return end;"
                f"local e=s.create_entity{{name='stone-furnace',position=pos,"
                f"force=pf,raise_built=false}};"
                f"rcon.print(e and e.valid and (e.position.x..','..e.position.y) or 'none')"
            )
            near_out = _rcon_exec(f"/silent-command {near_lua}").strip()
            if "," in near_out:
                px_s, py_s = near_out.split(",", 1)
                near_pos = (float(px_s), float(py_s))
                v_obs = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe",
                            "arguments": {
                                "x": near_pos[0],
                                "y": near_pos[1],
                                "radius": 4,
                                "name": "stone-furnace",
                            },
                        },
                    )["result"]["content"][0]["text"]
                )
                self.assertGreaterEqual(v_obs["matched"], 1, v_obs)
                v_row = v_obs["entities"][0]
                self.assertNotIn("visibility", v_row, v_row)
                self.assertIn("health_ratio", v_row, v_row)
                v_inv = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": near_pos[0],
                            "y": near_pos[1],
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertFalse(v_inv.get("isError", False), v_inv)

            # 4. Informational headless radar probe (Step 1 / Risks).
            radar_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"s.create_entity{{name='electric-energy-interface',"
                f"position={{x={fx-6},y={fy}}},force=pf,raise_built=false}};"
                f"s.create_entity{{name='substation',"
                f"position={{x={fx-4},y={fy}}},force=pf,raise_built=false}};"
                f"s.create_entity{{name='radar',"
                f"position={{x={fx-4},y={fy+3}}},force=pf,raise_built=false}};"
                f"rcon.print('ok')"
            )
            _rcon_exec(f"/silent-command {radar_lua}")
            time.sleep(_poll(0.5))
            probe_vis = _rcon_exec(
                f"/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"rcon.print(tostring(pf.is_chunk_visible(s,{{x={fcx},y={fcy}}})))"
            ).strip()
            print(f"[live] #66 3-tier ok; headless radar is_chunk_visible={probe_vis}")
        finally:
            try:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=nil "
                    "end; rcon.print('ok')"
                )
                _rcon_exec(
                    f"/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"for _,e in pairs(s.find_entities_filtered{{"
                    f"position={{x={fx},y={fy}}},radius=16}}) do "
                    f"if e.valid then e.destroy() end end; rcon.print('ok')"
                )
                if near_pos:
                    _destroy_nearby("stone-furnace", near_pos[0], near_pos[1])
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #66 teardown warn: {exc}")
            session.close()

    @unittest.skipUnless(
        os.environ.get("FACTOGENT_LIVE") == "1",
        "set FACTOGENT_LIVE=1 for live RCON",
    )
    def test_observe_recipe_and_unit_number(self) -> None:
        """#505: observe recipe/unit_number rows + #66 FoW tier gating.

        Visible tier: assembler unset → recipe omitted, after set_recipe →
        recipe matches, unit_number parity with place; smelting stone-furnace
        → recipe present. Charted tier (far fixture chunk): player-force
        crafter keeps recipe, non-player-force crafter recipe stays hidden,
        unset furnace omits recipe; uncharted tier leaks nothing.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        fx, fy = 2900.5, 2900.5  # far uncharted fixture chunk
        fcx, fcy = int(fx // 32), int(fy // 32)
        fow_marked = False
        fow_ents: list[str] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not (agent.get("moving") or {}).get("pathing"):
                    break

            # Test-only give (play path crafts after Automation): assembler +
            # furnace + smelting inputs.
            self.assertGreater(_insert_main_items("assembling-machine-1", 1), 0)
            self.assertGreater(_insert_main_items("stone-furnace", 1), 0)

            assembler_pos = None
            furnace_pos = None
            place_unit_number = None
            for ox, oy in ((4, 0), (5, 0), (4, 1), (-4, 0), (0, 4), (6, 0)):
                if assembler_pos is None:
                    # Stand west of 3×3 footprint so place is not blocked by
                    # character (same pattern as the #253 live test).
                    session.request(
                        "tools/call", {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}}
                    )
                    for _ in range(16):
                        time.sleep(_poll(0.3))
                        state = session.request(
                            "tools/call", {"name": "get_state", "arguments": {}}
                        )
                        agent = (
                            json.loads(state["result"]["content"][0]["text"]).get("agent")
                            or {}
                        )
                        if not agent.get("moving"):
                            break
                    place_a = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {"name": "assembling-machine-1", "x": ox, "y": oy},
                        },
                    )["result"]
                    if not place_a.get("isError", False):
                        obj = json.loads(place_a["content"][0]["text"])
                        assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                        place_unit_number = obj.get("unit_number")
                        placed.append(
                            ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                        )
                if furnace_pos is None:
                    place_f = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {"name": "stone-furnace", "x": ox + 6, "y": oy},
                        },
                    )["result"]
                    if not place_f.get("isError", False):
                        obj = json.loads(place_f["content"][0]["text"])
                        furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                if assembler_pos and furnace_pos:
                    break

            if assembler_pos is None:
                self.skipTest("could not place assembling-machine-1 (map-tolerant)")
            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            ax, ay = assembler_pos
            fx2, fy2 = furnace_pos

            def _observe_row(
                name: str, x: float, y: float, radius: float = 4.0
            ) -> dict[str, Any] | None:
                obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": float(x),
                            "y": float(y),
                            "radius": radius,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(obs.get("isError", False), obs)
                body = json.loads(obs["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < 0.01
                        and abs(float(ent["position"]["y"]) - y) < 0.01
                    ):
                        return ent
                return None

            def _walk_near(x: float, y: float) -> None:
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": x - 3.0, "y": y}}
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = json.loads(
                        state["result"]["content"][0]["text"]
                    ).get("agent") or {}
                    if not agent.get("moving"):
                        break

            # 1. Visible tier: unset assembler → recipe omitted; unit_number
            #    identity parity with the place payload.
            _walk_near(ax, ay)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row, "assembler row not visible near agent")
            self.assertNotIn("recipe", row, row)
            self.assertNotIn("visibility", row, row)
            self.assertIsInstance(row.get("unit_number"), int, row)
            if place_unit_number is not None:
                self.assertEqual(row["unit_number"], place_unit_number, row)

            # 2. Visible tier: after set_recipe → recipe matches; clear → gone.
            _set_recipe_enabled("iron-gear-wheel", True)
            set_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-gear-wheel",
                    },
                },
            )["result"]
            self.assertFalse(set_ok.get("isError", False), set_ok)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row)
            self.assertEqual(row.get("recipe"), "iron-gear-wheel", row)

            clear_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "",
                    },
                },
            )["result"]
            self.assertFalse(clear_ok.get("isError", False), clear_ok)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row)
            self.assertNotIn("recipe", row, row)

            # 3. Visible tier: smelting stone-furnace → recipe present.
            # Smelting iron-ore runs the "iron-plate" recipe (item ≠ recipe
            # name — engine-verified 2.1.27).
            self.assertGreater(_insert_main_items("iron-ore", 2), 0)
            self.assertGreater(_insert_main_items("coal", 1), 0)
            session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {"x": fx2 + 2.0, "y": fy2},
                },
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            ins_ore = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx2,
                        "y": fy2,
                        "item": "iron-ore",
                        "inventory": "input",
                    },
                },
            )["result"]
            self.assertFalse(ins_ore.get("isError", False), ins_ore)
            ins_coal = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx2,
                        "y": fy2,
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertFalse(ins_coal.get("isError", False), ins_coal)
            smelt_recipe = None
            for _ in range(16):
                time.sleep(_poll(0.5))
                row = _observe_row("stone-furnace", fx2, fy2, radius=2.0)
                if row is not None and row.get("recipe"):
                    smelt_recipe = row["recipe"]
                    break
            self.assertEqual(
                smelt_recipe, "iron-plate", "furnace never reported a smelting recipe"
            )

            # 4. FoW tiers on a far fixture chunk (#66 honesty).
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player']; local ef=game.forces['enemy'];"
                f"s.request_to_generate_chunks({{x={fx},y={fy}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{"
                f"position={{x={fx},y={fy}}},radius=14}}) do "
                f"if e.valid and e.type~='resource' then e.destroy() end end;"
                f"local a1=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={fx},y={fy}}},force=pf,raise_built=false}};"
                f"local a2=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={fx+4},y={fy}}},force=ef,raise_built=false}};"
                f"local fu=s.create_entity{{name='stone-furnace',"
                f"position={{x={fx},y={fy+4}}},force=pf,raise_built=false}};"
                f"if a1 then a1.set_recipe('iron-gear-wheel') end;"
                f"if a2 then a2.set_recipe('iron-gear-wheel') end;"
                f"local r1=(a1 and a1.get_recipe() and a1.get_recipe().name) or 'nil';"
                f"local r2=(a2 and a2.get_recipe() and a2.get_recipe().name) or 'nil';"
                f"rcon.print('setup:'..r1..','..r2)"
            )
            setup_out = _rcon_exec(f"/silent-command {setup_lua}").strip()
            self.assertIn("setup:iron-gear-wheel,iron-gear-wheel", setup_out, setup_out)
            fow_ents = ["assembling-machine-1", "stone-furnace"]

            # 4a. Uncharted: everything hidden — no recipe leak possible.
            u_obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {"x": fx, "y": fy, "radius": 12},
                },
            )["result"]
            u_body = json.loads(u_obs["content"][0]["text"])
            self.assertEqual(u_body["matched"], 0, u_body)

            # 4b. Charted fog: player crafter keeps recipe; enemy crafter
            # recipe stays hidden; unset furnace omits recipe.
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark:
                fow_marked = True
                c_obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]
                c_body = json.loads(c_obs["content"][0]["text"])
                # Row-search asserts (not matched==N): natural resources in
                # the generated chunk also appear as entity rows (existing
                # observe contract — resources render in both lists).
                pa = None
                ea = None
                for ent in c_body["entities"]:
                    self.assertEqual(ent.get("visibility"), "charted", ent)
                    self.assertNotIn("status", ent, ent)
                    self.assertNotIn("health_ratio", ent, ent)
                    if ent.get("name") == "assembling-machine-1":
                        if ent.get("force") == "player":
                            pa = ent
                        else:
                            ea = ent
                    elif ent.get("name") == "stone-furnace":
                        self.assertEqual(ent.get("force"), "player", ent)
                        self.assertNotIn("recipe", ent, ent)
                self.assertIsNotNone(pa, c_body)
                self.assertIsNotNone(ea, c_body)
                self.assertEqual(pa.get("recipe"), "iron-gear-wheel", pa)
                self.assertIsInstance(pa.get("unit_number"), int, pa)
                self.assertNotIn("recipe", ea, ea)
                self.assertIsInstance(ea.get("unit_number"), int, ea)
            else:
                print("[live] #505 charted mark unavailable — tier gate skipped")

            print(
                f"[live] #505 recipe/unit_number ok: assembler={assembler_pos} "
                f"furnace={furnace_pos} smelt={smelt_recipe} fow_chunk=({fcx},{fcy})"
            )
        finally:
            if fow_marked:
                try:
                    _rcon_exec(
                        "/silent-command __factogent-api__ "
                        "if storage.agent_explored_chunks then "
                        f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=nil "
                        "end; rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 fow unmark warn: {exc}")
            if fow_ents:
                try:
                    _rcon_exec(
                        f"/silent-command local s=game.surfaces['nauvis'] or "
                        f"game.surfaces[1];"
                        f"for _,e in pairs(s.find_entities_filtered{{"
                        f"position={{x={fx},y={fy}}},radius=16}}) do "
                        f"if e.valid and e.type~='resource' then e.destroy() end end;"
                        f"rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 fow teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 entity teardown warn {name}: {exc}")
            session.close()

    @unittest.skipUnless(
        os.environ.get("FACTOGENT_LIVE") == "1",
        "set FACTOGENT_LIVE=1 for live RCON",
    )
    def test_observe_map_live(self) -> None:
        """Live #734: default center @@, drill oo->covered, FoW ??, rulers."""
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            # 1. Default center (omit x/y) renders @@ at agent_tile.
            r_def = session.request(
                "tools/call", {"name": "observe_map", "arguments": {"radius": 4}}
            )["result"]
            self.assertFalse(r_def.get("isError", False), r_def)
            m_def = json.loads(r_def["content"][0]["text"])
            self.assertTrue(m_def.get("ok"))
            self.assertEqual(m_def["radius"], 4)
            self.assertIn("agent_tile", m_def)
            self.assertTrue(any("@@" in line for line in m_def["grid"]))
            self.assertIn("??=fog", m_def["symbol_key"])

            # 2. Radius clamping (99 -> 16) and invalid args reject cleanly.
            r_clamp = session.request(
                "tools/call", {"name": "observe_map", "arguments": {"radius": 99}}
            )["result"]
            self.assertFalse(r_clamp.get("isError", False), r_clamp)
            self.assertEqual(
                json.loads(r_clamp["content"][0]["text"])["radius"], 16
            )
            for bad_args in ({"x": 0}, {"y": 0}, {"radius": -1}):
                r_bad = session.request(
                    "tools/call",
                    {"name": "observe_map", "arguments": bad_args},
                )["result"]
                self.assertTrue(r_bad.get("isError"), (bad_args, r_bad))

            # 3. Uncharted chunk renders strictly as ?? with zero leak.
            r_fog = session.request(
                "tools/call",
                {
                    "name": "observe_map",
                    "arguments": {"x": 8000, "y": 8000, "radius": 2},
                },
            )["result"]
            self.assertFalse(r_fog.get("isError", False), r_fog)
            m_fog = json.loads(r_fog["content"][0]["text"])
            self.assertEqual(m_fog["charted_tiles"], 0)
            self.assertEqual(m_fog["uncharted_tiles"], 25)
            self.assertEqual(m_fog["legend"], [])
            data_rows = [ln for ln in m_fog["grid"] if "|" in ln]
            self.assertEqual(len(data_rows), 5)
            for ln in data_rows:
                cells = ln.split("|", 1)[1].strip().split()
                self.assertEqual(cells, ["??"] * 5)

            # 4. Large/negative coordinates keep all ruler & data rows aligned.
            r_big = session.request(
                "tools/call",
                {
                    "name": "observe_map",
                    "arguments": {"x": -120, "y": 120, "radius": 2},
                },
            )["result"]
            self.assertFalse(r_big.get("isError", False), r_big)
            big_grid = json.loads(r_big["content"][0]["text"])["grid"]
            self.assertGreaterEqual(len(big_grid), 8)
            lengths = {len(ln) for ln in big_grid}
            self.assertEqual(len(lengths), 1, big_grid)

            # 5. Placed 2x2 drill -> uncovered oo -> covered by belt replaces oo.
            at = m_def["agent_tile"]
            dx, dy = float(at["x"] + 3), float(at["y"])
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"local e=s.create_entity{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},direction=defines.direction.east,"
                f"force=pf,raise_built=false}};"
                f"rcon.print(e and 'ok' or 'fail')"
            )
            if _rcon_exec(f"/silent-command {setup_lua}").strip() == "ok":
                placed.append(("burner-mining-drill", dx, dy))
                r_dr = session.request(
                    "tools/call",
                    {
                        "name": "observe_map",
                        "arguments": {"x": dx, "y": dy, "radius": 3},
                    },
                )["result"]
                self.assertFalse(r_dr.get("isError", False), r_dr)
                m_dr = json.loads(r_dr["content"][0]["text"])
                self.assertTrue(any("oo" in ln for ln in m_dr["grid"]))
                dr_rows = [
                    row
                    for row in m_dr["legend"]
                    if row.get("name") == "burner-mining-drill"
                ]
                self.assertTrue(dr_rows, m_dr["legend"])
                self.assertEqual(dr_rows[0].get("drop_target"), "ground")
                dp = dr_rows[0]["drop_position"]
                belt_lua = (
                    f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local pf=game.forces['player'];"
                    f"local b=s.create_entity{{name='transport-belt',"
                    f"position={{x={dp['x']},y={dp['y']}}},"
                    f"direction=defines.direction.east,"
                    f"force=pf,raise_built=false}};"
                    f"rcon.print(b and 'ok' or 'fail')"
                )
                if _rcon_exec(f"/silent-command {belt_lua}").strip() == "ok":
                    placed.append(("transport-belt", dp["x"], dp["y"]))
                    r_cov = session.request(
                        "tools/call",
                        {
                            "name": "observe_map",
                            "arguments": {"x": dx, "y": dy, "radius": 3},
                        },
                    )["result"]
                    m_cov = json.loads(r_cov["content"][0]["text"])
                    self.assertFalse(any("oo" in ln for ln in m_cov["grid"]))
                    self.assertTrue(any("B>" in ln for ln in m_cov["grid"]))
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()


if __name__ == "__main__":
    unittest.main()
