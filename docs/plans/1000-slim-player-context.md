# Plan: Slim static player prompt, MCP schema, and coordinates-and-terrain token baseline

**GitHub issue:** #1000
**After merge:** #999 @ `a3a2deb`

Plan revision after [#1001](https://github.com/s1rlon/factogent/pull/1001): add post-red-science retain items for `player/instructions.md` so the slim implement PR can land them in one pass. This revision does not trim prompts or edit `player/instructions.md`. Implementation still waits for a new auditor `SIGNOFF` on the revised plan.

## Goal

Cut the static pre-Turn-1 token baseline of `player` sessions roughly in half (**~28.2k → ~14k tokens**) and slim the largest skill (`skill-library/coordinates-and-terrain/SKILL.md`, **~9.8k → ~3.5k tokens**) without losing any critical Factorio 2.1 mechanics or changing any MCP tool name, parameter name, type, enum, return shape, or Lua mod code — and enforce upper byte budgets in `factorio-mcp/test_offline.py` so static prose bloat does not creep back.

## In scope

Measured live baseline on `main` @ `a3a2deb` (after #988, #998, #999):

| Surface | Current size (`a3a2deb`) | Target ceiling |
| --- | ---: | ---: |
| `factorio-mcp/mcp_constants.py` — `json.dumps(TOOLS)` (40 tools) | 74,081 B (~18.5k tok; top-level `description`: 38,556 B, `properties[*].description`: 12,876 B) | **≤ 44,000 B** (~11.0k tok; top-level `description` ≤ 14,000 B, `properties[*].description` ≤ 6,000 B) |
| `factorio-mcp/mcp_constants.py` — `SERVER_INSTRUCTIONS` | 11,963 B (~3.0k tok) | **≤ 4,000 B** (~1.0k tok) |
| `player/instructions.md` | 26,664 B (~6.7k tok) | **≤ 12,000 B** (~3.0k tok) |
| `skill-library/coordinates-and-terrain/SKILL.md` | 39,145 B (~9.8k tok) | **≤ 14,000 B** (~3.5k tok) |

Deliverables (one reviewable PR, ~500–950 net lines changed — well under the 2,000-line CI cap):

1. **`factorio-mcp/mcp_constants.py`**
   - Trim every tool's top-level `description` and verbose `inputSchema.properties[*].description` to crisp 1–2 sentence contracts (behavior, required/default args, critical error/gotcha hints). Strip `#NNN` issue-history citations, multi-paragraph tutorials, and cross-tool essays (which belong in `skill-library/` and `docs/`).
   - **Zero schema contract changes:** keep all 40 tool names, all `inputSchema.properties` keys, types, enums, `required` arrays, and `additionalProperties` semantics identical.
   - Trim `SERVER_INSTRUCTIONS` to ≤ 4,000 B covering only server-wide invariants (coordinate frame, live-state truth over memory/achievements, key tool-selection pointers such as `wait` over `get_state` polling, `get_entity` over deprecated `get_entity_inventory`, `find_patches` vs `find_nearest`, `inspect_terrain`, `place_preview`) without repeating per-tool argument docs.
   - Bump `SERVER_INFO["version"]` sequentially by `+0.0.1` against `origin/main` at implementation time (currently `0.3.122` on `a3a2deb`, so `0.3.123` unless `main` advances first). **Zero Lua mod changes** (`factorio-api/mod/factogent-api/info.json` stays untouched).
2. **`player/instructions.md`** (26,664 B → **≤ 12,000 B**)
   - Removing the duplicated tool-catalog list alone (lines 29–36, ~6.1 KB) is not enough to reach ≤ 12,000 B. Achieve the ceiling by **both** removing the duplicated tool-catalog wall (lines 29–36 — MCP `TOOLS` is the single source of truth for tool signatures/args) **and** tightening/deduplicating verbose prose across the remaining sections (especially lines 9–28 and 37–44: merge duplicate `Optimized builds` paragraphs, condense verbose `ai-memory` syntax boilerplate, condense `chat`/`move`/Clanker/skill-discovery/compounding essays into crisp bullet rules).
   - Preserve **every** behavioral rule semantically intact (in concise form, not verbatim prose): north star, 40h Space Age pacing target, primary SPM scoreboard, inner RSI loop (`plans/`/`layouts/` in `player`/`session1`), bounded 30–45m context-shift handoff (`handoffs/latest.md` from #999), early-game compounding + exact coal-loop geometry, `wait` over `get_state` polling, optimized-build rule, live-state truth, orphan character / no-cheat boundaries, and `file-player-feedback` boundaries.
   - **Explicit semantic retain list for `player/instructions.md`** (every item must remain present in concise form; this list is additive to the preserve line above):
     - **Post-red-science hand-logistics ban (consultant):** after the initial red science phase, mining and moving items by hand is super unoptimal and should not be done. Land this in the slim rewrite in one pass — do not wait for a separate `player/instructions.md` docs PR. The rule is **not** on current `main`; adding it only as a keep of existing prose would drop it.
     - **Post-red-science production path (consultant):** after the initial red science phase, the way to go is electric miners plus belts and inserters, so manual fueling and moving materials by hand are no longer needed. Keep this as its own retain item, not as a substitute for the ban above.
     - Keep both items **distinct** from the earlier hard ban on sustained hand-mining after the first burner drill on a resource patch, and from “no lasting hand-carry bottlenecks once a step is automated.” Those stay as their own retained rules. The new gate is a **phase cutoff**: once the initial red-science phase is done, hand-mining, hand-carrying, and manual fueling stop being an acceptable production path.
     - Concise form must still name the phase (`initial red-science phase` or equivalent `red-science phase`), name **electric miners** plus **belts** and **inserters**, forbid both **mining** and **moving items** by hand, and keep hand actions for placement, lossless pickup/rearrange of placed entities (`pickup-placed-entities`), `pickup_items`, and true setup exceptions. Bootstrap **through** the initial red-science phase stays allowed. After that phase, production mining, fueling, and item logistics belong on electric miners, belts, and inserters.
     - Place the rules once in the Goal section near the SPM / early red-science material. Do not duplicate them under Rules. Recommended concise wording (equivalent shorter phrasing is allowed if every point above survives): **After red science, do not mine or move items by hand.** Once the initial red-science phase is done, the way to go is electric miners plus belts and inserters, so manual fueling and moving materials by hand are no longer needed; mining and moving items by hand after that phase is super unoptimal. Keep hand actions for placement, pickup/rearrange (`pickup-placed-entities`), and true setup exceptions.
3. **`skill-library/coordinates-and-terrain/SKILL.md`** (39,145 B → **≤ 14,000 B**)
   - Existing markdown tables alone total ~10.9 KB verbatim, so hitting ≤ 14,000 B requires **compacting table rows and prose into shorter equivalent rows** (preserving every distinct mechanic, field name, and error code — not copying verbose table sentences verbatim) and stripping `#NNN` historical commentary and redundant worked examples.
   - **Explicit semantic retain list** (every item must remain present in concise form):
     - Coordinate axes, surface/terrain basics, place-as-center (not NW), odd/even `.5` snaps, footprints, `collision_box`/`selection_box`, reach distances, character move speed + tile modifiers.
     - **`drop_position` vs entity `position` including all #998 miner drop cases:**
       1. The three miner drop cases in order: (1) **ground** — drops one ore (not a stack) then blocks (`waiting_for_space_in_destination`) until cleared, explicitly noting that a **resource tile with no receiver is still this ground case**; (2) **belt** — belt moves ore off the drop tile so mining continues; (3) **entity on drop location** (chest, furnace, burner miner) — accepts ore only while it has a free slot; a full slot stalls the source drill in `waiting_for_space_in_destination`.
       2. **`place_preview` `would_drop_on: "ground"` honesty:** means no catchable receiver; does **not** prove the tile is free of ore, a ground pile, or a ghost.
       3. Ground-pile pickup vs `mine` collision recovery (`pickup_items` when pile falls inside a nearby machine's collision box), inserter `pickup_position` → `drop_position`, and fluid `target_position`.
     - Endless-map charting/FoW rules, `ghost-placement` / `setup-mining-drill` cross-links, and concise error-recovery rows.
4. **`factorio-mcp/test_offline.py`**
   - Audit and update prose-mirroring substring assertions (`assertIn(..., consts.SERVER_INSTRUCTIONS)`, `assertIn(..., tool["description"])`, and `player/instructions.md` / `coordinates-and-terrain/SKILL.md` text checks) that pin deleted verbose phrasing. Keep all behavioral, runtime, and structural schema assertions (`inputSchema` properties, types, enums, required keys) intact; for critical safety gotchas (`Deprecated` on `get_entity_inventory`, `water=true` / `type=water`, `no entity named tree`, `default 10` on `mine`, `Omit to fill` / `all available` on `insert`/`take`), retain concise wording in `mcp_constants.py` so both the model and existing tests stay protected.
   - Add an offline contract assertion covering the #998 miner drop cases in `skill-library/coordinates-and-terrain/SKILL.md` (`waiting_for_space_in_destination`, resource-tile ground case, `would_drop_on: "ground"` honesty — also addressing tree-audit nit #1005).
   - Add an offline contract assertion on slimmed `player/instructions.md` that pins the post-red-science retain items: the file must still contain `initial red-science phase` (or `red-science phase`), `by hand`, `super unoptimal`, `electric miners`, `belts`, `inserters`, and `manual fueling`, so the 12 KB rewrite cannot silently drop the consultant rules.
   - Add a dedicated offline **byte-budget regression test** (`TestStaticPromptBudgets`) asserting:
     - `len(json.dumps(consts.TOOLS)) <= 44_000`
     - `len(consts.SERVER_INSTRUCTIONS) <= 4_000`
     - `Path("player/instructions.md").stat().st_size <= 12_000`
     - `Path("skill-library/coordinates-and-terrain/SKILL.md").stat().st_size <= 14_000`

## Out of scope

- Any MCP tool rename, removal, parameter/schema change, or return-payload change.
- Any Lua mod (`factorio-api/mod/`) changes or `info.json` version bump.
- Runtime tool-output truncation/summarization (e.g., compacting `observe` / `observe_map` outputs — separate slice if needed).
- OpenCode / Codex harness compaction settings.
- Other `skill-library/*/SKILL.md` files beyond `coordinates-and-terrain/SKILL.md`.
- Bounded context-shift rotation rules (already merged in #999).
- Editing `player/instructions.md` in this plan-revision PR (the implement PR lands the retain item with the trim).

## Player skills

- **Update in the same implement PR:** [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) — slim from 39,145 B to ≤ 14,000 B via shorter equivalent table rows and deduplicated prose while keeping all Factorio 2.1 mechanics (explicitly including the #998 three miner drop cases, `waiting_for_space_in_destination`, resource-tile ground case, and `would_drop_on: "ground"` honesty).
- Stays **how-only** and **surface-agnostic** (no goals/strategy added; no planet-specific clones).
- The post-red-science retain items (hand-logistics ban, and electric miners plus belts and inserters) are **SI / Goal strategy** in `player/instructions.md`, not a how-skill. Do not add a skill ID or copy the rules into `skill-library/`.
- No new skill ID, so `player/opencode.jsonc`, `qa/opencode.jsonc`, and `skill-library/README.md` allowlists/indices do not change.

## Steps

1. Sync with `origin/main` and record the exact baseline `SERVER_INFO["version"]` in `factorio-mcp/mcp_constants.py` (`0.3.122` on `a3a2deb`).
2. Condense `TOOLS[].description`, verbose `inputSchema.properties[*].description`, and `SERVER_INSTRUCTIONS` in `factorio-mcp/mcp_constants.py` to meet the byte ceilings (`TOOLS` ≤ 44,000 B, `SERVER_INSTRUCTIONS` ≤ 4,000 B) without altering any tool name, property name, type, enum, or `required` list. Bump `SERVER_INFO["version"]` sequentially against `origin/main` (`0.3.123` unless `main` moves first).
3. Compress `player/instructions.md` to ≤ 12,000 B by removing the duplicated tool-catalog block (lines 29–36) and tightening verbose/redundant prose across lines 9–28 and 37–44 into crisp rules while preserving every behavioral, RSI, pacing, compounding, `wait`, and #999 shift-handoff requirement. In the same rewrite, land both post-red-science retain items from the player retain list (mining and moving items by hand is super unoptimal and should not be done; the way to go is electric miners plus belts and inserters, so manual fueling and moving materials by hand are no longer needed), without treating the older burner-drill hand-mine ban or the optimized-build hand-carry line as a substitute.
4. Slim `skill-library/coordinates-and-terrain/SKILL.md` to ≤ 14,000 B by condensing verbose prose and rewriting existing tables into shorter equivalent rows while preserving every item in the semantic retain list (including all #998 miner drop cases, `waiting_for_space_in_destination`, resource-tile ground case, and `would_drop_on: "ground"` honesty).
5. Run `PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py`; update only the prose-mirroring substring assertions in `factorio-mcp/test_offline.py` that referenced deleted verbose essays (keeping all schema-structure, behavioral, and critical-gotcha guards intact), add the #998 miner-drop offline contract check (#1005), add the post-red-science retain-item offline contract check on `player/instructions.md`, and add `TestStaticPromptBudgets` enforcing the four byte ceilings.
6. Verify total PR diff stays well under 2,000 net lines, confirm `factorio-api/mod/` has zero diff, and verify Offline CI is green.

## Done when

- `factorio-mcp/mcp_constants.py`: `len(json.dumps(TOOLS)) <= 44_000`, `len(SERVER_INSTRUCTIONS) <= 4_000`, all 40 tool names and `inputSchema` structures unchanged, and `SERVER_INFO["version"]` bumped sequentially against `origin/main`.
- `player/instructions.md` ≤ 12,000 B with all behavioral, RSI, pacing, compounding, `wait`, and #999 shift-handoff rules preserved, including both post-red-science retain items (mining and moving items by hand is super unoptimal and should not be done; the way to go is electric miners plus belts and inserters, so manual fueling and moving materials by hand are no longer needed).
- `skill-library/coordinates-and-terrain/SKILL.md` ≤ 14,000 B with all semantic retain-list items preserved (including the #998 three miner drop cases, `waiting_for_space_in_destination`, resource-tile ground case, and `would_drop_on: "ground"` honesty).
- `factorio-mcp/test_offline.py` includes `TestStaticPromptBudgets` enforcing all four ceilings plus an offline contract check for the #998 miner drop cases (#1005) and an offline contract check that slimmed `player/instructions.md` still carries the post-red-science retain items (`initial red-science phase` or `red-science phase`, `by hand`, `super unoptimal`, `electric miners`, `belts`, `inserters`, `manual fueling`).
- **Offline CI green** ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) and zero changes under `factorio-api/mod/`.
- Live/playtest check: not required for this static-prose-only slice (zero Lua/runtime logic changes); optional post-merge verification via `factorio_ping` confirming updated `mcp_version` and reduced tool-schema payload size.

## Risks / open questions

- **Over-trimming critical tool gotchas or mechanics:** stripping a genuinely load-bearing warning (e.g., #998 miner drop cases, `find_nearest` `water=true`/`type=water`, `observe` `no entity named tree`, `mine` `default 10`, `insert`/`take` omit-count semantics, `get_entity_inventory` deprecation, `wait` over `get_state` polling) could regress model accuracy. Mitigation: explicitly enumerate critical gotchas in the retain lists above, keep concise 1-line equivalents in `TOOLS`/`SERVER_INSTRUCTIONS`/`SKILL.md`, and pin them with offline contract tests in `test_offline.py`.
- **Dropping the post-red-science retain items during the slim:** current `player/instructions.md` never states the phase cutoff or the electric-miner / belt / inserter path, and the older “never hand-mine that resource again” / “no lasting hand-carry bottlenecks once a step is automated” lines are easy to treat as already covering them. Mitigation: keep both on the player retain list, land them in the same implement PR as the trim, and pin the load-bearing phrases with an offline contract test.
- **Table/prose density under tight ceilings:** compressing ~10.9 KB of verbatim tables in `coordinates-and-terrain/SKILL.md` into ≤ 14 KB total and 26.7 KB of `player/instructions.md` into ≤ 12 KB requires genuine rewriting into crisp equivalent phrasing rather than light copy-editing. Mitigation: explicitly authorize shorter equivalent table rows and deduplicated bullet rules in the plan while verifying zero dropped semantics in PR review.
- **Parallel `SERVER_INFO["version"]` bump:** `#1000` is labeled `parallel`; if another MCP PR merges first, rebase and bump `SERVER_INFO["version"]` sequentially against `origin/main`.

## Durable decision

- **Decision:** Keep MCP `TOOLS` as the single source of truth for tool signatures/arguments, cap static pre-Turn-1 prompt/schema surfaces with automated offline byte-budget tests (`TOOLS` ≤ 44 KB, `SERVER_INSTRUCTIONS` ≤ 4 KB, `player/instructions.md` ≤ 12 KB, `coordinates-and-terrain/SKILL.md` ≤ 14 KB), and keep multi-paragraph tutorials and `#NNN` history in `skill-library/` and `docs/` rather than MCP tool descriptions.
- **Why:** Unbounded per-PR prose additions inflated the static pre-Turn-1 baseline to ~28.2k tokens (plus ~9.8k for `coordinates-and-terrain`), accelerating context exhaustion and compaction loss during `victory-run` sessions.
- **Consequences:** Future feature PRs adding MCP tools or instructions must write concise 1–2 sentence tool descriptions and stay within the CI-checked byte budgets (or explicitly justify a budget bump when adding genuinely new tools). *(Staged in git for PM backport to `decisions/`.)*
