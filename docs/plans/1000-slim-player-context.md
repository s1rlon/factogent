# Plan: Slim static player prompt, MCP schema, and coordinates-and-terrain token baseline

**GitHub issue:** #1000
**After merge:** #990 @ `67ab28b`

## Goal

Cut the static pre-Turn-1 token baseline of `player` sessions roughly in half (**~27.8k → ~14k tokens**) and slim the largest skill (`skill-library/coordinates-and-terrain/SKILL.md`, **~9.6k → ~3.5k tokens**) without changing any MCP tool name, parameter name, type, enum, return shape, or Lua mod code — and enforce upper byte budgets in `factorio-mcp/test_offline.py` so static prose bloat does not creep back.

## In scope

Measured baseline on `main` @ `67ab28b`:

| Surface | Current size | Target ceiling |
| --- | ---: | ---: |
| `factorio-mcp/mcp_constants.py` — `json.dumps(TOOLS)` (40 tools) | 73,307 B (~18.3k tok; top-level `description`: 37,916 B, `properties[*].description`: 12,798 B) | **≤ 44,000 B** (~11.0k tok; top-level `description` ≤ 14,000 B, `properties[*].description` ≤ 6,000 B) |
| `factorio-mcp/mcp_constants.py` — `SERVER_INSTRUCTIONS` | 11,782 B (~3.0k tok) | **≤ 4,000 B** (~1.0k tok) |
| `player/instructions.md` | 26,066 B (~6.5k tok) | **≤ 12,000 B** (~3.0k tok) |
| `skill-library/coordinates-and-terrain/SKILL.md` | 38,579 B (~9.6k tok) | **≤ 14,000 B** (~3.5k tok) |

Deliverables (one reviewable PR, ~500–900 net lines changed — well under the 2,000-line CI cap):

1. **`factorio-mcp/mcp_constants.py`**
   - Trim every tool's top-level `description` and verbose `inputSchema.properties[*].description` to crisp 1–2 sentence contracts (behavior, required/default args, critical error/gotcha hints). Strip `#NNN` issue-history citations, multi-paragraph tutorials, and cross-tool essays (which belong in `skill-library/` and `docs/`).
   - **Zero schema contract changes:** keep all 40 tool names, all `inputSchema.properties` keys, types, enums, `required` arrays, and `additionalProperties` semantics identical.
   - Trim `SERVER_INSTRUCTIONS` to ≤ 4,000 B covering only server-wide invariants (coordinate frame, live-state truth over memory/achievements, key tool-selection pointers such as `wait` over `get_state` polling, `get_entity` over deprecated `get_entity_inventory`, `find_patches` vs `find_nearest`, `inspect_terrain`, `place_preview`) without repeating per-tool argument docs.
   - Bump `SERVER_INFO["version"]` sequentially by `+0.0.1` against `origin/main` at implementation time (currently `0.3.121` on `67ab28b`, so `0.3.122` if nothing else bumps it first). **Zero Lua mod changes** (`factorio-mod/info.json` stays untouched).
