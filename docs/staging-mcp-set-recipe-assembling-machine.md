# MCP set_recipe for assembling machines (not furnaces)

**Target ai-memory page:** `decisions/mcp-set-recipe-assembling-machine.md`  
**Source:** plan [#253](https://github.com/s1rlon/factogent/issues/253) / `docs/plans/253-set-recipe.md` (after #355 / #338; addresses audit #360/#361).

**Decision:** Ship MCP/mod **`set_recipe`** for reachable player-force **assembling-machines** only (set + clear via Factorio `LuaEntity.set_recipe`). Furnaces stay auto-recipe via **`insert`**; aiming a furnace (or other non-assembler) at `set_recipe` returns stable **`not assembling-machine`**.

**Why:** Factorio 2.1 documents `set_recipe` as AssemblingMachine-only; furnaces select recipes from input ([furnace recipe selection](https://lua-api.factorio.com/latest/auxiliary/furnace-recipe-selection.html)). Issue #253’s “/ furnaces” title must not invent a non-API write. After #290 craft+place, assemblers sit in `no_recipe` until this primitive exists — blocking automated science.

**Consequences:** One write tool + mod/MCP version bump; play path composes `set_recipe` then `insert` on assemblers; furnace skills (`smelt-ore-to-plates` / `steel-and-furnaces`) unchanged; rotate (#254), modules (#163), and assembler-fed science curriculum stay follow-ups.
