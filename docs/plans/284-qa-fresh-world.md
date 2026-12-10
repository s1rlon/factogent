# Plan: QA start on a fresh/known Factorio world

**GitHub issue:** [#284](https://github.com/s1rlon/factogent/issues/284)
**After merge:** [#283](https://github.com/s1rlon/factogent/pull/283) @ `9e5b2c5` (character tick-loop reliability / #198). Prior start-hygiene peer [#266](https://github.com/s1rlon/factogent/issues/266) shipped loaded `mod_version` on `ping` ([#281](https://github.com/s1rlon/factogent/pull/281)) — process/mod drift only; **world/save resume remains unguarded**.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#284](https://github.com/s1rlon/factogent/issues/284) the sole `active-plan`.** Board currently has **no** open Issue labelled `active-plan` (verified at plan time). Clear `active-plan` from any other Issue if one appears before this plan merges. Do **not** fold [#226](https://github.com/s1rlon/factogent/issues/226), [#261](https://github.com/s1rlon/factogent/issues/261), or remaining QA product bugs into this feature PR.

| Queue | Why separate |
|---|---|
| **#284 (this plan)** | QA Start resumes dirty `.cache/saves/agent.zip` — research/entities/inventory unknown; fixture RCON cannot sanitize map/tech |
| [#226](https://github.com/s1rlon/factogent/issues/226) | Symptom of dirty resume (starter/dev inventory confusing phase-0 gates) — **closes or shrinks once fresh baseline is mandatory**; do not re-implement inventory grant here |
| [#266](https://github.com/s1rlon/factogent/issues/266) (shipped) | Stale **Factorio process / mod** identity — complementary start hygiene; keep that contract |
| [#261](https://github.com/s1rlon/factogent/issues/261) | Lab fixture / tech-prereq smoke path — may assume a known world after this ships |

## Goal

Ensure coordinator-dispatched **`qa`** always begins on a **fresh/known disposable map** (or an **explicitly opted-in known fixture save**), not whatever the previous session left in `.cache/saves/agent.zip`. Done means: operators/harness have a single documented wipe+recreate path; `start-server` can force recreate via env; QA Start **probes baseline and fail-closes** on dirty world (research / placed machines / non-baseline inventory) unless the mission opts into a fixture; docs for local + Cloud + Compose name the gate. **Agents do not merge.**

## Today on `main` (`9e5b2c5`)

| Piece | Behavior |
|---|---|
| [`start-server.sh`](../../factorio-api/scripts/start-server.sh) | `SAVE=.cache/saves/agent.zip`; **`--create` only when missing**; else resumes prior map. Autosave enabled (`autosave_interval: 10`, 3 slots) |
| Compose [`entrypoint.sh`](../../factorio-api/compose/entrypoint.sh) | Same create-if-absent pattern on named volume `saves/agent.zip` |
| Ops ([`operations.md`](../operations.md)) | Already: delete `agent.zip` so map-gen recreate picks up peaceful — **not** a QA Start gate |
| Cloud ([`cursor-cloud.md`](../cursor-cloud.md)) | Live e2e / QA: start Factorio in background; stop via `kill -TERM` (saves map on shutdown). No fresh-world step |
| QA Start ([`qa/instructions.md`](../../qa/instructions.md)) | `ping` → compare **`mcp_version` + `mod_version`** (#224/#266). **No** world/save freshness check |
| Fixture RCON | Can seed inventory for a slice — **cannot** undo researched tech, placed entities, or unknown map layout |
| Freeplay starters ([#102](https://github.com/s1rlon/factogent/issues/102)) | Fresh character gets known starter dump — **survives save/load**; dirty resume keeps prior inventory/progress |

### Root cause (binding)

`start-server.sh` / Compose entrypoint treat `agent.zip` as durable across runs. Long-lived / Cloud Factorio **saves on stop**, so the next QA session silently loads prior research, factories, and inventory. That is the same **start-hygiene** family as #266 (unknown environment → false pass/fail), but the unknown is **map state**, not mod version. Inventory spawn/give cannot restore a known tech tree or empty factory.

## Contract (binding for implementor)

### 1. Default QA world = fresh disposable create

**Known baseline** after wipe+recreate (peaceful `map-gen-settings.dev.json` + `factogent-api`):

| Signal | Fresh expectation |
|---|---|
| Map | New `agent.zip` created with committed map-gen (peaceful until [#97](https://github.com/s1rlon/factogent/issues/97)) |
| Research | Force `player`: **no** `researched` / `current` / `queued` tech (vanilla freeplay start). **`available` techs are normal** — never treat them as dirty |
| Structures | No player-built machines in a **bound observe window** (radius ≤ 64, `force=player`, machine name/type filter — see §3) |
| Inventory | Exact [#102](https://github.com/s1rlon/factogent/issues/102) freeplay starters only (table in §3) — **not** empty, and **not** mid-campaign loot |

Deleting the zip **while Factorio is still running does nothing useful** (in-memory map keeps dirt). Sequence is always:

```text
1. Stop Factorio (TERM → shutdown save finishes)
2. Delete disposable save(s)
3. Start start-server.sh / compose up (create path runs)
4. Wait for RCON; then QA Start probes
```

### 2. Operator wipe path (script + env)

Ship **one** small helper (prefer [`factorio-api/scripts/reset-qa-world.sh`](../../factorio-api/scripts/reset-qa-world.sh) name; kebab script next to `start-server.sh`):

1. Refuse to wipe if Factorio appears still bound to the configured RCON port (or document “stop first” and exit non-zero if `agent.zip` is locked / process detected) — **do not** race-delete under a live server.
2. Delete `.cache/saves/agent.zip`.
3. Also delete `.cache/saves/_autosave*.zip` under the same saves dir (hygiene; start-server loads `agent.zip` only, but leftover autosaves confuse operators).
4. Print next step: run `factorio-api/scripts/start-server.sh` (create path). Do **not** `exec` Factorio from the reset script (keeps stop/start ownership clear for Cloud tmux).
5. No secrets/paths beyond repo-relative `.cache/…` in stdout.

Also add **`FACTOGENT_FRESH_SAVE=1`** to [`start-server.sh`](../../factorio-api/scripts/start-server.sh): when set, if `$SAVE` exists, delete it (and the same `_autosave*` set) **before** the create-if-missing block, then create. Default unset → today’s resume behavior (completion `player` / join-and-watch may still want a durable demo map). Document that QA / live e2e Cloud recipes should prefer fresh.

**Live-server refuse (binding — same rule as `reset-qa-world.sh`):** before any `FACTOGENT_FRESH_SAVE=1` delete, **refuse non-zero** if RCON on the configured port answers (reuse the same conservative check as the reset script). Cold-start only — do **not** unlink `$SAVE` / autosaves under a live Factorio (in-memory dirty map would later TERM-write the zip back). Prefer a shared tiny helper (e.g. sourced function) so reset script and `start-server.sh` cannot drift.

**Compose:** document wipe of the named data volume / `saves/agent.zip` inside the volume (existing compose README wipe note). Optional: honor the same env in `entrypoint.sh` if cheap — **in scope** when it stays a few lines **and** shares the live-refuse rule; otherwise docs-only for Compose is enough for SIGNOFF.

### 3. QA Start gate (instructions + README)

Extend [`qa/instructions.md`](../../qa/instructions.md) **Start** (after version pin checks, **before** optional Fixture setup):

1. **Assume** the operator/coordinator already ran wipe+recreate (or `FACTOGENT_FRESH_SAVE=1` cold restart) unless the mission text explicitly opts into a **known fixture save**.
2. **Probe baseline** with existing MCP tools only (no new MCP tool). Start is **pre-fixture** — do not excuse inventory/structure dirt because a later fixture step will seed items.

   **Research (binding filters):**
   - Call `get_research` with **`filter: ["researched","current","queued"]`** (and/or check envelope `current_research` / non-empty `queue` / `get_state.forces[]` progress).
   - **Dirty** iff any row matches those states, or current/queued is non-empty.
   - **Do not** use the default `get_research` filter (`current+queued+available`). Fresh freeplay always has **`available`** techs — treating `available` as dirty always fail-closes. `set_research` dirt queues research without setting `researched=true`, so researched-only also misses mid-run dirt.

   **Structures (bound observe):**
   - `observe_counts` and/or short `observe` at the agent position with **radius ≤ 64** (observe max), **`force=player`**, and a concrete machine **name/type filter** covering at least: `stone-furnace`, `burner-mining-drill`, `assembling-machine-*`, `lab`, belts/inserters as cheap extras.
   - Any matching player-built entity in that window → **dirty**. Do not scan vague “near” with unfiltered defaults.

   **Inventory (#102 starters — binding table):**

   | Item | Count | Inventory |
   |---|---|---|
   | `iron-plate` | 8 | main |
   | `wood` | 1 | main |
   | `burner-mining-drill` | 1 | main |
   | `stone-furnace` | 1 | main |
   | `pistol` | 1 | guns (equipped) |
   | `firearm-magazine` | 10 | ammo |

   - **Dirty** if counts clearly exceed that table, include advanced/non-starter items, or show mid-campaign loot while missing the starter shape. Baseline is this table — **not** empty inventory.

3. On dirty: **blocking finding** via `file-player-feedback` (or stop + handoff if shell denied) — tell operator to stop Factorio, run `reset-qa-world.sh` (or cold `FACTOGENT_FRESH_SAVE=1`), restart. **Do not** continue verify/break on an unknown map.
4. **Opt-in fixture save:** only when the PM/mission names a specific known save or “reuse current world”; then skip the wipe requirement but still record that choice in the handoff. Default remains fresh. Fixture RCON seeding (workflow step 3) runs **only after** Start baseline passes.

Do **not** widen `qa/opencode.jsonc` shell to allow `rm` / `start-server` in this slice — wipe stays **operator/coordinator** (or Cloud setup shell before dispatching `qa`). QA’s job is **detect + refuse**, same pattern as version drift (#266).

### 4. Docs surfaces

| Doc | Change |
|---|---|
| [`qa/README.md`](../../qa/README.md) | Launch recipes: wipe/reset **before** Terminal A `start-server` (local + Cloud) |
| [`docs/cursor-cloud.md`](../cursor-cloud.md) | QA / live e2e: stop → `reset-qa-world.sh` or `FACTOGENT_FRESH_SAVE=1` → start |
| [`docs/operations.md`](../operations.md) | Tie existing “delete agent.zip” note to **QA mandatory fresh baseline** |
| Compose README | Point QA/demo operators at volume wipe when they need a clean map |
| Optional one-line [`docs/architecture.md`](../architecture.md) QA bullet | Fresh disposable save at Start |

### 5. Tests / verification

- **Offline:** no Factorio required — if the reset script is pure bash, a tiny shellcheck-friendly smoke or unittest that invokes the script against a temp fake `.cache/saves` tree (create dummy `agent.zip` + `_autosave1.zip`, assert deleted, exit 0) is enough. Prefer keeping it under `factorio-api/` tests or a `bash` snippet documented in Done when — **do not** invent a heavy framework.
- **Live (optional / local gate):** after reset+start, QA Start probes pass on a brand-new map (filtered research empty; no player machines in r≤64; inventory matches #102 table). After placing a furnace → structure dirty. After `set_research` (queued, not necessarily researched) → research dirty via `current`/`queued` filters. Map-tolerant; never paste RCON password.
- **Fresh-save live refuse:** with Factorio already up, `FACTOGENT_FRESH_SAVE=1 start-server.sh` exits non-zero and leaves `agent.zip` untouched.
- Offline CI: green if any new unittest is added; docs-only portions need no Python suite.

### Rejected / deferred

| Alternative | Why not |
|---|---|
| In-map Lua “soft reset” (destroy all entities / unresearch) via RCON every Start | Brittle vs true map-gen recreate; easy to miss force/chart/pollution; larger mod surface |
| New MCP `reset_world` tool | Wrong layer; needs process stop + filesystem; secrets/ops belong outside MCP |
| Widen QA allowlist to `rm` / start Factorio | Escalates lockdown; operator/coordinator owns process lifecycle (#266 pattern) |
| Requiring empty inventory | Conflicts with #102 freeplay starters — baseline is **starters**, not empty |
| Fixing #226 inventory semantics / #261 lab fixture in this PR | Separate Issues; fresh world unblocks them |
| Committing a golden `agent.zip` fixture | Large binary; map-gen create from JSON is already the SoT |

## In scope

- `factorio-api/scripts/reset-qa-world.sh` (+ executable bit) with live-RCON refuse.
- `FACTOGENT_FRESH_SAVE=1` create-force in `start-server.sh` with the **same** live-RCON refuse before delete (shared helper preferred; Compose entrypoint **if** cheap + same refuse).
- QA Start baseline probe + refuse/file-on-dirty in `qa/instructions.md` (bound research filters, #102 inventory table, observe r≤64 / force=player).
- Launch/ops/cloud/compose docs wiring.
- Tiny offline test or scripted assertion for wipe helper when practical.
- **Why one PR:** docs + thin shell + Start gate. Expected **≪ 250 lines net**. No mod/`SERVER_INFO` bump required unless implementor touches MCP (should not).

## Out of scope

- Soft-reset remotes, new MCP tools, auto-restart daemons, file-watchers.
- Changing freeplay starter grant (#102) or character recreate helpers.
- Completion `player/` forced-fresh every session (may keep durable local saves) — only document that **QA** defaults to fresh.
- Combat / non-peaceful worlds (#97).
- Implementing product fixes for #226 / #261 / other `qa`-labelled bugs.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `reset-qa-world.sh` + shared live-RCON refuse; wire `FACTOGENT_FRESH_SAVE=1` into `start-server.sh` with the same refuse before any delete (Compose entrypoint if cheap).
3. Update `qa/instructions.md` Start (pre-fixture) with bound research filters / observe window / #102 table + dirty → blocking finding; update `qa/README.md` launch order.
4. Update `docs/cursor-cloud.md`, `docs/operations.md`, compose README (architecture one-liner optional).
5. Add minimal wipe-helper test if practical; open small `docs:`/`feat:` PR referencing #284. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Documented stop → wipe (`reset-qa-world.sh` and/or cold `FACTOGENT_FRESH_SAVE=1`) → start sequence exists for local + Cloud QA.
- [ ] `start-server.sh` with `FACTOGENT_FRESH_SAVE=1` recreates `agent.zip` instead of resuming **only when RCON is down**; refuses non-zero (no delete) when RCON answers — same live-refuse as `reset-qa-world.sh`.
- [ ] `qa/instructions.md` Start (pre-fixture) fail-closes on: `get_research` with `filter: ["researched","current","queued"]` hits; player machines in observe r≤64 + force/name filter; inventory outside the #102 starter table — unless mission opts into a known fixture. Default `available` filter explicitly forbidden for this probe.
- [ ] Ops/cloud/QA README point at the wipe gate (existing peaceful delete note tied to QA).
- [ ] Feature PR reviewable (≪ 500 lines net); agents do not merge.

## Risks / open questions

- **Live Factorio detection:** port/PID checks differ on Cloud vs LAN Compose — keep **one** shared conservative check (refuse wipe/FRESH_SAVE if RCON answers) and document manual TERM when detection is ambiguous.
- **Mission opt-in reuse:** rare; require explicit PM/mission text so default stays fresh.
- **Compose volume wipe:** destructive for demo hosts — document clearly; do not make compose `down -v` the only Cloud path.
- **Issue Status `Todo`:** Cloud tokens often lack Projects write — **PM/consultant** set GitHub Project Status to `Todo` if needed. Labels: `#284` is sole **`active-plan`**.

## Durable why (staged for PM backport)

**Target page:** `decisions/qa-fresh-known-world-at-start.md`

**Decision:** QA default Start requires a **fresh disposable Factorio save** (stop → delete `agent.zip` (+ autosaves) → recreate via cold `start-server` / `FACTOGENT_FRESH_SAVE=1`, both refusing wipe while RCON is live). QA Start (pre-fixture) probes `get_research` with `researched|current|queued` only, player machines in observe r≤64, and the #102 starter inventory table, and **refuses** dirty worlds unless the mission explicitly opts into a known fixture. Wipe is operator/coordinator-owned; no new MCP reset tool.

**Why:** Resumed saves silently carry research, factories, and inventory, so per-feature adversarial results are not comparable and fixture RCON cannot restore a known map — same start-hygiene class as #266 process/mod drift.

**Consequences:** Cloud/local QA launch recipes gain a wipe step; completion `player` may still resume durable saves; operators must not leave long-lived dirty maps attached to QA; #226-style false phase-0 satisfaction should drop once fresh is mandatory.
