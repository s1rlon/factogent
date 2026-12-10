# Plan: MCP `find_nearest` (charted-only)

**GitHub issue:** [#367](https://github.com/s1rlon/factogent/issues/367)  
**Unblocked by:** [#376](https://github.com/s1rlon/factogent/pull/376) (orphan FoW vision + `inspect_terrain`, #366 / #358)  
**After merge tip at plan write:** `766af99` on `main`

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **#367 (this plan)** | Sole **`active-plan`** after FoW #376. Charted-only nearest across explored map. |
| [#66](https://github.com/s1rlon/factogent/issues/66) | Observe FoW filter — **complementary**, still open. Do **not** fold into this PR; `find_nearest` must enforce charted-only on its own so it never reintroduces god-view peeks even while observe still peeks. |
| [#366](https://github.com/s1rlon/factogent/issues/366) / [#358](https://github.com/s1rlon/factogent/issues/358) | Shipped via #376 — PM close if still open; `active-plan` already retargeted here. |

## Goal

Ship MCP/mod **`find_nearest`**: from a point, return the nearest matching **entity and/or resource** that force `player` has **actually charted** (`force.is_chunk_charted`). Prefer charted over live `is_chunk_visible`. When nothing matching exists in the explored (charted) area within the search budget → **stable empty / none hit** (`ok`, not an error). Bounded `observe` / `world-state.nearest_resource` stay for local detail; this tool is the missing **nearest-across-charted-map** read. **Agents do not merge.**

## Today on `main` (`766af99`)

| Piece | Behavior |
|---|---|
| Orphan FoW ([#366](https://github.com/s1rlon/factogent/issues/366)) | `agent.chart_vision` / `maybe_chart_vision` — vanilla **5×5 chunk** continuous reveal around orphan; charted area grows as Clanker walks |
| [`inspect_terrain`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | Charted-only tile/walkability; empty charted payload when fully fogged |
| `observe` / `observe_counts` | Still god-view for entities/resources until [#66](https://github.com/s1rlon/factogent/issues/66); hard radius ≤ **64** |
| [`world-state` `nearest_resource`](../../world-state/find.py) | Pure helper over **one** observe payload — **not** global charted search |
| MCP | No `find_nearest` |

## Contract (binding)

### Tool

- Name: **`find_nearest`** (fixed unless audit renames).
- `readOnlyHint: true`.
- Force for chart predicate: always **`player`** (same as `inspect_terrain`; no force arg).
- Optional `surface` (default nauvis via existing util).

### Args

| Arg | Required | Notes |
|---|---|---|
| `x`, `y` | **yes** | Search origin (world tiles). Do **not** silently default to character — callers pass position from `get_state`. |
| At least one of `name` / `type` / `resource_name` | **yes** | Reuse observe-style string or list filters. Reject with `bad arguments` if **none** provided (avoids full-map entity scans). |
| `max_radius` | no | Default **256**, hard max **1024** tiles. Search budget — not “observe radius.” |
| `surface` | no | Default nauvis resolution |

Semantics:

- **`resource_name`** → search `type="resource"` (optionally name-filtered). May combine with entity `name`/`type` in one call: return the single nearest hit among **all** matching candidates (entity ∪ resource), or document “resource-only when `resource_name` set and no entity filters” — **prefer unified nearest across requested classes** so one call answers “nearest iron-ore or stone-furnace.”
- **`name` / `type`** → entity filters (same spirit as `observe_common` normalize/match). Ghosts: include only if they match filters; no special ghost-only mode in this slice.

### Charted-only search

1. Expand by **chunk rings** (or equivalent) from the origin chunk outward while remaining within `max_radius`.
2. For each candidate chunk, **skip** unless `force.is_chunk_charted(surface, chunk)`.
3. Query with `find_entities_filtered` **only** inside charted chunk areas (per-chunk box or merged contiguous charted regions). Never return a hit whose chunk is uncharted.
4. Distance = Euclidean from `(x,y)` to entity position (center). Tie-break: nearer first; stable secondary (e.g. lower `unit_number` or name) if needed.
5. Early-out allowed once a hit exists and remaining rings cannot beat its distance.
6. Prefer **`is_chunk_charted`** over `is_chunk_visible` (radar fog) — same #66/#358 rule.

### Miss / empty (binding)

When no charted match within `max_radius` (including “origin fogged and nothing charted nearby,” or “charted but no filter match”):

- Return **`ok`** with a **stable empty hit** — e.g. `hit: null` (or omit `hit` consistently — pick one and document).
- **Not** an error. Same honesty as `inspect_terrain` empty charted payload.
- Include `origin`, `max_radius`, and a cheap diagnostic such as `charted_chunks_searched` (count) so agents can tell “fog / no exploration” vs “explored but no match.”

### Hit payload (compact — sketch; rename OK)

```text
{
  ok, origin: {x,y}, max_radius,
  charted_chunks_searched: <int>,
  hit: null | {
    kind: "entity" | "resource",
    name, type?,
    position: {x,y},
    distance,
    amount?,          -- resources only when cheap
    unit_number?      -- omit when nil (trees/piles)
  }
}
```

Do **not** dump a full observe page, ports, inventories, or terrain.

## In scope

- New mod module + `remote` interface entry + MCP tool / `TOOLS` schema / docs (`factorio-mcp` README, `docs/factorio-api.md`, architecture tool list, short player/qa tip as needed).
- Patch bumps: `factogent-api` and `factorio-mcp` `SERVER_INFO` (new tool).
- Offline tests: arg validation (missing filters → bad args); charted filter plumbing (mock/string or Lua-shaped guards consistent with suite); empty-hit shape; nearest among charted wins over farther uncharted (fixture that proves uncharted candidates are ignored).
- Live / `FACTOGENT_LIVE` note (optional gate): after orphan walk charts area, nearer charted ore/entity wins; far uncharted must not appear; fully fogged query → empty hit.
- Staging Decision/Why/Consequences for PM backport.
- One reviewable `feat:` PR ≪ 500 lines net (prefer ≪ 400). File set roughly: new `find_nearest.lua`, `control.lua` wire, MCP constants/server/README, docs, offline (+ optional live) tests, version bumps.

## Out of scope

- Raising `observe` hard radius max as a substitute.
- Implementing [#66](https://github.com/s1rlon/factogent/issues/66) observe FoW filter.
- Directed auto-exploration / pathfinding to **uncharted** ore.
- Persistent world DB / cross-session chart cache.
- Changing `world-state.nearest_resource` (stays in-box over observe); optional one-line README pointer that global charted nearest is MCP `find_nearest`.
- Folding terrain into this tool (`inspect_terrain` already shipped).
- Multi-hit / top-k lists (nearest **one** only).

## Steps

1. Branch from tip `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add `find_nearest.lua` (charted chunk-ring search + filters + compact hit/empty) + remote in `control.lua`; bump mod patch.
3. Wire MCP tool + schema + docs; bump `SERVER_INFO`; clarify vs `observe` / `world-state.nearest_resource`.
4. Offline CI green; note live charted-vs-fog smoke.
5. Land staging note; open small PR referencing #367; different-agent review; consultant merges.

## Done when

- [ ] MCP/mod `find_nearest` returns nearest matching charted entity/resource from `(x,y)` within `max_radius`.
- [ ] Uncharted chunks never contribute hits (`is_chunk_charted` only).
- [ ] No match in explored area → stable **empty / none** hit with `ok` (not error).
- [ ] At least one of `name` / `type` / `resource_name` required.
- [ ] Docs distinguish local observe helpers vs charted global nearest; architecture tool list updated.
- [ ] Offline CI green; live notes optional; PR reviewably small.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **Search cost.** Charted area grows with exploration; default `max_radius` 256 + required filters should keep calls cheap. If live lag appears, shrink default or add a hard cap on chunks scanned — do not drop charted-only honesty.
2. **#66 still open.** Agents may still god-view via `observe` until #66; this tool must not copy that cheat. Document that `find_nearest` is the honest long-range read.
3. **Headless chart.** FoW #366 caveat remains: `is_chunk_charted` is the Done criterion; minimap paint may need an observer.
4. **Issue Project Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip #367 when convenient; sequencing SoT is `active-plan` + this plan.
5. **Unified vs split resource/entity calls.** Plan prefers one nearest across requested filters; auditor may require resource-only when `resource_name` is set — either is fine if documented and tested.

## Related

- Unblock / FoW: [#366](https://github.com/s1rlon/factogent/issues/366), [#358](https://github.com/s1rlon/factogent/issues/358), [#376](https://github.com/s1rlon/factogent/pull/376); staging [`staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md).
- Observe FoW filter: [#66](https://github.com/s1rlon/factogent/issues/66).
- Local nearest helpers: [#7](https://github.com/s1rlon/factogent/issues/7) / `world-state`.

## Durable why (staged for PM backport)

See [`docs/staging-find-nearest-charted.md`](../staging-find-nearest-charted.md) (indexed from [`docs/memory.md`](../memory.md)).
