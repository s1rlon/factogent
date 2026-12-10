# Plan: Lab feed + set_research MCP

**GitHub issue:** [#229](https://github.com/s1rlon/factogent/issues/229)
**After merge:** [#247](https://github.com/s1rlon/factogent/pull/247) @ `4236183` (character world-ready bootstrap / #225). Prior unlock path: craft taxonomy [#227](https://github.com/s1rlon/factogent/issues/227) / [#233](https://github.com/s1rlon/factogent/pull/233); agent craft → production stats [#235](https://github.com/s1rlon/factogent/issues/235) (lab item → pack recipe). Board: [#199](https://github.com/s1rlon/factogent/issues/199) still tracks the broader post–phase-0 primitive gap (`set_recipe`, rotate/pickup, …).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#229](https://github.com/s1rlon/factogent/issues/229) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed [#225](https://github.com/s1rlon/factogent/issues/225)). Do **not** fold [#199](https://github.com/s1rlon/factogent/issues/199)’s whole checklist, [#227](https://github.com/s1rlon/factogent/issues/227) retest leftovers, or `set_recipe` / rotate / pickup into this feature PR.

| Queue | Why separate |
|---|---|
| **#229 (this plan)** | Critical path: feed science packs into a placed lab + queue research so red-science research can actually run |
| #199 (remainder) | Audit umbrella — still open for `set_recipe`, entity rotate / ground pickup, and sequencing notes; not the delivery Issue |
| #227 | Craft taxonomy / Q3b retest — packs must exist, but craft is not this slice |
| #198 (remainder) | Character tick/mine/place reliability after bootstrap |

## Goal

Unlock the **first lab-consuming research** path through Factorio MCP without RCON cheats: after the agent has packs and can place a `lab`, it can **insert packs into the lab’s input inventory** and **queue a technology** (`set_research`), then verify progress via existing `get_state` force fields (`current_research`, `research_progress`). Done means: lab `insert`/`get_entity_inventory` use Factorio 2.1 `lab_input`; a new MCP write tool queues research on force `player`; offline + live gates prove feed + queue; docs teach the compose path. **Agents do not merge.**

## Today on `main` (`4236183`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.14** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.11**; tools include `insert` / `take` / `get_entity_inventory`; **no** research-write tool |
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | `lab` is in `CRAFTER_INV_TYPES`, so `input` resolves via **`defines.inventory.crafter_input`** — wrong for labs. Factorio 2.1 exposes **`defines.inventory.lab_input`** (separate from `crafter_input`). Lab feed is therefore broken / `no inventory` / wrong slot even when a lab is placed |
| [`control.lua`](../../factorio-api/mod/factogent-api/control.lua) `get_state` | Per-force `current_research` + `research_progress` already readable |
| Research write | **None.** LuaForce APIs exist (`add_research`, `research_queue`, `cancel_current_research`) but are not remoted or MCP-wrapped |
| Obtain lab | Craft `lab` + `place` already exist (honest unlock after #235 stats credit). Fixture free lab is **not** required |
| QA [#229](https://github.com/s1rlon/factogent/issues/229) | No research tool surface; could not place/feed a lab honestly in that session (also blocked by then-open craft/unlock issues) |

### Root cause (binding)

Two missing write surfaces, not a missing “research progress” read:

1. **Lab inventory alias:** treating `lab` like a crafter (`crafter_input`) does not map to `lab_input`, so MCP `insert` cannot feed packs.
2. **No research queue write:** labs only consume packs toward a **queued** technology; without `add_research` (or equivalent), progress stays idle even with a full lab.

Architecture stays character + machine tools: feed via existing `insert` (fixed resolution); queue via a thin new MCP/mod action — **not** `technologies[…].researched = true`.

## Contract (binding for implementor)

### 1. Lab inventory resolution (feed)

In [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua):

1. For `entity.type == "lab"` and MCP key `input`, resolve **`entity.get_inventory(defines.inventory.lab_input)`** only.
2. Remove `lab` from the path that uses `defines.inventory.crafter_input` / `crafter_output` (keep those for assembling-machine / furnace / rocket-silo as today).
3. Lab `fuel` / `output`: remain **nil** → `no inventory` (labs are not fueled crafters; no inventing an output key).
4. Lab `input` stays subject to existing reach / force / all-or-nothing insert-take rules (#196). Crafter `output` take-only (#208) continues to apply only to true crafter types — labs should not hit the crafter-output insert guard via a false `CRAFTER_INV_TYPES` membership.
5. `get_entity_inventory` on a lab must return an `input` contents object when `lab_input` exists (packs visible after insert).

Do **not** add a separate MCP tool named `lab_feed` if `insert` + correct `lab_input` is enough. Prefer one inventory surface.

### 2. `set_research` MCP + mod remote

Add a write tool **`set_research`**:

| Field | Rule |
|---|---|
| Arg `name` | Required string — technology prototype id (e.g. `automation`) |
| Force | Always force **`player`** (same as other agent tools; no force arg) |
| Success | Call `force.add_research(name)` (or write `research_queue` equivalently so `name` becomes current/queued). Return compact JSON: `{ name, queued: true, current_research, research_progress }` (names as today) |
| Failures (stable strings) | `bad arguments` (missing/non-string name); `unknown technology` (not in `force.technologies`); `cannot research` when `add_research` returns false / tech already researched / prerequisites unmet / research disabled — **do not** cheat-enable or set `researched=true` |
| Side effects | No free packs, no lab spawn, no recipe unlock cheats |

Wire: mod domain helper (prefer small `research.lua` required from `control.lua`) + `remote` `factogent.set_research` + MCP schema in `mcp_constants.py` + action dispatch peer to `craft`/`place`. Add to `ACTION_TOOLS` / server instructions one sentence: queue research with `set_research`, feed labs with `insert`/`inventory=input`, poll `get_state.forces[]`.

**Out of this tool:** cancel research, reorder full queue, list all technologies, `set_recipe`, module slots.

### 3. Reads — `get_research` (consultant expand on feature PR)

**Consultant direction (PR #251):** ship **`get_research`** in the same PR as `set_research` (supersedes the earlier “no get_research unless auditor forces it” note).

| Field | Rule |
|---|---|
| Arg `filter` | Optional string or array of `current` / `queued` / `locked` / `researched` / `available` (OR across values). Default: `current+queued+available` |
| Arg `name` | Optional technology id — narrow to one tech (`unknown technology` if missing) |
| Force | Always **`player`** |
| Success | `{ current_research, research_progress, research_enabled, queue, filter, matched, technologies[] }` where each tech has `prerequisites`, `science_cost` `{count, energy, ingredients[{name,amount}]}`, and status flags |
| Side effects | Read-only; no spawn; no cheats |

`get_state` force fields remain a compact progress poll. Prefer `get_research` for browsing / prereqs / pack cost.

### 4. Versions / docs

- Mod `info.json`: **0.3.14 → 0.3.16** (lab_input + get/set research on the feature PR)
- MCP `SERVER_INFO`: **0.3.11 → 0.3.13** (get_research + set_research)
- Docs: [`docs/factorio-api.md`](../factorio-api.md), [`factorio-mcp/README.md`](../../factorio-mcp/README.md), architecture tool list bullet if it enumerates writes — lab `input` = `lab_input`; `set_research` queues via `add_research`. Touch `player/` / `qa/` instructions only if a one-liner prevents repeating #229’s “no research tool” dead end.
- Offline version pin site (#240) keeps reading `info.json` / `SERVER_INFO` — no new scattered literals.

## In scope

- Fix lab inventory alias in `entity_inventory.lua` (+ any offline Lua source guards that assert `lab_input`).
- New mod `set_research` remote + MCP tool + schemas/dispatch/docs.
- Version bumps **0.3.16** / **0.3.13**.
- **Tests:**
  - **Offline CI green** (`.github/workflows/ci.yml`): tools listed; schema/`ACTION_TOOLS`; Lua mentions `lab_input` + `add_research` + get_research filters; version pins.
  - **Live (`FACTOGENT_LIVE=1`):** place or fixture a `lab` + give packs in character main (test-only RCON give OK); MCP `insert` `automation-science-pack` → lab `input`; `get_entity_inventory` shows packs; `get_research` available/current filters show prereqs + science_cost; `set_research` `automation` → `get_state` / `get_research` show `current_research`; unknown / already-researched paths return stable errors without `researched=true` cheats. Prefer advancing progress with packs present when the live server can run long enough; if tick budget is tight, assert queue + non-zero progress or documented wait helper.
  - **QA (post-merge):** coordinator-dispatched `qa` retests #229 spirit — place lab, feed pack, set research, verify via live reads (no achievements).
- **Why one PR:** one inventory fix + one write tool + versions/docs/tests. Expected **≈ 150–350 lines net**.

## Out of scope

- `set_recipe`, rotate, deconstruct, ground item pickup — [#199](https://github.com/s1rlon/factogent/issues/199) follow-ups (separate Issues).
- Cancel / reorder research queue UI (browse/filter is `get_research` on this PR).
- Goal-stack / critic milestone “automation researched” curriculum expansion (optional thin follow-up; not required to ship primitives).
- Fixture free lab in starter inventory (#226 hygiene stays separate).
- Closing #199 in the feature PR (PM may check off the lab/research bullet after merge).
- Cheat `researched=true` / recipe-enable on the player path.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Fix lab → `lab_input` resolution; keep crafter types on `crafter_input` / output rules.
3. Add `research.lua` (or equivalent) + `set_research` remote; MCP tool + `ACTION_TOOLS` + server instructions.
4. Bump mod **0.3.15** / MCP **0.3.12**; offline guards; live lab-feed + set_research cases.
5. Docs (factorio-api / MCP README; instructions only if needed). Feature PR body lists post-merge QA for #229.
6. Open small `feat:` PR referencing #229. Different-agent review; consultant merges. Do not merge.
7. **After merge:** PM/coordinator dispatches **`qa`** on lab feed + research; retarget `active-plan`; advance #199 checklist as appropriate.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] MCP `insert` into a reachable `lab` with `inventory=input` moves science packs into `lab_input`; `get_entity_inventory` shows them.
- [ ] MCP `get_research` filters + prereqs/science_cost; `set_research` queues a researchable tech on force `player`; `get_state` / `get_research` reflect `current_research` / progress; cheat unlocks are unused.
- [ ] Stable errors for unknown / not-researchable techs; Offline CI green; mod **0.3.16** / MCP **0.3.13**.
- [ ] Docs state lab feed + get/set research compose path; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** exercises #229 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#199](https://github.com/s1rlon/factogent/issues/199) — open small Issues for `set_recipe`, rotate / pickup as next critical-path or parallel slices.
2. Goal-stack / critic “first red-science research completed” milestone once primitives are QA-green.
3. [#198](https://github.com/s1rlon/factogent/issues/198) remainder; [#227](https://github.com/s1rlon/factogent/issues/227) close after residual craft QA.

## Risks / open questions

- **`add_research` vs `research_queue` write:** Prefer `force.add_research(name)` and return whether it became current. If live 2.1.25 silently drops unresearchable techs, map that to `cannot research` (detect via queue/current unchanged).
- **Lab power:** unpowered labs do not consume packs — live tests should place near power or document “queued but progress stays 0 until powered” so QA does not file a false feed bug. Do **not** invent a free-energy cheat in this slice; power is compose (`place` pole / burner generator) or fixture.
- **Numeric define collisions:** do not fall back from `lab_input` to `crafter_input`; keep type gates strict (lesson from #195).
- **Issue Status:** `#229` is sole **`active-plan`**, Status **`Todo`** when Projects write is available (else PM). Cloud tokens often lack Status write.

## Durable why (staged for PM backport)

**Target page:** `decisions/lab-feed-set-research.md`

**Decision:** Lab feeding reuses MCP `insert`/`take`/`get_entity_inventory` with Factorio 2.1 `defines.inventory.lab_input` for `type=="lab"`; research browse uses `get_research` (filters + prereqs/science cost); research starts via `set_research` wrapping `LuaForce.add_research` on force `player`. Compact progress also on `get_state`. No `researched=true` cheat on the play path.

**Why:** #229 / #199 — packs and labs are reachable after craft/place unlocks, but research cannot run without a correct lab inventory alias and a queue write; consultant expanded the feature PR to include a filtered tech browser. `crafter_input` is the wrong define for labs.

**Consequences:** Implementors fix the alias and add get/set research tools; QA can complete “first red-science research” without silent-command; `set_recipe` / rotate remain later Issues under #199.
