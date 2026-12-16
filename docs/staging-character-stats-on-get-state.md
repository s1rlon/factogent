# Staging: #805 live effective character stats on `get_state.agent`

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/character-stats-on-get-state.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #806 SIGNOFF; implemented per plan)

1. **Shared pure helper `prototype_stats.character_stats(character, force)`.**
   Returns nil when the character is absent/invalid or nothing is readable;
   otherwise a compact sparse table with `mining_speed`, `crafting_speed`,
   `running_speed_tiles_per_sec`, `reach_distance`, `resource_reach_distance`
   (keys omitted individually when unreadable). Every `LuaObject` read goes
   through the existing pcall-guarded `read()` closure — dot property reads
   only, never colon calls (#891 dot-call discipline). Runtime-first with
   prototype fallbacks: live `LuaControl` fields (LuaEntity-inherited)
   preferred, `character.prototype.*` fallbacks (`reach_resource_distance`
   prototype spelling; no `running_speed_tiles_per_sec` in 2.1 prototypes —
   `running_speed` × 60). `LuaEntityPrototype.crafting_speed` does not exist
   in 2.1, so crafting falls back to the vanilla `1.0` baseline.
2. **Sparse `agent.stats` on `get_state` (no new tool).** `control.lua`
   attaches `agent_payload.stats` inside the existing `character and
   character.valid` block — the no-spawn invariant is preserved (get_state
   still never spawns; stats are absent whenever the agent block is) and the
   surface stays a silent high-frequency read (no announce chatter).
   Additive/back-compat: consumers ignore unknown keys.
3. **Stacking hypothesis live-probed before documenting (binding audit
   item).** The `base × (1 + char_mod + force_mod)` composition was a
   hypothesis — the 2.1 runtime-api documents only the force side
   (`multiplied by 1 + manual_*_speed_modifier`). The live gate (fresh local
   world, Factorio 2.1.25) wrote known modifiers on the orphan character and
   force and compared effective values: character-only +0.5 → 0.75,
   force-only +0.5 → 0.75, both +0.5 → 1.0 — **additive composition
   confirmed**; both modifier families are writable/readable on the unattached
   orphan entity. Only then was the formula written into
   `factorio-mcp/README.md` / `docs/factorio-api.md` (repo rule: never accept
   API shapes from memory — #802 `fluid_amount` precedent).
4. **Orphan reach sentinels did not fire.** The audit's max-uint / max-double
   watch (LuaControl docs: "max uint / max double when not a character or
   player not connected to a character") was gated on live values, not field
   presence: the unattached agent character read `reach_distance` 10 and
   `resource_reach_distance` 2.7 (and `character_running_speed` ≈ 0.15 tiles/tick
   → 9 tiles/s, matching the raw LuaControl read × 60 exactly — the live field
   works on the orphan entity, not the prototype fallback).
5. **Version pins bumped (rule 9):** mod `info.json` 0.3.90 → 0.3.91
   (`prototype_stats.lua` / `control.lua` genuinely change) and MCP
   `SERVER_INFO` 0.3.95 → 0.3.96 (`get_state.agent` surface change),
   sequentially from `main` @ `d0fc3c3` at implementation time; the shared
   pin site (`test_offline_version_pins`) holds, no literals.
6. **Player skills (plan gate, same PR).** `coordinates-and-terrain` how-only /
   surface-agnostic update: live `get_state.agent.stats` is the SoT for
   effective reach/speed when present (equipment / path tiles / exoskeletons /
   force+character modifiers already composed); the ≈9 tiles/s, ≈10, ≈2.7
   thumb rules stay as fallback guidance when `stats` is absent.
   `chop-tree` / `pickup-placed-entities` / `setup-mining-drill` cite
   `coordinates-and-terrain`, so keeping its thumb rules honest propagates.

## Why

- QA-loop context: the coordinator-led milestone-run loop is paused at
  `oil-processing` (radar-first resume queued). Live `running_speed_tiles_per_sec`
  + `reach_distance` / `resource_reach_distance` directly serve its navigation
  (#603 move-freeze / #878 unreachable workarounds) and place/insert/mine
  reach gating; `mining_speed` is the hand-mining counterpart to #802's drill
  throughput.
- Agents previously had no MCP-visible answer to "how fast / how far can the
  body actually move and reach right now" — only static prototype guesses and
  thumb rules that go stale the moment exoskeletons, path tiles, stickers, or
  force/character modifiers change. `get_item(name="character")` cannot help
  (character is an entity prototype, not an item).
- No new tool: `get_state` is already the high-frequency agent poll, so stats
  ride along automatically (~0 extra tool-schema tokens/turn) and are never
  stale between polls.

## Consequences

- Player/QA agents read effective reach/speed from `get_state.agent.stats`
  instead of hardcoding ≈9 / ≈10 / ≈2.7; thumb rules remain only as the
  absent-stats fallback (`coordinates-and-terrain`).
- The mod's `get_state` payload grows by one sparse object per call while the
  character exists — bounded (5 numbers), silent, and ignored by old consumers.
- `prototype_stats.lua` now carries three builder families (#728 machine/module,
  #802 mining metadata, #805 character stats) — same file, different functions;
  future character/equipment stats extend `character_stats`, not a new module.
- Modifier stacking is documented as additive (live-verified 2.1.25). If a
  future Factorio release changes the composition, the #805 live probe in
  `live_tests/test_live_core.py` is the gate that will catch it.
