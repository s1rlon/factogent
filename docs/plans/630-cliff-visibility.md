# Plan: Cliff visibility via MCP (`inspect_terrain` + `observe`)

**GitHub issue:** [#630](https://github.com/s1rlon/factogent/issues/630)  
**After merge tip at plan write:** `ed21b89` on `main` (mod **0.3.56** / MCP **0.3.54**; mid-walk unstick [#631](https://github.com/s1rlon/factogent/pull/631) @ `ed21b89`).  
**QA evidence:** [1000-tile exploration QA](https://github.com/s1rlon/factogent/issues/630) + store report — seed **284042001**, ~(480,-15): RCON cliffs in r12; `inspect_terrain` walkable grass; observe entity filters empty.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#630](https://github.com/s1rlon/factogent/issues/630) the sole `active-plan`.** Clear leftover `active-plan` from [#626](https://github.com/s1rlon/factogent/issues/626) (feature shipped in [#631](https://github.com/s1rlon/factogent/pull/631); Issue still open for PM close). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#630 (this plan)** | Cliff **visibility** so agents see cliffs before pocketing — **sole near-term pin** |
| [#630](https://github.com/s1rlon/factogent/issues/630) soft-brick / pathfinder escape | **Follow-on** after visibility lands (same Issue body symptom; **OOS** this PR) |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Huge-rock mid-path stuck — related entity-vs-tile blind spot; **OOS** (do not generalize rocks here) |
| [#535](https://github.com/s1rlon/factogent/issues/535) | Skill-side “flags are name heuristics” — **superseded in spirit** by API/MCP truth in this slice; skill text updates land here; leave #535 for PM close/triage |
| [#626](https://github.com/s1rlon/factogent/issues/626) | Mid-walk unstick shipped — board hygiene / close only |

## Goal

Player/QA agents must **see cliffs through Factorio MCP** before walking into cliff pockets. Done means: on charted ground near real cliffs, **`inspect_terrain` reports cliff presence** (not “all walkable grass with `flags.cliff=false`”), and **`observe` / `observe_counts` / `find_nearest` with `type=cliff`** return cliff entity rows (or a verified empty only when none exist); docs + skills teach cliffs as **entities**, not tile-name flags. Soft-brick / all-direction `unreachable` escape stays a **follow-on**. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on `main` (`ed21b89`):

| Piece | Behavior |
|---|---|
| Factorio cliffs | **Entities** (`type=cliff`, prototypes `cliff-*`), usually force **`neutral`**, sitting on ordinary grass tiles |
| [`inspect_terrain.lua`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | Tile scan only; `walkable`/`blocked` via `move.tile_blocks_player`; `flags.cliff` = substring **`"cliff"` in tile.name** — almost never true for real cliffs |
| Skills / docs | Teach prefer `inspect_terrain` + `flags.cliff` as the cliff oracle ([`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md), [`nauvis-unique-properties`](../../skill-library/nauvis-unique-properties/SKILL.md)) |
| `observe` | Supports `type` filter; **no default force**. Cliffs should appear with **`type=cliff`** and **without** `force=player`. QA “filters returned empty” is consistent with wrong filters (`name=cliff`, `force=player`) — verify live; fix only if a real bug |
| `move` | Exact goal still sync-`invalid destination` when stand fails; pathing into a cliff **pocket** can async-`unreachable` with no cliff named in errors |

```
tile inspect → grass walkable, flags.cliff=false
agent walks → pathfinder pocket / unreachable
RCON → cliff entities were always there
```

Prefer **API/MCP truth** over skill-only wording ([#535](https://github.com/s1rlon/factogent/issues/535)).

## Contract (binding)

### 1. `inspect_terrain` must surface cliff **entities** (required)

In the same charted area already scanned for tiles:

1. Query cliff entities with `surface.find_entities_filtered` **`type = "cliff"`** (area = inspect radius). Count only entities whose position chunk passes the existing **`agent.is_chunk_explored`** gate (same FoW honesty as tiles — no god-view cliff peek beyond fog).
2. Set **`flags.cliff = true`** when any such cliff is present (OR keep tile-name heuristic as a cheap extra — entity scan is SoT).
3. Add a **capped cliff sample** so agents need not guess: binding default key **`cliffs`** (≤ **20** rows) `{x, y, name}` nearest-first from center. Omit the array when empty (stable empty/none — do not invent cliffs). Optional tallies: `cliff_count` (integer) if cheap.
4. **Do not** redefine `walkable`/`blocked` tile counts to include entity collision in this slice (that would fold #603 rocks / trees into terrain semantics). Cliffs are reported via **`flags.cliff` + `cliffs` sample**, not by flipping grass tiles to blocked.
5. Keep radius / charted-only / payload shape otherwise stable (`center`, `radius`, `charted_tiles`, `counts`, `walkable`, `blocked`, `flags`, `sample`).

### 2. `observe` path must make cliffs findable (required)

1. **Live verify** on seed **284042001** near known cliffs (~(480,-15) or RCON-placed):  
   - `observe` / `observe_counts` with **`type=cliff`**, no `force` → matched > 0 and rows with `type=cliff`.  
   - `find_nearest` `type=cliff` from that origin → `hit` present when explored.  
   - `force=player` may correctly return empty (neutral cliffs) — document; do not “fix” neutrality away.
2. If unfiltered / `type=cliff` still returns empty while RCON sees cliffs → **bugfix** in this PR (collect path). Do not invent a second cliff tool.
3. MCP descriptions / docs: cliffs like trees — filter **`type=cliff`**, not **`name=cliff`** (many `cliff-*` prototypes).

### 3. Honesty / versions / docs

- Charted-only for `inspect_terrain` cliff entity inclusion (above). `observe` FoW filter remains [#66](https://github.com/s1rlon/factogent/issues/66) — **OOS**.
- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) / tool description: `flags.cliff` / `cliffs` from **cliff entities**; tile-name heuristic secondary or retired in prose.
- Optional thin staging note for PM backport (`docs/staging-cliff-visibility.md`) — Decision/Why/Consequences only.

## In scope

1. **Mod `inspect_terrain`:** cliff-entity scan → `flags.cliff` + capped `cliffs` sample (+ optional `cliff_count`); FoW-gated; patch bump.
2. **MCP:** schema/description one-liners for new fields; `SERVER_INFO` bump; Offline CI string/Lua guards (type=`cliff` query present; sample cap; explored gate; no walkable-semantics rewrite).
3. **Observe path:** live verify + docs; code fix only if broken.
4. **Live / `FACTOGENT_LIVE` (seed `284042001`):** standing near cliffs (QA pocket or fixture teleport into charted cliff band) → `inspect_terrain` `flags.cliff=true` and non-empty `cliffs`; `observe type=cliff` returns rows; control: open grass far from cliffs → `flags.cliff=false` / omitted `cliffs`.
5. **Player skills** — same implement PR (below).
6. **Size:** one `fix:`/`feat:` PR ≪ 350 lines net after SIGNOFF (expect `inspect_terrain.lua` + docs/skill/tests + small MCP text). This plan PR is docs-only.

## Out of scope

- Soft-brick / all-direction async `unreachable` recovery, pathfinder escape from cliff pockets, or naming cliffs in `last_error` (**follow-on** on #630 or a PM-split Issue).
- General entity collision in `inspect_terrain` walkable counts (rocks [#603](https://github.com/s1rlon/factogent/issues/603), trees, machines).
- Cliff explosives / mining / destroying cliffs; new MCP tools.
- Changing `move.validate_goal` / mid-walk unstick ([#626](https://github.com/s1rlon/factogent/issues/626) shipped).
- Observe entity FoW filter ([#66](https://github.com/s1rlon/factogent/issues/66)).
- Skill-only fix without mod/MCP payload change.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only). No new skill ID / allowlist change unless README one-liner needs it.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Terrain §: cliffs are **entities** (`type=cliff`); prefer `inspect_terrain` **`flags.cliff` + `cliffs` sample** and/or **`observe`/`find_nearest` `type=cliff`** — not tile-name flags alone; `walkable` remains **tile** collision SoT; compose before long `move` hops near cliff bands. Errors: empty `cliffs` / `flags.cliff=false` does not mean pathfinder escape. |
| [`nauvis-unique-properties`](../../skill-library/nauvis-unique-properties/SKILL.md) | Cliffs §: same entity filter how (`type=cliff`, not `name=cliff`; do not use `force=player`); cross-link terrain skill; no cliff-destruct invention. |

Surface-agnostic shared cliff-entity mechanics live in `coordinates-and-terrain`; Nauvis skill keeps planet “cliff bands exist” fact only. Align [#535](https://github.com/s1rlon/factogent/issues/535) wording by teaching API truth, not doubling heuristics.

## Steps

1. Confirm tip `main` versions; reproduce visibility gap on seed `284042001` (inspect vs RCON vs `observe type=cliff`).
2. Implement cliff-entity scan in `inspect_terrain` (FoW-gated; flags + sample); bump mod.
3. Update MCP descriptions / docs; bump `SERVER_INFO`.
4. Fix observe path **only if** live proves `type=cliff` broken.
5. Offline CI guards + live asserts above.
6. Update player skills (table); no allowlist churn.
7. Optional `docs/staging-cliff-visibility.md` for PM memory backport.

## Done when

- [ ] Charted area with real cliffs → `inspect_terrain.flags.cliff === true` and non-empty capped `cliffs` (names/positions match world).
- [ ] Charted open grass without cliffs → `flags.cliff === false`; `cliffs` omitted/empty.
- [ ] Cliff entities beyond fog do **not** appear in `inspect_terrain` sample/flags.
- [ ] `observe` / `observe_counts` / `find_nearest` with `type=cliff` (no force) see cliffs when present; docs warn against `name=cliff` / `force=player`.
- [ ] `walkable`/`blocked` tile semantics unchanged (no rock/tree fold-in).
- [ ] Docs + both skills updated; Offline CI green; live seed gate above.
- [ ] Soft-brick / pocket escape **not** claimed fixed (follow-on called out on #630).
- [ ] Agents did not merge.

## Risks / open questions

- **Payload size:** keep `cliffs` ≤20; do not dump every cliff in r16.
- **#630 dual symptom:** visibility alone does not unstick a character already pocketed — PM should leave Issue open or split follow-on after this PR merges.
- **#603 adjacency:** rocks share “tile inspect looks clear”; resist expanding this PR into general blockers.
- **Projects Status `Todo`:** planner may only manage labels via `gh`; PM/consultant for Status if App cannot.
- Staging Decision for backport: cliffs are entities; `flags.cliff` SoT is entity scan under FoW — see optional `docs/staging-cliff-visibility.md`.