2. **`player/instructions.md`**
   - Remove the duplicated ~15 KB per-tool catalog wall (MCP `TOOLS` is the single source of truth for tool signatures and arguments).
   - Keep **every** behavioral rule intact: north star, 40h Space Age pacing target, primary SPM scoreboard, inner RSI loop (`plans/`/`layouts/` in `player`/`session1`), bounded context-shift handoff (`handoffs/latest.md`, coordinating cleanly with PR #999), early-game compounding + exact coal-loop geometry, `wait` over `get_state` polling, optimized-build rule, live-state truth, and `file-player-feedback` boundaries.
3. **`skill-library/coordinates-and-terrain/SKILL.md`**
   - Deduplicate repeated coordinate/footprint/reach/collision examples and strip `#NNN` historical commentary while retaining every actionable Factorio 2.1 mechanic: coordinate axes, center vs NW placement, odd/even `.5` snaps, `collision_box`/`selection_box`, reach distances, character move speed + tile modifiers, `drop_position` vs entity `position`, charting/FoW rules, ghost-placement cross-link, and error-recovery table.
4. **`factorio-mcp/test_offline.py`**
   - Audit and update prose-mirroring substring assertions (`assertIn(..., consts.SERVER_INSTRUCTIONS)`, `assertIn(..., tool["description"])`, and `player/instructions.md` / `coordinates-and-terrain/SKILL.md` text checks) that pin deleted historical phrasing. Keep all behavioral, runtime, and structural schema assertions (`inputSchema` properties, types, enums, required keys) intact; for critical safety gotchas (`Deprecated` on `get_entity_inventory`, `water=true` / `type=water`, `no entity named tree`, `default 10` on `mine`, `Omit to fill` / `all available` on `insert`/`take`), retain concise wording in `mcp_constants.py` so both the model and existing tests stay protected.
   - Add a dedicated offline **byte-budget regression test** (`TestStaticPromptBudgets`) asserting:
     - `len(json.dumps(consts.TOOLS)) <= 44_000`
     - `len(consts.SERVER_INSTRUCTIONS) <= 4_000`
     - `Path("player/instructions.md").stat().st_size <= 12_000`
     - `Path("skill-library/coordinates-and-terrain/SKILL.md").stat().st_size <= 14_000`

## Out of scope

- Any MCP tool rename, removal, parameter/schema change, or return-payload change.
- Any Lua mod (`factorio-mod/`) changes or `info.json` version bump.
- Runtime tool-output truncation/summarization (e.g., compacting `observe` / `observe_map` outputs — separate slice if needed).
- OpenCode / Codex harness compaction settings.
- Other `skill-library/*/SKILL.md` files beyond `coordinates-and-terrain/SKILL.md`.
- Bounded context-shift rotation rules (already handled in docs/harness PR #999).

## Player skills

- **Update in the same implement PR:** [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) — slim from 38,579 B to ≤ 14,000 B while keeping all actionable Factorio 2.1 mechanics and tables intact.
- Stays **how-only** and **surface-agnostic** (no goals/strategy added; no planet-specific clones).
- No new skill ID, so `player/opencode.jsonc`, `qa/opencode.jsonc`, and `skill-library/README.md` allowlists/indices do not change.

## Steps

1. Sync with `origin/main` and record the exact baseline `SERVER_INFO["version"]` in `factorio-mcp/mcp_constants.py` (and preserve PR #999's shift-handoff wording in `player/instructions.md` if #999 has merged).
2. Condense `TOOLS[].description`, verbose `inputSchema.properties[*].description`, and `SERVER_INSTRUCTIONS` in `factorio-mcp/mcp_constants.py` to meet the byte ceilings (`TOOLS` ≤ 44,000 B, `SERVER_INSTRUCTIONS` ≤ 4,000 B) without altering any tool name, property name, type, enum, or `required` list. Bump `SERVER_INFO["version"]` sequentially against `origin/main`.
3. Deduplicate `player/instructions.md` to ≤ 12,000 B by removing the repeated tool-catalog prose wall while preserving all behavioral, RSI, compounding, pacing, `wait`, and shift-handoff rules.
4. Slim `skill-library/coordinates-and-terrain/SKILL.md` to ≤ 14,000 B while preserving all actionable Factorio 2.1 coordinate/terrain/reach/FoW mechanics and error-recovery rows.
5. Run `PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py`; update only the prose-mirroring substring assertions in `factorio-mcp/test_offline.py` that referenced deleted historical essays (keeping all schema-structure, behavioral, and critical-gotcha guards intact), and add `TestStaticPromptBudgets` enforcing the four byte ceilings.
6. Verify total PR diff stays well under 2,000 net lines, confirm `factorio-mod/` has zero diff, and verify Offline CI is green.

## Done when

- `factorio-mcp/mcp_constants.py`: `len(json.dumps(TOOLS)) <= 44_000`, `len(SERVER_INSTRUCTIONS) <= 4_000`, all 40 tool names and `inputSchema` structures unchanged, and `SERVER_INFO["version"]` bumped sequentially against `origin/main`.
- `player/instructions.md` ≤ 12,000 B with all behavioral, RSI, pacing, compounding, `wait`, and shift-handoff rules preserved.
- `skill-library/coordinates-and-terrain/SKILL.md` ≤ 14,000 B with all actionable Factorio 2.1 mechanics preserved.
- `factorio-mcp/test_offline.py` includes `TestStaticPromptBudgets` enforcing all four ceilings.
- **Offline CI green** ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) and zero changes under `factorio-mod/`.
- Live/playtest check: not required for this static-prose-only slice (zero Lua/runtime logic changes); optional post-merge verification via `factorio_ping` confirming updated `mcp_version` and reduced tool-schema payload size.

## Risks / open questions

- **Over-trimming critical tool gotchas:** stripping a genuinely load-bearing warning (e.g., `find_nearest` `water=true`/`type=water`, `observe` `no entity named tree`, `mine` `default 10`, `insert`/`take` omit-count semantics, `get_entity_inventory` deprecation, `wait` over `get_state` polling) could regress model tool accuracy. Mitigation: explicitly retain concise 1-line gotchas in `TOOLS` and `SERVER_INSTRUCTIONS`, and keep their targeted tests in `test_offline.py`.
- **Merge-order overlap with PR #999:** PR #999 touches `player/instructions.md` (bounded context-shift handoff lines). Mitigation: Step 1 rebases on `origin/main` and explicitly preserves the shift-handoff / `handoffs/latest.md` rules.
- **Concurrency with #988 (`fast_replace` / `apply_upgrade`):** #988 also bumps `SERVER_INFO["version"]` and touches `mcp_constants.py`. Mitigation: `#1000` is labeled `parallel`; whoever merges second rebases and bumps `SERVER_INFO["version"]` sequentially against `origin/main`.

## Durable decision

- **Decision:** Keep MCP `TOOLS` as the single source of truth for tool signatures/arguments, cap static pre-Turn-1 prompt/schema surfaces with automated offline byte-budget tests (`TOOLS` ≤ 44 KB, `SERVER_INSTRUCTIONS` ≤ 4 KB, `player/instructions.md` ≤ 12 KB, `coordinates-and-terrain/SKILL.md` ≤ 14 KB), and keep multi-paragraph tutorials and `#NNN` history in `skill-library/` and `docs/` rather than MCP tool descriptions.
- **Why:** Unbounded per-PR prose additions inflated the static pre-Turn-1 baseline to ~28k tokens (plus ~9.6k for `coordinates-and-terrain`), accelerating context exhaustion and compaction loss during `victory-run` sessions.
- **Consequences:** Future feature PRs adding MCP tools or instructions must write concise 1–2 sentence tool descriptions and stay within the CI-checked byte budgets (or explicitly justify a budget bump when adding genuinely new tools). *(Staged in git for PM backport to `decisions/`.)*
