# Staging: unified `get_entity` tool — #771 decision

**Intended ai-memory path:** `decisions/unified-get-entity-tool.md` (new page;
complements `decisions/tick-on-ok-replies.md`, `decisions/observe-recipe-unit-number.md`,
and the #559/#66 live-visibility read decisions).
**Origin:** plan [#771](https://github.com/s1rlon/factogent/issues/771) — plan PR
[#775](https://github.com/s1rlon/factogent/pull/775) (signoff: `Plan signoff: SIGNOFF`).
Staged by the implementor session for PM backport.

## Decision

`get_entity` is the **primary single-entity inspect** tool (#771, supersedes the
machine-status-inspect ask in #136): one call returns static layout + live
runtime + machine inventories for the nearest valid non-character entity within
`util.MINE_RADIUS` (1 tile) of `(x, y)` (optional `name` filter, optional
`surface`). `get_entity_inventory` stays functional as a **deprecated alias**
(removal is a separate follow-up Issue, plan §3).

- **3-tier fail-closed FoW** (`agent.chunk_visibility`, find-only — never
  spawns, same invariant as #559 reads): the **seed chunk is checked BEFORE
  the entity lookup** (`uncharted` → error `uncharted`, never reveals whether
  an entity exists); the entity's **own chunk** is re-gated (the aim box can
  cross a chunk boundary). **Charted** tier returns a static row only
  (`visibility="charted"` — no inventories / live runtime; moving non-player
  units + ground piles hidden via the shared
  `observe_common.is_hidden_under_fog` rule); **visible** tier returns the
  full live payload.
- **Sparse live runtime** (`entity_runtime.live_state`, every field omitted
  when N/A): `crafting_progress`, `crafting_speed`, `effects` (combined
  module+beacon bonuses; whole table omitted when nil-or-all-zero),
  `mining_progress`, `mining_target`, `burner`, `energy`,
  `electric_buffer_size`, `connected_to_electric_network`.
- **Inventories** `fuel`/`input`/`output`/`module` via the shared
  `entity_inventory.read_all` — only on **player-force** entities, omitted
  when empty. Module is **read-only** here (`get_module_inventory()`,
  pcall-gated so non-module types omit the key); module **writes** stay
  [#163](https://github.com/s1rlon/factogent/issues/163) (`insert`/`take`
  still reject `inventory=module`).
- **Static `module_slots`** from `prototype_stats.machine_stats(ent.prototype)`
  (#728 domain module; ghosts via `ghost_prototype`) — needed under charted
  fog too, so it lives on both charted and visible rows.
- **World `bounding_box`** attached locally (both tiers) — `entity_row` does
  not carry it; observe gets it via place/rotate/flip payloads only.
- **Find target:** nearest valid non-character entity within `util.MINE_RADIUS`,
  skipping resource/tree/item-entity types unless `name` explicitly filters.
- Pins bumped sequentially per repo convention: mod **0.3.81 → 0.3.82**, MCP
  **0.3.80 → 0.3.81** (base had moved past the plan's pins — #821 tick-on-ok
  merged first; disclosed in the PR body).

## Why

- One-call machine status (the #136 ask) without a compose storm of
  observe+get_entity_inventory+get_item.
- Fail-closed fog honesty: uncharted coordinates must never act as an
  entity-existence oracle (#66 invariant extended to the new tool).
- Module shape decision (`staging-module-shape.md`): domain logic lives in
  shared modules (`entity_inventory.read_all`, `entity_runtime.live_state`,
  `prototype_stats.machine_stats`) — the orchestrator only composes.

## Follow-ups

- Alias removal of `get_entity_inventory` (mechanical cleanup, separate Issue
  per plan §3).