# Plan: `find_nearest` charted water / tile search

**GitHub issue:** [#570](https://github.com/s1rlon/factogent/issues/570)  
**Co-close when gates pass:** [#638](https://github.com/s1rlon/factogent/issues/638) (duplicate player-feedback — same missing tile/water search / steam gate)  
**After merge tip at plan write:** `dff9da3` on `main` (mod **0.3.57** / MCP **0.3.55**; cliff visibility [#637](https://github.com/s1rlon/factogent/pull/637) @ `dff9da3`; freeplay ±200 starting chart [#596](https://github.com/s1rlon/factogent/pull/596)).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Do not steal `active-plan` from [#508](https://github.com/s1rlon/factogent/issues/508)** (short-move floor — sole pin today; plan on `main` via [#635](https://github.com/s1rlon/factogent/pull/635)). This plan is **queued** for PM retarget after #508 (or sooner if consultant prioritizes power/steam water-scout friction). Prefer Issue Status **`Todo`** when pinned (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| [#508](https://github.com/s1rlon/factogent/issues/508) | Short-move / `already_there` — **current sole `active-plan`** |
| **#570 (this plan)** | Charted water/tile `find_nearest` — **next pin candidate** after #508 (or parallel only if PM explicitly dual-tracks) |
| [#638](https://github.com/s1rlon/factogent/issues/638) | **Folded duplicate** — close with the feature PR |
| [#591](https://github.com/s1rlon/factogent/issues/591) | Starting chart **shipped** — complementary; do not re-open |
| [#535](https://github.com/s1rlon/factogent/issues/535) | Skill “flags are name heuristics” — **related**; leave open / PM triage (API truth lands here for water search) |

## Goal

Player/QA agents can ask **“nearest charted water from here?”** in one MCP call and get a compact hit (or stable empty) without blind frontier walking + repeated `inspect_terrain` probes. Done means: on tip after SIGNOFF, `find_nearest` with an explicit **water/tile** filter returns the nearest explored water tile within `max_radius`, stays FoW-honest, and skills teach compose `find_nearest(water)` → `inspect_terrain` / `place_preview(offshore-pump)` for the coast edge. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on `main` (`dff9da3`):

| Piece | Behavior |
|---|---|
| Water in Factorio | **Tiles** (`water`, `deepwater`, `water-shallow`, …) — **not** entities / resources |
| [`find_nearest.lua`](../../factorio-api/mod/factogent-api/find_nearest.lua) | `find_entities_filtered` only; requires `name` / `type` / `resource_name`; **no tile path** |
| MCP description | “nearest matching entity and/or resource” — agents who pass `type=water` get entity-type miss / empty, not water |
| [`inspect_terrain`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | `flags.water` via tile-name substring `"water"`; radius **default 8 / max 16** — local refine only |
| [#591](https://github.com/s1rlon/factogent/issues/591) ±200 starting chart | Shipped — helps seed **284042001** coast near spawn enter the explored set; **does not** give map-scale “nearest water” once charted area grows or focus is elsewhere |
| Skills (`power-poles-and-steam`) | “Find water → `inspect_terrain`” — correct local refine, wrong long-range scout |

```
find_nearest(type=water) → entity filter → empty
inspect_terrain(r≤16) at wrong stops → water:false
agent walks hundreds of tiles → steam / powered-lab gate stalls
```

**Skill-only is not enough.** `inspect_terrain` cannot replace charted nearest-across-map search.

## Contract (binding)

### 1. Extend `find_nearest` — do not invent a sibling tool

Keep tool name **`find_nearest`**. Add tile/water search beside entity/resource search.

### 2. New filters (required ergonomics)

| Arg | Required | Notes |
|---|---|---|
| `x`, `y` | **yes** | Unchanged — callers pass origin from `get_state` |
| At least one of `name` / `type` / `resource_name` / **`tile`** / **`water`** | **yes** | Missing all → `bad arguments` |
| **`water`** | no | Boolean **`true` only** (omit or reject `false` as `bad arguments` — keep schema tiny). When true: match charted tiles whose **name contains `"water"`** (same heuristic as `inspect_terrain` `flags.water` / `tile_name_flags`) |
| **`tile`** | no | Exact tile prototype name (string or short array) — e.g. `water`, `deepwater` |
| `max_radius` / `surface` | no | Unchanged defaults (**256** / hard **1024**; nauvis util) |

Semantics:

1. **`water=true`** and/or **`tile=`** enable a **tile scan** path in the existing charted chunk-ring loop (`agent.is_chunk_explored`, early-out, position-chunk gate).
2. Prefer `surface.find_tiles_filtered` per charted chunk area; apply `water` substring and/or exact `tile` name set in Lua (mirror inspect). Do **not** god-view unexplored chunks.
3. **Unified nearest** across requested classes (entity ∪ resource ∪ tile) when multiple filters are set — same spirit as today’s entity∪resource. Document that mixing water with ore is rare but legal.
4. **Do not** overload entity **`type=water`** as a magic tile mode — `type` stays entity-type. MCP description must say: water → **`water=true`** (or `tile=`), not `type=water`.
5. Unknown args still rejected (`ALLOWED` table gains `tile` + `water`).

### 3. Hit payload

On tile hit:

```text
hit: {
  kind: "tile",
  name: <tile prototype name>,
  position: { x, y },   -- tile center (x+0.5, y+0.5) for distance parity with entities
  distance: <euclid from origin>
}
```

- Omit `type` / `unit_number` / `amount` on tile hits (stable omit).
- Miss: unchanged — `ok` with **`hit` omitted** + `origin` / `max_radius` / `charted_chunks_searched`.
- Tie-break among tiles: nearer first; then name; then position x/y (no unit_number).

### 4. Honesty / versions / docs

- Charted-only only (same as #367/#468). No fog oracle for unexplored coasts.
- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) / `find_nearest` tool description + offline schema keys.
- Optional thin staging note for PM backport (`docs/staging-find-nearest-water.md`) — Decision/Why/Consequences only.
- Nearest **water tile ≠ offshore-pump green**. Coast edge remains compose: hit → local `inspect_terrain` / `place_preview(offshore-pump)` — do not invent a coast-edge tool here.

## In scope

1. **Mod `find_nearest`:** tile/water filters + `kind=tile` hit; FoW chunk rings unchanged; patch bump.
2. **MCP:** schema (`tile`, `water`), description (not `type=water`); `SERVER_INFO` bump; offline Lua/schema guards (ALLOWED keys; require filter set includes tile/water; hit kind; no god-view).
3. **Live / `FACTOGENT_LIVE` (seed `284042001`):** from spawn / known charted coast (~(-64,-57) per #591 fixtures) → `water=true` returns a hit with `kind=tile` and name containing `water`; control: fog-only / no-water charted disk → omit `hit`. Optional: after walking charts more water, nearer hit wins.
4. **Player skills** — same implement PR (below).
5. **Size:** one `feat:` PR ≪ 400 lines net after SIGNOFF (expect `find_nearest.lua` + MCP constants/tests + docs/skills). This plan PR is docs-only.

## Out of scope

- Raising `inspect_terrain` max radius or turning it into a map search.
- God-view / unexplored water oracle; changing FoW / starting-chart radius ([#591](https://github.com/s1rlon/factogent/issues/591) done).
- Dedicated `find_coast` / automatic offshore-pump site picker (compose `place_preview`).
- Lava / Vulcanus fluid shores (name heuristic will not match `"lava"` — leave vulcanus skill guidance; optional later Issue).
- Collision-mask-based water SoT rewrite for `inspect_terrain` flags ([#535](https://github.com/s1rlon/factogent/issues/535) skill wording stays separate unless a one-liner fits).
- New MCP tool sibling; observe FoW filter ([#66](https://github.com/s1rlon/factogent/issues/66)).
- Implementing before auditor **`SIGNOFF`**.
- Stealing **`active-plan`** from [#508](https://github.com/s1rlon/factogent/issues/508).

## Player skills

Ship in the **same** implement PR (how-only). No new skill ID unless README one-liner needs it.

| Skill | Update |
|---|---|
| [`power-poles-and-steam`](../../skill-library/power-poles-and-steam/SKILL.md) | Find water §: prefer **`find_nearest` `water=true`** (charted-only; omit `hit` → explore/chart more, retry) from live position; then local **`inspect_terrain`** + **`place_preview` `offshore-pump`** for the land edge. Do **not** use `type=water`. |
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Terrain §: long-range water → `find_nearest` water/tile; local tallies → `inspect_terrain`; note `flags.water` remains name heuristic (align tone with #535 without owning that Issue). |
| [`nauvis-unique-properties`](../../skill-library/nauvis-unique-properties/SKILL.md) | Coast / water-find how: same `water=true` pointer; still no inventing water coords. |

Allowlist / README: touch only if a skill path string changes (expect **N/A** path change).

## Steps

1. Auditor SIGNOFF on this plan (Issue Status / signoff Issue per workflow).
2. Mod: extend `find_nearest.run` ALLOWED + filter require + tile scan in `scan_chunk`; emit `kind=tile` hits; bump mod patch.
3. MCP: schema/description/`SERVER_INFO`; offline contract tests; live gate on seed `284042001`.
4. Skills + `docs/factorio-api.md` / MCP README; optional staging note + `docs/memory.md` index line.
5. Open `feat:` PR; co-close #570 + #638 when gates pass; PM retargets `active-plan`.

## Done when

- [ ] `find_nearest` with `water=true` (and/or `tile=`) returns nearest charted water tile (`kind=tile`) within `max_radius`, or omits `hit` when none.
- [ ] Unexplored water never appears; entity `type=water` is **not** redefined as tile magic (documented).
- [ ] Offline CI green (Lua ALLOWED/require/hit-kind guards + MCP schema keys).
- [ ] Live/seed note: charted coast on `284042001` → hit; empty control documented.
- [ ] Skills updated (table above); docs mention compose to `place_preview` for pump greens.
- [ ] Mod + MCP versions bumped; #570 / #638 closable.

## Risks / open questions

1. **Chunk tile scan cost** at `max_radius=1024` — mitigate with existing ring early-out; if live is hot, auditor may bind a lower soft default for tile-only searches (call out in implement PR, do not invent now).
2. **Name heuristic vs collision** — same as `inspect_terrain` (`#535`); acceptable for v1 water scout; lava OOS.
3. **Open-water hit vs pumpable edge** — agents must still refine; skill must say so or they will `place` on water.
4. **#508 pin** — implement only after SIGNOFF **and** PM schedule (do not block short-move unless consultant reorders).
