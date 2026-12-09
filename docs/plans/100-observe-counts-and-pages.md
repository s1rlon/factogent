# Plan: `observe_counts` + paginated filtered `observe`

**GitHub issue:** [#100](https://github.com/s1rlon/factogent/issues/100)
**After merge:** [#155](https://github.com/s1rlon/factogent/pull/155) @ `91e4581` (`main`; mod `factogent-api` **0.3.5**). Prefer this slice **before** [#135](https://github.com/s1rlon/factogent/issues/135) (machine insert/remove). Binding design: Issue [#100](https://github.com/s1rlon/factogent/issues/100) body + comments (two-tool revision); agent-store `internal/observe-100-design.md`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Make area observation useful for real play by shipping **two** read-only Factorio MCP tools: cheap **`observe_counts`** (aggregates only) and a redesigned **`observe`** that returns **filtered, paginated** entity/resource rows with richer fields (ghosts, status, health) so **nothing is silently dropped**. Done means: after place/mine, the player can cheaply ask “are machines working / how many ghosts?” and can page every matching entity (e.g. all assemblers, all iron patches) without ores/trees hiding machines behind a top-25 cap. **Agents do not merge.**

## Today on `main` (`91e4581`)

| Piece | Behavior |
|---|---|
| Mod [`observe.lua`](../../factorio-api/mod/factogent-api/observe.lua) | `find_entities` / resource filter; **top-25** entity rows by **name frequency**; **top-25** resources by **amount**; row = `{name, position}` only; full `counts` by `ent.name` |
| Ghosts | Engine `entity-ghost` / `tile-ghost` + `ghost_name`; observe collapses to `counts["entity-ghost"]` — **no** `ghost` flag, **no** `ghost_name`, **no** filter |
| Filters / paging / status / health | **none** |
| Radius | default 16, max **64** (keep) |
| MCP | `observe` in [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) (`x`,`y`,`radius?`,`surface?`); `ACTION_TOOLS`; `call_action_tool` |
| [`world-state/`](../../world-state/) | Parses `{ok, center, radius, entity_count, counts, entities, resources?}` into `Observation` / `EntityRef{name,position}` / `ResourcePatch`; `nearest_resource` / `richest_resource` over one observe payload |
| Smokes | [`smoke_mine_iron.py`](../../factorio-mcp/smoke_mine_iron.py), join-watch demo call `observe` then world-state; iron can hide behind rich coal at large radius |

**Consultant rejects:** cap bump alone; truncation-as-hide (`truncated: true` as the end-state); single overloaded tool that always dumps tallies + rows; unbounded one-shot dump.

## Tool contracts

### Shared area + filters (both tools)

| Arg | Semantics |
|---|---|
| `x`, `y` | required numbers (center) |
| `radius?` | default 16, clamp **1..64** (unchanged) |
| `surface?` | default via `util.resolve_surface` (unchanged) |
| `type` / `name` / `ghost_name` | string **or** short array of strings (AND across different keys; OR within one key’s array) |
| `ghost` | `true` / `false` / omit — true ⇒ only ghosts; false ⇒ exclude ghosts |
| `force` | optional string; **no default force filter** (do not silently restrict to `player`) |
| `resource_name` | string or short array — filters **resource** side only |
| `status` | optional string or short array of **stable status names** (post-filter after engine query; `matched` is post-filter) |

Unknown keys → MCP schema `additionalProperties: false` (and mod `bad arguments` if a key slips through). Prefer Factorio `find_entities_filtered` / `count_entities_filtered` where they express the filter; apply `ghost` / `ghost_name` / `status` in Lua when the engine filter cannot.

**Ghost detection:** `ent.name` (or type) is `entity-ghost` or `tile-ghost`. Expose `ghost: true` and `ghost_name` (inner prototype). Non-ghosts: `ghost: false`, omit `ghost_name`.

**Status names:** map `defines.entity_status` (and “no status”) to stable lowercase snake strings (e.g. `working`, `no_fuel`, `no_recipe`, `waiting_for_source_items`, …). Document the map in `docs/factorio-api.md`. Entities without status omit the field (and do not enter `status_counts`).

### `observe_counts` (new, read-only)

**MCP:** `observe_counts`, `annotations.readOnlyHint: true`. Args = shared area + filters. **No** `offset` / `limit`.

**Mod:** `remote.call("factogent", "observe_counts", args)` →

```json
{
  "ok": true,
  "center": {"x": 0, "y": 0},
  "radius": 16,
  "matched": 120,
  "counts": {"assembling-machine-1": 4, "tree-01": 80, "entity-ghost": 3},
  "status_counts": {"working": 2, "no_fuel": 1},
  "ghost_counts": {"burner-mining-drill": 2, "stone-furnace": 1},
  "resource_matched": 40,
  "resource_counts": {"iron-ore": 12, "coal": 28},
  "resource_amounts": {"iron-ore": 45000, "coal": 120000}
}
```

| Field | Meaning |
|---|---|
| `matched` | entity count **after** shared filters (incl. status post-filter) |
| `counts` | entity **display name** → count on the matched set (`ent.name`; ghosts stay `entity-ghost` / `tile-ghost` here — detail + `ghost_counts` carry inner names) |
| `status_counts` | status name → count on matched entities that expose status |
| `ghost_counts` | include when any matched ghost exists **or** `ghost`/`ghost_name` filter was set; `ghost_name` → count |
| `resource_matched` / `resource_counts` / `resource_amounts` | resource side after `resource_name` (+ area); **patch count** and **Σ `amount`** both shipped (compact maps). Omit resource fields when `resource_matched == 0` and no `resource_name` filter was requested |

**Forbidden:** `entities` / `resources` row arrays on this tool.

### `observe` (detail — evolve existing)

**MCP:** keep name `observe`; `readOnlyHint: true`. Args = shared filters +:

| Arg | Semantics |
|---|---|
| `offset` | default **0** (non-negative int) |
| `limit` | page size only; default **50**, hard max **100** |

**Mod response sketch:**

```json
{
  "ok": true,
  "center": {"x": 0, "y": 0},
  "radius": 16,
  "matched": 120,
  "offset": 0,
  "returned": 50,
  "has_more": true,
  "next_offset": 50,
  "entities": [
    {
      "name": "assembling-machine-1",
      "type": "assembling-machine",
      "position": {"x": 1.5, "y": -2.5},
      "ghost": false,
      "force": "player",
      "health_ratio": 1.0,
      "status": "working"
    }
  ],
  "resource_matched": 40,
  "resource_offset": 0,
  "resource_returned": 40,
  "resource_has_more": false,
  "resources": [{"name": "iron-ore", "position": {"x": 10, "y": 12}, "amount": 3000}]
}
```

| Rule | Contract |
|---|---|
| **Stable order** | entities and resources each sorted `(name asc, x asc, y asc)` — **not** frequency / amount |
| **Pagination** | `offset`/`limit` slice that ordered list; `returned = len(page)`; `has_more = offset + returned < matched`; `next_offset = offset + returned` when `has_more`, else omit |
| **Resources** | **independent** page window (`resource_offset` defaults to same `offset` arg **or** dedicated `resource_offset` — pick **one** shared `offset`/`limit` applied to **both** lists independently: each list pages with the same numeric offset/limit; document that clients page entities and resources separately by repeating calls until **both** `has_more` and `resource_has_more` are false). Prefer: one pair `offset`/`limit` applied independently to each list (simpler schema; no second offset arg). |
| **Aggregates** | **Omit** `counts` / `status_counts` / `ghost_counts` / `entity_count` from detail — those live on `observe_counts` only |
| **Completeness** | Mid-page is fine; **hiding the unmatched tail is forbidden**. Client / `world-state` loops `while has_more` (and resource twin). Offline proof: multi-page union == full filtered set, no drops/dupes |
| **Breaking** | Drop top-25 + frequency sort + always-on `counts` on `observe`. Callers (world-state, smokes, docs, player instructions) update in the **same** PR |

Ghost example row: `{name:"entity-ghost", type:"entity-ghost", ghost:true, ghost_name:"burner-mining-drill", position, force?, health_ratio?, status?}`.

### MCP / errors

- Both tools: closed port → existing `rcon unreachable`; password never in tool I/O.
- Mod `ok=false` → MCP `isError` with `error` text (`bad arguments`, unknown surface, …).
- Do **not** invent a soft `truncated` flag as the completeness story (rejected). `has_more` is the only “more data” signal.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - Split for module shape: shared filter/area/status helpers (e.g. `observe_common.lua`) + `observe_counts.lua` + evolve `observe.lua` (detail). Register both remotes in [`control.lua`](../../factorio-api/mod/factogent-api/control.lua) (`pcall` → `bad arguments` on throw).
  - Bump [`info.json`](../../factorio-api/mod/factogent-api/info.json) **0.3.5 → 0.3.6** (new remote + observe contract change).
- **MCP (`factorio-mcp/`):** `TOOLS` entry for `observe_counts`; evolve `observe` schema (filters + `offset`/`limit`); `ACTION_TOOLS` / `SERVER_INSTRUCTIONS`; dispatch in `server.py`; thin decode if needed (empty Lua `{}` → `[]` for list fields). Keep both read-only.
- **`world-state/`:** parse both envelopes; extend entity model with optional `type` / `ghost` / `ghost_name` / `force` / `health_ratio` / `status`; add `collect_observe(...)` (or equivalent) that pages detail to completion in-process for smokes/skills; keep `nearest_resource` / `richest_resource` working on a **fully collected** observation (or document they require a completed collect). Update tests.
- **Callers:** `smoke_mine_iron.py`, join-watch demo, offline/live fixtures that synthesize observe JSON — use `resource_name` / collect helper so iron is not hidden by coal.
- **Docs:** `docs/factorio-api.md`, `factorio-mcp/README.md`, `player/instructions.md`, `docs/architecture.md`, `world-state/README.md` — teach **counts vs page-until-done**; note #96 place verify remains stamp SoT; ghosts via `ghost`/`ghost_name`.
- **Tests:** offline + live (below).
- **Why one PR:** product unlock needs both tools together; expected **~400–700 lines net** across mod/MCP/world-state/docs/tests. If the implementor blows ≪500–~800, **fallback split:** (1) `observe_counts` + shared filters/helpers, (2) detail paging/fields — only with planner update + new `SIGNOFF`. Do **not** ship cap-bump-only.

## Out of scope

- [#135](https://github.com/s1rlon/factogent/issues/135) machine inventory insert/remove (sequenced **after** this).
- [#136](https://github.com/s1rlon/factogent/issues/136) dedicated machine-inspect tool (fuel target / deeper machine UX) — this slice only exposes row `status` / `health_ratio` + `status_counts`.
- [#96](https://github.com/s1rlon/factogent/issues/96) blueprint / place verify summary (place keeps its own stamp).
- [#66](https://github.com/s1rlon/factogent/issues/66) chart / FoW filtering.
- Radius > 64; exotic cursors (byte/opaque); entity inventories / circuits; unbounded one-shot dump.
- Cap-only tweak; soft truncation-as-hide.
- Cloud Factorio MCP / private RCON; merging.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Do not implement in the planning session.
2. Add `observe_common.lua` (area resolve, filter normalization, ghost helpers, status name map, stable row builders, sort `(name,x,y)`).
3. Implement `observe_counts.run` (aggregates only) and rewrite `observe.run` (filtered + paginated detail; no heavy aggregates; drop top-25). Register `observe_counts` in `control.lua`; bump `info.json` to **0.3.6**.
4. MCP: schemas, constants, dispatch; ensure unknown filter keys rejected at schema; `limit` clamped 1..100.
5. `world-state`: new/extended models + parsers; `collect_observe` pager; update find helpers/tests; fix smokes/demos to collect or filter.
6. Offline tests (`factorio-mcp/test_offline.py`, `world-state/test_world_state.py`):
   - `tools/list` includes `observe_counts` (`readOnlyHint`) and evolved `observe` schema (`additionalProperties: false`; filters; `offset`/`limit`).
   - Decoder/parser: page with `matched > limit` → two pages, union length == `matched`, no dupes; `has_more`/`next_offset` correct; unknown key rejected.
   - Counts envelope has **no** `entities`/`resources` arrays.
   - Ghost row fixture: `ghost=true`, `ghost_name` present; filter `ghost=true` excludes non-ghosts.
   - Static Lua guards: no top-25 / frequency sort on the detail path; `observe_counts` registered; version **0.3.6**.
7. Live tests (`FACTOGENT_LIVE=1`, peaceful, map-tolerant):
   - `observe_counts` at origin returns `matched` / `counts`; with machines present, `status_counts` keys are documented strings when status exists.
   - Place or find a ghost (or filter naturally occurring) → detail `ghost=true` pages only ghosts with `ghost_name`.
   - `resource_name: "iron-ore"` → resources ⊆ iron; multi-page if needed.
   - Dense area or small `limit`: page until `has_more` false; collected `len(entities) == matched`.
8. Docs per In scope (`player/instructions.md`: prefer `observe_counts` for tallies; `observe` + page until done for positions/ghosts/broken machines).
9. Offline unittest green; live if local server available (Cloud: offline only).
10. Open small `feat:` PR referencing #100. Different-agent review; **consultant merges**.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `observe_counts` shipped: filters; `matched` / `counts` / `status_counts` / ghost + resource tallies; **no** row dump.
- [ ] `observe` detail: same filters; richer rows (`type`, `ghost`, `ghost_name`, `force`, `health_ratio`, `status`); pagination with `matched` / `returned` / `has_more` / `next_offset` (and resource twins); stable `(name,x,y)` order; **no** silent top-N hide; **no** heavy aggregates reattached every page.
- [ ] Offline: matched > page size → multi-page union complete (no drops/dupes); unknown filter keys rejected; counts tool has no entity/resource arrays.
- [ ] Ghosts: `ghost` + `ghost_name`; `ghost=true` pages only ghosts.
- [ ] Live smoke: counts tallies; detail multi-page and/or filtered complete read; `resource_name` iron.
- [ ] `world-state` + docs + `player/instructions` teach counts vs page-until-done; smokes use collect/filter so coal cannot hide iron.
- [ ] `info.json` **0.3.6**; docs Remote API header matches.
- [ ] Still bounded **per call**; no Cloud Factorio MCP / private RCON leak; feature PR reviewably small; conventional commits; agents do not merge.

## Durable why (staged for PM backport)

- **Decision:** Split area observation into **`observe_counts`** (aggregates only) and paginated **`observe`** (detail rows). Completeness is **pagination** (`has_more` / `next_offset`), not a higher hard cap or a soft `truncated` hide. Ghosts are first-class via `ghost` + `ghost_name` (and filters), not collapsed name-only tallies.
- **Why:** Consultant: current top-25 observe is nearly useless for play (place a miner → ores/trees crowd out machines). Cap bumps still hide; truncation-as-hide was rejected; one overloaded tool wastes tokens and repeats tallies on every page. Matches the existing “snippet vs full read” pattern (`get_state` vs `get_craft_queue`).
- **Consequences:** Breaking observe envelope (callers/world-state/smokes update in-slice); new remote → patch bump; #135 stays sequenced after; #96 place verify and #66 FoW remain separate; #136 may deepen machine inspect later without blocking this unlock.
- **Intended ai-memory path:** `decisions/observe-counts-and-pages.md` (local/PM ingest).

## Risks / open questions

- **PR size:** filters + two tools + world-state + smokes may approach the review budget — keep helpers shared; use the counts-first fallback split only if needed (new signoff).
- **Dual list paging:** one shared `offset`/`limit` applied independently to entities and resources is slightly surprising; document clearly; do not add exotic dual cursors in this slice.
- **Status coverage:** not every entity has `status`; live asserts must be map-tolerant (presence when assemblers/furnaces exist).
- **`force` default:** intentionally **unfiltered** unless passed — trees/biters remain visible for scouting; players who want player-only pass `force`.
- **Breaking callers:** any external notes assuming top-25/`entity_count`/`counts` on `observe` must move to the new split (in-repo callers updated here).
- **Issue Status `Todo`:** Cloud `gh` lacks Projects scope here — **PM** sets GitHub Project Status to `Todo` if the UI still shows Backlog. Labels: `active-plan` moved to **#100** (cleared from #135) in this planning session.
- **Parallel label:** #100 remains `parallel`-capable infra for awareness, but it is the **sequenced** `active-plan` slice ahead of #135 per consultant preference.
