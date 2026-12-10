# Plan: Project baseline AI starter inventory (not vanilla freeplay)

**GitHub issue:** [#338](https://github.com/s1rlon/factogent/issues/338)  
**After merge:** [#344](https://github.com/s1rlon/factogent/pull/344) @ `9904ef7` (orphan Clanker + chart-tag / #341). Addresses post-merge audit [#345](https://github.com/s1rlon/factogent/issues/345) / signoff [#346](https://github.com/s1rlon/factogent/issues/346) (`REQUEST CHANGES` — next plan was missing).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Replace the AI character’s **create-time starter grant** so it matches the **project / consultant baseline**, not vanilla freeplay `created_items`. After this slice, a fresh orphan create grants **no** `iron-plate` and only **2** `firearm-magazine`, while keeping drill / furnace / wood / pistol. Honest phase-0 / demo / QA baselines stop inheriting free plates and a full magazine stack ([#226](https://github.com/s1rlon/factogent/issues/226) shortcut). **Agents do not merge.**

## Why this slice (board)

| Issue | Priority | Role |
|---|---|---|
| **#338 (this plan)** | P2 | Honest-demo / QA baseline fix — sole `active-plan` after #341/#344 |
| [#253](https://github.com/s1rlon/factogent/issues/253) | P1 | Next MCP write (`set_recipe`) after assembler craft+place (#290) — **queued**, not folded here |
| [#254](https://github.com/s1rlon/factogent/issues/254) | P2 | Rotate (pickup superseded by #319/#334) — parallel |

Tip after #344 restores headless orphan Clanker. Starters still mirror freeplay ([#102](https://github.com/s1rlon/factogent/issues/102)), which the consultant rejected for this project. Prefer this honesty fix before more automation primitives so demos/QA teach the intended clean start.

## Today on `main`

| Piece | Behavior |
|---|---|
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) `FALLBACK_CREATED_ITEMS` / `resolve_created_items()` | Prefer `remote.call("freeplay", "get_created_items")`; else freeplay table including `iron-plate`×8 + `firearm-magazine`×10 |
| Grant gate | Create-only via `storage.agent_starters_granted` (keep) |
| Equip | Guns → `character_guns`, ammo → `character_ammo`, else main (keep) |
| Docs / QA | `docs/factorio-api.md`, `factorio-mcp/README.md`, `qa/instructions.md` (#284 fresh probe) still cite #102 freeplay table |
| Offline | `test_create_only_starter_contract_in_agent_lua` asserts freeplay remote + fallback names; live tests expect `iron-plate` in starters |

## Target inventory (binding — Issue #338)

| Item | Count | Inventory |
|---|---|---|
| `wood` | 1 | main |
| `burner-mining-drill` | 1 | main |
| `stone-furnace` | 1 | main |
| `pistol` | 1 | gun / weapon slot |
| `firearm-magazine` | **2** | ammo |

**Do not grant** vanilla extras (`iron-plate`×8, `firearm-magazine`×10, or any other freeplay-only items).

## In scope

- **`factorio-api/mod/factogent-api/agent.lua`:** Replace `FALLBACK_CREATED_ITEMS` with the project table. **Stop preferring** freeplay `get_created_items` for the AI orphan (always use the project constant — freeplay remote would reintroduce iron plates). Keep `grant_starter_inventory` routing + create-only `agent_starters_granted`. Rename helpers/comments away from “freeplay” where they would lie.
- **Mod version:** bump `factogent-api` **0.3.25 → 0.3.26** (grant table is shipped mod behavior).
- **Docs:** `docs/factorio-api.md`, `factorio-mcp/README.md`, `qa/instructions.md` (fresh-world inventory probe), `player/instructions.md` if it cites the freeplay table — point at **#338 project baseline**, not #102 freeplay equivalence. Keep create-only / no re-grant language.
- **Staging *why*:** `docs/staging-project-starter-inventory.md` + `docs/memory.md` index row (PM backport to `decisions/`).
- **Tests:**
  - **Offline:** update `test_create_only_starter_contract_in_agent_lua` (and any sibling guards) for project counts — assert **no** `iron-plate` in the grant table, `firearm-magazine` = 2, **no** `get_created_items` product path (or assert it is unused). Offline CI green.
  - **Live:** retarget `test_freeplay_starter_inventory` / bootstrap / `get_inventory` starter asserts that currently require `iron-plate`×8 or mag×10; rename test away from “freeplay” if the name would lie. Map-tolerant skips OK when world dirty.
- **Why one PR:** one Lua table + resolve path + docs/QA probe + offline/live expectation flips. Expected **≈ 80–200 lines net**, ≪ 500. No new MCP tools.

## Out of scope

- Implementing `set_recipe` ([#253](https://github.com/s1rlon/factogent/issues/253)) or rotate ([#254](https://github.com/s1rlon/factogent/issues/254)).
- Fixture wipe / save hygiene alone ([#226](https://github.com/s1rlon/factogent/issues/226)) without correcting the grant table.
- Changing human freeplay / scenario `created_items` for connected observers.
- Re-grant on load, wiping existing saves’ inventories, or migrating already-granted worlds (flag stays create-only; old saves keep whatever they already have).
- Curriculum / critic / skill rewrites beyond docs that still claim freeplay starters as the live baseline.
- Closing #102 historically — leave as shipped origin; #338 supersedes the **product** grant table.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (re-audit after #345/#346). Do not implement in the planning session.
2. Edit `agent.lua`: project `CREATED_ITEMS` (or renamed constant); remove freeplay remote preference for the orphan grant; keep create-only + equip routing.
3. Bump mod **0.3.26**; update version pins / docs that cite `0.3.25` starter prose if they mention the freeplay table.
4. Update offline guards + live starter asserts; run Offline CI path (`factorio-mcp` / `world-state` discovers).
5. Update `qa/instructions.md` fresh inventory probe + factorio-api / MCP README / player notes.
6. Land staging + memory index for PM backport.
7. Open small `fix:` / `feat:` PR referencing #338 (conventional; prefer `fix:` — dishonest baseline). Different-agent review; consultant merges. Do not merge.
8. **After merge:** coordinator-dispatched **`qa`** probes fresh-world inventory against the project table; PM retargets `active-plan` toward **#253** (`set_recipe`) unless board says otherwise.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding (clears #345 / revises #346).
- [ ] Fresh orphan create grants exactly the project table (slot routing preserved); **no** iron plates; magazines **2**.
- [ ] Product path does **not** call freeplay `get_created_items` for AI starters.
- [ ] `agent_starters_granted` still create-only (no re-grant on healthy ensure/load).
- [ ] Docs + `qa/instructions.md` cite #338 baseline; offline CI green; live starter tests updated.
- [ ] Mod **0.3.26**; PR ≪ 500 lines net; agents do not merge.
- [ ] Post-merge `qa` confirms fresh inventory shape (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#253](https://github.com/s1rlon/factogent/issues/253) — `set_recipe` (P1 next MCP write after place).
2. [#254](https://github.com/s1rlon/factogent/issues/254) — rotate.
3. [#226](https://github.com/s1rlon/factogent/issues/226) — fixture/save hygiene if still open after grant fix.

## Risks / open questions

- **Existing QA saves** with `agent_starters_granted` already set keep freeplay loot until wipe/`reset-qa-world.sh` / `FACTOGENT_FRESH_SAVE=1`. Document in ops/qa — not a silent re-grant.
- **Live helpers** that clear `agent_starters_granted` to force a re-grant must assert the **new** table.
- **Smoke scripts** that assume plates from starters (if any) may need fixture `_insert_items` — prefer explicit seed over relying on grant cheats.
- **Issue Project Status `Todo`:** Cloud App token often cannot write Projects — PM/consultant flip when convenient; not a plan gate. Labels `active-plan` on #338 are the SoT for sequencing.

## Durable why (stage for PM backport)

**Target page:** `decisions/project-starter-inventory.md`

**Decision:** AI orphan create-time starters are the **project baseline** (wood×1, burner-mining-drill×1, stone-furnace×1, pistol×1, firearm-magazine×2) — **not** vanilla freeplay `created_items`. Do not prefer freeplay remote for this grant.

**Why:** Freeplay plates + full magazines shortcut honest early milestones and teach the wrong clean-start baseline for QA/demo/player (#338 / #226). Consultant preference overrides #102’s freeplay-equivalence product choice while keeping create-only grant mechanics.

**Consequences:** Mod bump; docs/QA probe flip; offline/live asserts retarget; #253 `set_recipe` stays the next automation MCP slice after honesty lands.
