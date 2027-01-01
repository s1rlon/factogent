# Plan: Fail closed on uncharted aims before inventory lookup

**GitHub issue:** [#966](https://github.com/s1rlon/factogent/issues/966)
**After merge:** [#1030](https://github.com/s1rlon/factogent/pull/1030) @ `636325510ecf66741b497c181999ccd380a7e3cb1a647e18a57a9cd1c54ce080` (mod **0.3.117** / MCP **0.3.126** / Factorio **2.1.28**)

## Goal

An aim whose chunk is uncharted makes `insert`, `take`, `set_recipe`, and `get_entity_inventory` return `uncharted`, whether the tile is empty, holds a player-force machine, or holds an enemy-force machine. The same four tools also check the found entity's own chunk and return `uncharted` before `wrong force`, matching `get_entity` when the 1-tile aim crosses a chunk edge. Uncharted coordinates stop acting as an existence or force oracle.

## Today on `main`

Verified on `6363255`. Paths are under `factorio-api/mod/factogent-api/`. Issue line numbers are stale; the lookup moved in [#770](https://github.com/s1rlon/factogent/issues/770) / [#965](https://github.com/s1rlon/factogent/issues/965).

`get_entity.run` (`get_entity.lua:107-128`) already checks the **seed chunk** before `find_target`, then re-gates the **entity's own chunk**, and only then builds a row. Uncharted always answers `uncharted`.

The four tools share `entity_inventory.scan_aim` / `find_entity_target` (`entity_inventory.lua:202-298`). That scan calls `LuaSurface.find_entities_filtered` (`runtime-api.json`: find by area / name / force; **no** fog predicate), so the engine still returns machines in uncharted chunks.

| Path | Order today |
|---|---|
| `insert` / `take` via `resolve_character_and_entity` (`entity_inventory.lua:353-402`) | lookup → `wrong force` → `can_reach_entity` |
| `set_recipe.run` (`set_recipe.lua:103-117`) | same write order |
| `get_entity_inventory` via `resolve_charted_entity` (`entity_inventory.lua:406-447`) | lookup → **`wrong force`** → entity-chunk `uncharted` / `not visible` |

Issue [#966](https://github.com/s1rlon/factogent/issues/966) recorded this live table (empty vs occupied uncharted aims). Code order on current `main` still produces those distinct errors:

| At the aim (uncharted chunk) | `get_entity` | `get_entity_inventory` | `insert` / `take` / `set_recipe` |
|---|---|---|---|
| Nothing | `uncharted` | `no entity` | `no entity` |
| Player-force machine | `uncharted` | `uncharted` | `out of range` (far) |
| Enemy-force machine | `uncharted` | `wrong force` | `wrong force` |

`no_entity_error` (`entity_inventory.lua:300-313`) already hides a blocker's **name** unless its chunk is live-visible. That does not close this leak: the error **class** still changes with what stands there.

`test_write_aim_matches_get_entity` currently expects `no entity` for an uncharted belt aim (`test_live_production.py:2181-2195`). After this slice that uncharted row is `uncharted`. The charted-fog belt row stays `no entity`.

## The rule

Reuse the `get_entity` fail-closed order. Do not change aim resolution, vetoes, or `get_entity`.

1. After args / surface / force (and write-side character ensure), if `agent.chunk_visibility` of the **seed chunk** `(floor(x/32), floor(y/32))` is `"uncharted"`, return `uncharted`. Do **not** call `find_entity_target`.
2. Otherwise look up as today.
3. After a successful find, if the **entity's own chunk** `(floor(position.x/32), floor(position.y/32))` is `"uncharted"`, return `uncharted`. Do this **before** `wrong force`, write reach, inventory mutation, or recipe change.
4. Then keep today's later gates: writes `wrong force` then `out of range`; `get_entity_inventory` `wrong force` then `not visible`.

Put the two chunk checks in one shared helper on `entity_inventory` and call it from `resolve_character_and_entity`, `resolve_charted_entity`, and `set_recipe.run`. `get_entity` keeps its own copy of the same order; do not retarget `get_entity` in this slice.

Charted fog is unchanged: writes stay reach-gated; `get_entity_inventory` still returns `not visible` on a player-force machine. `get_entity_inventory` still never spawns.

## In scope

One `fix:` PR, well under 400 net lines.

- **Mod:** `entity_inventory.lua` (shared uncharted helper + both resolvers), `set_recipe.lua`, `info.json` patch bump.
- **MCP:** `mcp_constants.py` descriptions for `insert`, `take`, `set_recipe`, and `get_entity_inventory` (uncharted seed → `uncharted`); `SERVER_INFO` patch bump. No schema change.
- **Tests:** `test_offline.py` source-order guards; `live_tests/test_live_production.py` new live method **and** the existing uncharted-belt assertion; bump `LIVE_TEST_COUNT` **90 → 91**.
- **Docs:** `docs/factorio-api.md` insert/take/get paragraph (replace the #969 fog note that says [#966](https://github.com/s1rlon/factogent/issues/966) owns the fix) and `set_recipe` errors; `factorio-mcp/README.md` matching rows / assembler-recipe errors; `docs/architecture.md` one-line `get_entity_inventory` FoW note if it still implies lookup-then-fog.
- **Player skills:** same PR (below).

Next versions on this tip: mod **0.3.118**, MCP **0.3.127**. Read both from `main` at implement time and bump +1.

Why one PR: two resolve sites plus `set_recipe`, one helper, docs/skills/tests. No new tool and no aim-rule change.

## Out of scope

- Aim / covering / veto changes ([#770](https://github.com/s1rlon/factogent/issues/770) / [#965](https://github.com/s1rlon/factogent/issues/965); plan PR [#964](https://github.com/s1rlon/factogent/pull/964) already merged). Those edited the same lookup and do not gate this.
- [#967](https://github.com/s1rlon/factogent/issues/967) insert/take live tests that skip. Later slice. This slice's new live test uses RCON `create_entity` fixtures, not `place` from a recreated empty inventory.
- `mine`, `rotate` / `flip`, `trace_network`, `place`. Same lookup-before-fog class may exist; not this Issue.
- Making writes adopt `get_entity_inventory`'s charted-fog `not visible` gate.
- Changing `get_entity` itself.
- Removing the deprecated `get_entity_inventory` alias.

## Player skills

Same implement PR, how-only, surface-agnostic, no allowlist change.

- `skill-library/coordinates-and-terrain/SKILL.md` **3-tier FoW** paragraph: add `insert` / `take` / `set_recipe` to the uncharted deny list (`uncharted`, including empty tiles). Keep charted-fog `get_entity_inventory` → `not visible`. Error table row `uncharted` / `not visible` already says explore or bring 5×5 vision; keep it.
- Other inventory skills: **N/A**. They already compose `move` into reach on charted/visible machines.

## Steps

1. Add the live rows and run them on the unmodified mod. Keep the failing output for the PR. Update the uncharted-belt assertion in `test_write_aim_matches_get_entity` in the same test edit.
2. Add the shared helper and call it in the three write/read sites in the order above. Leave `scan_aim` / `find_entity_target` / `no_entity_error` unchanged.
3. Offline guards, tool text, docs, skill, versions.
4. **Restart Factorio** (mods do not hot-reload) and start a fresh MCP process. Confirm versions with `ping`, then run the live tests.

## Live proof

New method in `test_live_production.py`, e.g. `test_uncharted_aim_hides_machines`. Far uncharted fixture chunk (same generate / `create_entity` pattern as `test_get_entity_unified_inspect` uncharted furnace). Three aims in that chunk, each of the four tools:

| Aim | Expected |
|---|---|
| Empty tile | `uncharted` |
| Player-force `stone-furnace` or `wooden-chest` | `uncharted` |
| Enemy-force chest | `uncharted` |

Also assert `get_entity` on the same three aims stays `uncharted`. No inventory transfer.

Chunk-edge row (Issue Done when: entity chunk before `wrong force`):

- Mark the aim chunk explored; leave the neighbour uncharted.
- Place an enemy-force chest whose **centre** is in the uncharted neighbour, within `util.MINE_RADIUS` (1) of a charted aim.
- Each of the four tools returns `uncharted`, not `wrong force`.

Regression: visible in-reach insert/take/set_recipe/get still succeed; far **visible/charted** writes still `out of range`; charted-fog `get_entity_inventory` still `not visible`.

## Done when

- [ ] Uncharted empty, player-force, and enemy-force aims return the same `uncharted` error on `insert`, `take`, `set_recipe`, and `get_entity_inventory`.
- [ ] Charted aim + entity centre in an uncharted neighbour returns `uncharted` before `wrong force`.
- [ ] Live test covers those uncharted aims; existing uncharted-belt row expects `uncharted`; charted-fog belt row still `no entity`.
- [ ] Visible / in-reach inventory paths still work; far charted writes still `out of range`.
- [ ] Offline CI green.
- [ ] Docs, README, skill, tool text, and both versions updated. Restart note in the PR body.

## Risks / open questions

- **Error-class change.** Far uncharted player-force writes that used to say `out of range` now say `uncharted`. Callers must explore, not only `move` closer.
- **Charted-fog write oracle remains.** An empty charted-fog aim can still return `no entity` while an occupied one returns `out of range` or `wrong force`. Out of scope; `observe` already shows static charted rows.
- **`get_entity` helper duplication.** Leaving `get_entity`'s existing seed/entity checks in place keeps this PR small. A later cleanup can share the helper; not required here.

## Durable why (staged for PM backport)

**Decision:** `insert` / `take` / `set_recipe` / `get_entity_inventory` use the same uncharted fail-closed order as `get_entity`: seed chunk before lookup, entity chunk before `wrong force`.  
**Why:** `find_entities_filtered` is not fog-gated, so lookup-first errors reveal machines and force in unexplored chunks (#66 / #657 class).  
**Consequences:** Uncharted aims are not an existence oracle; charted-fog write errors stay as today; #967 skip repair stays a later slice.
