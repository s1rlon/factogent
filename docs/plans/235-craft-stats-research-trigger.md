# Plan: Credit MCP craft into production stats (research_trigger)

**GitHub issue:** [#235](https://github.com/s1rlon/factogent/issues/235)
**After merge:** [#233](https://github.com/s1rlon/factogent/pull/233) @ `bab5dfa` (craft error taxonomy + 2.1 unlock docs / #227); docs follow-up [#234](https://github.com/s1rlon/factogent/pull/234) @ `6eeec81`. QA filed #235 after Q3b lab→pack unlock failed.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#235](https://github.com/s1rlon/factogent/issues/235) the sole `active-plan`.** Clear `active-plan` from [#227](https://github.com/s1rlon/factogent/issues/227) (taxonomy + skill/smoke path shipped in #233; Q1–Q3a green; honest Q3b blocked here). Do **not** fold [#229](https://github.com/s1rlon/factogent/issues/229) / [#225](https://github.com/s1rlon/factogent/issues/225) / [#134](https://github.com/s1rlon/factogent/issues/134) into this feature PR.

| Queue | Why separate |
|---|---|
| **#235 (this plan)** | MCP character `begin_crafting` does not feed force item production stats → `craft-item` research_triggers (lab → pack) never fire |
| #227 | Taxonomy / skill honesty shipped; keep open until Q3b retest after #235, but **not** `active-plan` |
| #229 / #199 | Lab **place/feed** + research-**write** — after packs exist |
| #225 / #134 | Character lifecycle / `list_craftable` — unrelated to stats credit |

## Goal

Make Factorio MCP hand-craft on the mod-owned agent character feed the same **force item production statistics** that Factorio **2.1** `research_trigger` type `craft-item` reads, so crafting a **`lab`** (after `electronics` + `steam-power`) unlocks **`automation-science-pack`** without RCON recipe-enable or force-research cheats. Done means: after a real MCP `craft` of `lab` completes into inventory, `force.get_item_production_statistics(surface).get_input_count("lab")` increases, tech/recipe unlock, and `craft` pack succeeds. **Agents do not merge.**

## Today on `main` (`6eeec81`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.12** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.9** |
| [`craft.lua`](../../factorio-api/mod/factogent-api/craft.lua) | Taxonomy (#227) then `character.begin_crafting{…, silent=true}`. Items appear in inventory when the queue drains. **No** production-stat credit. |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) | `on_tick` only while walk / mine / path jobs run — **no** craft-completion watch. |
| Engine (2.1.25) | `craft-item` triggers use force **item production statistics** (Wube: not spoilage / arbitrary inserts). Furnace plate production **does** unlock `electronics` / `steam-power`. `on_player_crafted_item` requires a `LuaPlayer` — headless mod character never fires it. |
| QA (#235 + retest) | MCP craft `lab` → inventory ≥1; `get_input_count("lab")` stays **0**; pack tech/recipe stay locked (`recipe locked`). Real smelt unlocks for electronics/steam confirmed; missing steam / fake-research is **not** the cause. |

### Root cause (binding)

Headless **mod-owned character** crafting completes products into inventory but **does not** increment force item production input counts. Factorio 2.1 early unlocks that key off `craft-item` (notably **`lab` → `automation-science-pack`**) therefore never complete through the MCP craft path. Machine/furnace production already works; this slice is specifically **agent hand-craft → stats**.

Architecture ([`docs/architecture.md`](../architecture.md)): agent is a visible mod character; a dedicated always-connected agent `LuaPlayer` is **not** required. Do **not** solve this by attaching a fake player controller.

## Contract (binding for implementor)

### Production-stat credit for agent hand-crafts

Whenever the **mod-managed agent character** finishes one or more hand-crafts (queue entry count decreases / entry completes — including engine **intermediate** queue entries), credit the force’s item production statistics for each **item product** of that finished recipe:

1. Resolve `surface` (character’s surface / same as other agent helpers) and `force` (`player`).
2. For each finished craft of recipe `R` producing item products `{name, amount}` (ignore fluids): call  
   `force.get_item_production_statistics(surface).on_flow(name, +amount)`  
   once per finished craft unit (positive = production / input side per LuaFlowStatistics).
3. Credit **at completion time** (when the product would enter inventory), **not** at `begin_crafting` queue time — cancelled / unfinished crafts must not unlock triggers.
4. Cover **all** agent hand-craft products (cable, circuit, gear, belt, **lab**, pack, …), not a hard-coded `lab` special case — future `craft-item` triggers must work the same way.
5. Do **not** double-credit if a live check shows the engine already incremented the same craft (prefer a guard: only credit the delta the agent path is responsible for; if engine count already moved, skip). Primary QA evidence says count stays 0 today — implement for that world.

### Unchanged

- `begin_crafting` remains the queue mechanism (real time / ingredients / intermediates). No same-tick invent products.
- #227 error taxonomy strings and classification order.
- Skill text that says “craft a lab item to unlock pack” — becomes **true** once this ships; only tweak if wording claimed engine auto-stats without our credit.
- Furnace/smelt production paths (already unlock plate triggers).
- Lab **place/feed** / `set_research` (#229).

### Rejected alternatives (do not implement in this slice)

| Alternative | Why not |
|---|---|
| `technologies[…].researched = true` / `recipes[…].enabled = true` on the player path | Cheat unlock; breaks honest Q3b / smoke; contradicted by #227 out-of-scope |
| Spawn / possess a connected agent `LuaPlayer` so `on_player_crafted_item` fires | Rejected by architecture (#62/#77); headless `player_count==0` |
| Credit stats only for recipe id `lab` | Incomplete; any `craft-item` trigger must work |
| Credit at `begin_crafting` time | Unlocks before craft finishes; wrong if queue cancels |

### Versions

- Mod `info.json` **0.3.12 → 0.3.13**
- MCP `SERVER_INFO` **0.3.9 → 0.3.10**; refresh offline version asserts / doc `v0.3.*` markers that pin these.

## In scope

- **Mod:** detect agent craft completions and call `on_flow` per Contract. Preferred shape: extend [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) (and/or a small `craft_stats.lua` helper required from tick) so `on_tick` also runs while the agent has a non-empty crafting queue / active craft watch; snapshot queue fingerprint → on decrease, map finished recipe → products → `on_flow`. Keep early-out when idle (no walk/mine/path **and** no craft watch).
- Optional thin hook from [`craft.lua`](../../factorio-api/mod/factogent-api/craft.lua) to arm the watch when `begin_crafting` queues ≥1 (so tick does not need to poll forever after empty queue).
- **Mod bump** **0.3.13** / MCP **0.3.10**.
- **Docs:** [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) one clear sentence: agent hand-craft credits force item production stats so 2.1 `research_trigger` `craft-item` unlocks work (lab → pack). Skill/smoke only if a line still implies “engine alone” without this bridge.
- **Tests:**
  - **Offline:** Lua source guard that craft-completion path mentions `on_flow` / `get_item_production_statistics` (and version pins **0.3.13** / **0.3.10**).
  - **Live (`FACTOGENT_LIVE=1`):** after MCP (or remote) craft of `lab` with electronics+steam researched, assert `get_input_count("lab")` ≥1 **and** pack recipe becomes craftable (or tech researched) without recipe-enable helper; keep locked-pack taxonomy cases green. Prefer asserting via craft behavior + optional RCON stat probe.
  - **Smoke:** `smoke_red_science` happy path must reach pack **without** a test recipe-enable fallback once this lands (remove/guard any unlock helper that papered over #235).
  - **QA e2e (post-merge):** coordinator-dispatched `qa` retests **#227 Q3b unlock** (electronics → MCP craft lab → pack unlocked) and the smelt-honest retest spirit from [#235](https://github.com/s1rlon/factogent/issues/235) comment / store write-ups — fixture RCON for seed only; acts via MCP.
- **Why one PR:** one completion→stats bridge + version/docs/tests. Expected **≈ 80–250 lines net**.

## Out of scope

- Lab place/feed / `set_research` — [#229](https://github.com/s1rlon/factogent/issues/229).
- Character ensure vs read lifecycle — [#225](https://github.com/s1rlon/factogent/issues/225).
- `list_craftable` — [#134](https://github.com/s1rlon/factogent/issues/134).
- Changing #227 taxonomy strings; assembler/belt factory automation of packs.
- Closing #227 in the feature PR (PM closes after Q3b retest passes).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add craft-completion → `on_flow` credit per Contract (tick watch + optional craft.lua arm); bump mod **0.3.13**.
3. Bump MCP **0.3.10**; offline guards; live regression for lab stats + pack unlock; fix smoke to drop recipe-enable fallback for the honest path.
4. Docs (factorio-api / MCP README; skill only if needed). Feature PR body lists post-merge QA retest for #227 Q3b / #235.
5. Open small `fix:` PR referencing #235. Different-agent review; consultant merges. Do not merge.
6. **After merge:** PM/coordinator dispatches **`qa`** to retest Q3b unlock; then close or keep #227 per results.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] After MCP craft of `lab` completes, `get_input_count("lab")` ≥ previous + crafted count; `automation-science-pack` tech/recipe unlocks without cheat enable.
- [ ] Intermediate agent crafts also credit their item products (not lab-only).
- [ ] #227 taxonomy cases still green; smoke/red-science path holds a pack via honest unlock.
- [ ] Docs state agent craft ↔ production stats; mod **0.3.13** / MCP **0.3.10**; Offline CI green.
- [ ] Feature PR stays reviewable (≪ 500 lines net); conventional commits; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** retests Q3b / #235 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. Close or retarget [#227](https://github.com/s1rlon/factogent/issues/227) after Q3b green.
2. [#229](https://github.com/s1rlon/factogent/issues/229) — lab feed + research-write.
3. [#225](https://github.com/s1rlon/factogent/issues/225) / [#134](https://github.com/s1rlon/factogent/issues/134) — character lifecycle / craftable listing.

## Risks / open questions

- **Detection fidelity:** queue fingerprint must attribute finished units to the correct recipe (including intermediate prerequisites). Prefer comparing previous vs current `crafting_queue` entry counts; if live 2.1.25 exposes a cleaner completion signal without a LuaPlayer, prefer that — do not invent a player.
- **`on_flow` vs triggers:** Wube documents `craft-item` as reading production statistics; furnace path already proves stats→trigger. If `on_flow` increments counts but somehow does **not** advance triggers, that is a **live finding** — escalate for plan amend (do not silently `researched=true`).
- **Tick cost:** craft watch must early-out when idle; only run while queue non-empty or watch armed.
- **Issue Status / labels:** `#235` is sole **`active-plan`**, Status **`Todo`** (planner sets when token allows; else PM). #227 keeps bug labels but not `active-plan`.

## Durable why (staged for PM backport)

**Target page:** `decisions/agent-craft-production-stats.md`

**Decision:** Mod-owned agent hand-crafts must credit force item production statistics (`on_flow`) when crafts complete, so Factorio 2.1 `research_trigger` `craft-item` unlocks work without a connected agent `LuaPlayer` or recipe-enable cheats.

**Why:** `begin_crafting` on a headless character fills inventory but does not update production stats; `on_player_crafted_item` never fires without a player. QA showed furnace plate triggers work while MCP-crafted `lab` left `get_input_count("lab")==0` and pack stayed locked.

**Consequences:** Implementors watch craft completion in the mod tick path and credit products; smoke/QA assert lab→pack without unlock helpers; architecture stays “character, not LuaPlayer”; lab feed / set_research remain #229.
