# Plan: Rename/reword `can_place` → placement-preview helper

**GitHub issue:** [#472](https://github.com/s1rlon/factogent/issues/472)  
**After merge tip at plan author:** `f44984c` on `main`  
**Depends / do not conflate:** [#468](https://github.com/s1rlon/factogent/issues/468) headless explored-chunk FoW (bug; separate PR) — keep charted/explored semantics; this slice is naming + docs mental model only unless audit expands.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` / `parallel` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **#472 (this plan)** | Product rename / reword of the place-preview MCP tool. Prefer label **`parallel`** (docs+rename; not the sole play-loop critical path). Do **not** steal `active-plan` from a play-blocking slice. |
| [#468](https://github.com/s1rlon/factogent/issues/468) | **Bug** — charted-only tools dead on fresh headless QA. Fix first / separately; this plan assumes explored predicate already works (or lands before implement). |
| [#369](https://github.com/s1rlon/factogent/issues/369) | **Shipped** — original engine-backed `can_place` / green-box spirit. This Issue renames the product surface. |

## Goal

Make the shipped place-preview tool read as a **placement-preview / green-box helper** (vanilla “holding the item” UX), not a yes/no `can_place` gate. Rename the MCP tool (+ mod remote + docs/instructions/skills call sites) and reword descriptions so **scan / valid sites** is the documented happy path for constrained entities — especially **offshore-pump** multi-site greens. **Agents do not merge.**

## Product intent (binding metaphors — keep separate)

From Issue research comment (vanilla `factorio-data` + Wube notes):

| Category | What it is | Plan treatment |
|---|---|---|
| **A. Multi-site green boxes** | `EntityPrototype.placeable_position_visualization` + `tile_buildability_rules` — vanilla: **`offshore-pump`**, Space Age **`thruster`** | Primary metaphor for rename/docs (“green boxes”). |
| **B. Rail placement markers** | Rail signals / train-stop seats (different engine path; **no** `placeable_position_visualization`) | Mention as related UX; scan still useful. |
| **C. Train-station wagon preview** | Wagon/locomotive outlines when building near rail→stop (incl. holding **inserter**); connection guidelines | Explicitly **not** pump-style multi-site greens; docs must not call inserters “green boxes” without this caveat. |
| **D. `tile_buildability_rules` without A** | e.g. asteroid-collector, rail-ramp | Scan remains useful; no vanilla green spray. |
| **E. Plain placeable** | Single cursor ghost only (assemblers, furnaces, miners, …; inserters **away** from station context) | Single-point preview still valid; not the hero metaphor. |

## Today on `main`

| Surface | Today |
|---|---|
| Tool / remote name | `can_place` |
| MCP description / player + qa instructions | Lead with “can place?” / boolean `placeable` |
| Response shape | Single-point `checks[].placeable`; scan `valid[]` exists but secondary in naming |
| Semantics | Charted/explored-only + `build_check_type.manual` (#369; explored bookkeeping #468) |
| `place` errors | Opaque `"cannot place"` (engine boolean only — **out of scope**) |

## Contract (binding)

### Identifier

- New MCP tool + mod remote name: **`place_preview`** (fixed unless auditor prefers `preview_place`; pick **one**; no dual-name forever).
- Remove product name `can_place` from shipped docs/instructions/skills/README tables after rename.
- Short migration note in `docs/factorio-api.md` + MCP README: old name retired; no silent alias required unless audit asks for a one-release remote alias (default: **hard rename**, offline+live + call sites updated in same PR).

### Behavior (unchanged unless #468 already landed)

1. Keep **explored-only** gate (`agent.is_chunk_explored` / force `player`) before any `can_place_entity`.
2. Keep `build_check_type.manual`.
3. Keep single-point + `radius` scan + `directions=cardinals` + hit cap ≤20.
4. Keep: green ≠ inventory + `build_distance`.
5. Do **not** invent failure taxonomy strings.

### Docs / instructions / skills (primary mental model)

1. Lead copy: **“show valid placement sites (green-box spirit)”** — scan around a focus; single-point is secondary.
2. Call out **category A** (`offshore-pump`, optionally Space Age `thruster`) as the happy-path metaphor.
3. When mentioning inserters: **wagon-position / station preview near train stops (C)** — not pump multi-site greens (A).
4. Update `player/instructions.md`, `qa/instructions.md`, MCP `SERVER_INSTRUCTIONS` / tool description, `docs/factorio-api.md`, `factorio-mcp/README.md`, architecture mentions, and any `skill-library/` prose that says `can_place` as the product name.

### Player skills

- Update any skill that names `can_place` / “can place?” as the tool — keep **how-only**, surface-agnostic for shared place preview; offshore-pump coast how stays how-only (no goal/strategy).
- If no skill currently names the tool: **N/A** with a one-line grep proof in the PR; otherwise ship skill text updates **in the same implement PR**.

## In scope

- Rename mod remote + MCP tool + constants/lists/tests/docs/instructions (+ skills if needed).
- Reword descriptions toward placement-preview / green-box helper; scan as happy path.
- Offline guards + live rename of call sites; Offline CI green.
- Staging Decision/Why/Consequences only if auditor asks (mostly naming; #369/#468 hold the deep *why*).

## Out of scope

- Fixing headless FoW / #468 (separate bug PR).
- Inventing placement-failure taxonomy beyond boolean engine.
- Changing explore radius, radar hacks, or place write path error strings (opaque `"cannot place"` stays unless a later Issue).
- Implementing train-station wagon viz (C) as a new engine feature.

## Steps

1. Confirm tip `main` includes #468 fix (or land #468 first) so rename PR does not fight explore-predicate churn.
2. After auditor **`Plan signoff: SIGNOFF`**, branch and rename `can_place` → `place_preview` across mod remote, MCP dispatch/constants/announce lists, offline+live tests, docs, player/qa instructions, skills.
3. Reword tool description + instructions to lead with green-box / valid-site scan; document A vs C metaphors briefly.
4. Bump `factogent-api` patch; keep shared version pins.
5. Open small feature PR referencing #472 + this plan + signoff Issue; different-agent review; consultant merges.

## Done when

- [ ] Tool (and docs/instructions) named and described as a **placement preview / green-box helper**, not a yes/no `can_place` check.
- [ ] Scan / valid-site usage is the documented happy path for constrained entities (offshore-pump primary; thruster optional note; inserter caveats per C).
- [ ] Offline/live + player/qa (+ skills if needed) updated; no stale `can_place` as the **product** name in shipped docs.
- [ ] Explored-only + manual build-check semantics preserved.
- [ ] Offline CI green; agents do not merge.

## Risks / open questions

1. **Hard rename vs one-release alias** — default hard rename; alias only if auditor/PM wants external script compat.
2. **Identifier bikeshed** — plan pins `place_preview`; auditor may swap to `preview_place` before SIGNOFF (one name only).
3. **#468 sequencing** — implement after #468 merges (or rebase) to avoid double-touching can_place.lua explore predicate.
4. **Skill churn** — grep may find zero skills; still run the Player skills gate.
