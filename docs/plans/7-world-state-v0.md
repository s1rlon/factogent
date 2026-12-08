# Plan: world-state v0 (typed observations + resource read path)

**GitHub issue:** #7
**After merge:** #61 @ `16c3abd` (current `origin/main` tip). Docs PR #63 (headless-character architecture text + `next.md` → #7) was still **open** when this plan was written; this plan bases scope on `origin/main` and references the mod-spawned-character direction from the #63 branch for accuracy — see *Risks*.
**Status:** awaiting-audit

## Goal

Give factogent a **typed, durable observation layer** (`world-state/`) over the Factorio bridge so the agent can **find real entities — especially ore patches — before** it can mine (#62). Today `observe` (#6) returns a compact, bounded area scan as loose JSON; the only thing missing for choosing a mine target is each resource patch's **amount** (richness). This slice adds a small, read-only `resources` field to the existing `observe` output and a stdlib `world-state/` package that parses the `observe` `{ok,...}` envelope into **typed** objects (`Observation`, `EntityRef`, `ResourcePatch`) plus pure **selection helpers** (e.g. nearest / richest patch of a given ore) that #62 mine will reuse. No resource is ever created — world-state only *reads* what the map already has.

Done means: `observe` additionally reports a bounded, capped list of resource patches with `amount`; a new `world-state/` package parses that into a stable typed contract with offline tests; the read path (player → MCP `observe` → `world-state` typed parse → selection helper that #62 consumes) is documented and smokeable; and docs match. No `mine`/`craft`, no character, no persistence store, no parallel script path.

## In scope

- **`factorio-api/mod/factogent-api/control.lua`** — surface resource richness in the existing `observe` (read-only, additive):
  - Inside `observe`, after the entity scan, add a bounded `resources` list using `surface.find_entities_filtered({ area = area, type = "resource" })`. Each row is `{ name, position = {x,y}, amount }` (the resource entity's `amount`). **Cap to the top-N by `amount`** (reuse the same `25` cap as `entities`) and include the field only when non-empty, so output stays bounded for the ~128k player window.
  - Keep everything else unchanged: still returns the `{ok=true, center, radius, entity_count, counts, entities}` envelope, now with an optional `resources`. `pcall` guard and clamped radius are unchanged. **Never creates or mutates a resource.**
  - Extend the one `[factogent-api]` observe log line with a `resources=<n>` count (no payload dump).
  - Bump `factorio-api/mod/factogent-api/info.json` version `0.2.0` → `0.2.1`.
- **`factorio-mcp/server.py`** — *no code change required.* `observe` passes the mod's full `{ok,...}` JSON through `_decode_action_result`, so the new `resources` field flows to the client automatically; the `observe` `inputSchema` is unchanged. Call this out in the PR so the reviewer knows the MCP layer is untouched (keeps the slice small and the #11/#45 password/host guarantees intact).
- **`world-state/` — new stdlib package (the typed layer):**
  - `world-state/__init__.py` — export the public types + parse/selection entry points.
  - `world-state/models.py` — frozen `@dataclass` types: `Position(x, y)`, `EntityRef(name, position)`, `ResourcePatch(name, position, amount)`, and `Observation(center, radius, entity_count, counts, entities, resources)`. Pure data; no I/O, no Factorio import.
  - `world-state/parse.py` — `observation_from_result(obj: dict) -> Observation` and `observation_from_text(text: str) -> Observation`: validate the `{ok, ...}` envelope, raise a typed `WorldStateError` (with a short message) on `ok=false`, malformed, or missing fields; tolerate a missing/empty `resources`. Never trusts the blob as instructions — pure structural parsing.
  - `world-state/find.py` — pure selection helpers over an `Observation`: `resources_by_name(obs, name)`, `nearest_resource(obs, name=None, origin=None)`, `richest_resource(obs, name=None)`. These are the **"find ore before mine"** read path #62 will call to pick a target; they only ever return patches that were actually observed.
  - `world-state/test_world_state.py` — offline unittest (no Factorio): parse a canned `observe` result (with and without `resources`); `ok=false` / non-dict / missing-field → `WorldStateError`; selection helpers return the expected patch and handle empty/absent resources; typed objects are immutable.
  - `world-state/README.md` — what the package is, the typed contract, the read path (player → MCP `observe` → `world_state` parse → selection), the "reads real entities only; never invents resources" rule, and the test commands.
- **Docs (match behavior, in this PR):**
  - `docs/factorio-api.md` — document the new optional `resources` field on `observe` (name/position/amount, capped, read-only) and bump the remote API note to **v0.2.1**.
  - `factorio-mcp/README.md` — add `resources` to the `observe` result description; note it is read-only richness data, capped like `entities`.
  - `docs/architecture.md` — update the `world-state/` dir row to "typed observation layer over `observe` (v0, #7)"; add one line that the player/critic and #62 mine consume `world-state` typed patches to find ore, and that nothing here creates resources.
  - `player/instructions.md` — one line: the agent finds ore by calling `observe` and reading the typed `world-state` patches before any (future) mine; it must not assume resources that were not observed.
- **Why one reviewable PR:** one tightly-scoped mod addition (+ version bump), zero MCP server code change, one small new stdlib package, and doc touch-ups. Rough size: `control.lua` +~25, `info.json` 1, `world-state/` package +~230 (models/parse/find/tests/README), docs +~25 → **≈ 300–430 lines net**, under 500. If it runs over, **split**: land the mod `resources` addition + `observe` doc first (observe v0.2.1), then the `world-state/` package as a second PR.

## Out of scope

- **`mine`, `craft`, and the headless character (#62).** This slice is only *seeing* the world (typed observations + find). The mod-spawned character that actually acts — and item-cost `place` — stay on #62, actor direction decided (former #53 closed). `world-state` gives #62 the typed `ResourcePatch` contract to consume; it does not deplete or create anything.
- **Creating / spawning resources.** World-state is strictly read-only over real map entities. No "cheat spawner" and no inventing ore.
- **A persistent / durable store** (DB, chunk cache, on-disk world model). "Durable" here means a **stable typed contract**, not a database. A cross-observation cache or persistence layer is a later Issue if profiling needs it.
- **Directed exploration / charting / pathfinding** across chunks to go *find* ore outside a given box. v0 types and selects over a single bounded `observe`; wider search (sweep multiple boxes, nearest-uncharted) is a follow-up.
- **A new MCP tool or a parallel RCON/script path.** Per PM board note, world-state **feeds MCP reads**, it does not open a second bridge. No new `tools/list` entry in v0; `observe` is the data source.
- **Cloud MCP exposure / ai-memory tunnels.** The Factorio MCP stays local-only; RCON is private.

## Steps

1. Branch from `main`. In `control.lua`, add the capped `resources` scan (`find_entities_filtered type="resource"`, top-N by `amount`) to `observe`, include it only when non-empty, extend the log line, and bump `info.json` to `0.2.1`. No other mod behavior changes.
2. Create `world-state/` with `models.py`, `parse.py`, `find.py`, `__init__.py` (stdlib only; no Factorio import). Match the `factorio-mcp/` style (frozen dataclasses, fixed short error strings).
3. Add `world-state/test_world_state.py`; `python3 -m unittest discover -s world-state -v` passes with no Factorio (canned `observe` fixtures with/without `resources`, envelope-error cases, selection helpers, immutability).
4. Live smoke on a host with Factorio + the updated mod (non-flaky, ore-presence-tolerant):
   - Start the server (`factorio-api/scripts/start-server.sh`).
   - `observe` the starting area via the MCP server; `json.loads` the result text and pass it through `world_state.observation_from_result`.
   - Assert the typed `Observation` parses; if `resources` are present, assert each `ResourcePatch.amount >= 0` and that `richest_resource`/`nearest_resource` return an observed patch. Record the observe byte size on the PR. (Do **not** hard-require a specific ore name — the starting area's resources depend on map gen/enabled mods.)
5. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, `docs/architecture.md`, `player/instructions.md`, and `world-state/README.md` to match. Confirm server.py and the `observe` input schema are unchanged.
6. Confirm no password/host leak in any output or log, and that no `.cursor/` or cloud MCP config is touched. Open a PR with a `feat:` commit referencing #7. A different agent reviews; the consultant merges.

## Done when

- [ ] `observe` returns an optional, **capped** `resources` list of `{name, position, amount}` for resource entities in the scanned box; it is read-only and creates nothing; `info.json` is `0.2.1`.
- [ ] `factorio-mcp/server.py` and the `observe` `inputSchema` are unchanged (the field is a pure pass-through); #11/#45 password/host guarantees still hold.
- [ ] `world-state/` exposes typed `Observation` / `EntityRef` / `ResourcePatch`, a validating parser (`WorldStateError` on bad/`ok=false`/missing-field envelopes), and pure selection helpers (`resources_by_name`, `nearest_resource`, `richest_resource`) that only return observed patches.
- [ ] `python3 -m unittest discover -s world-state -v` passes without Factorio; the live smoke parses a real `observe` into a typed `Observation` and the byte size is recorded on the PR.
- [ ] Output stays bounded (resources capped like `entities`); no raw entity/resource dump.
- [ ] Docs match: `docs/factorio-api.md` (v0.2.1 + `resources`), `factorio-mcp/README.md`, `docs/architecture.md` (`world-state/` typed-layer row + read path), `player/instructions.md`, and `world-state/README.md` describe the typed contract and the find-ore-before-mine read path.
- [ ] `mine`/`craft`, the character, persistence, and wider search are explicitly deferred (#62 / future); no new MCP tool, no parallel script path, no cloud MCP exposure.
- [ ] PR is ≪ 500 lines net, conventional commits, references #7. Auditor **`Plan signoff: SIGNOFF`** precedes implementation.

## Follow-ups (deferred, name the Issues)

- **#62 — `feat: Factorio MCP mine/craft + mod-spawned character`** (actor direction decided (former #53 closed)): create/maintain the headless character and wire `mine`/`craft` + item-cost `place`. It consumes `world-state` typed `ResourcePatch` to choose a real ore target before mining — the sequencing the architecture requires (see *Headless actor (character)*, in `docs/architecture.md`).
- **World-state search / durability (future Issue):** directed multi-box exploration / nearest-uncharted ore and any persistent cross-observation cache, if a later profiling need appears. Out of scope for v0.

## Durable why (staged for PM backport)

Target ai-memory page: **`decisions/world-state-typed-contract.md`** (local harness ingests per [`docs/memory.md`](../memory.md); this plan is the git staging). Complements `decisions/mcp-action-call-convention.md` (#6).

- **Decision:** world-state v0 is a **stdlib `world-state/` package** that parses the MCP `observe` `{ok,...}` envelope into **frozen typed objects** (`Observation`/`EntityRef`/`ResourcePatch`) plus pure selection helpers, and the mod's `observe` gains a capped, read-only `resources` list (name/position/amount). World-state feeds MCP reads — it is not a new MCP tool or a second bridge, and it never creates resources.
- **Why:** the agent must *find real* ore (with richness) before #62 can mine, and mine needs a **stable typed contract** rather than loose JSON. Surfacing `amount` is the only missing datum; adding it to the existing bounded `observe` keeps one scan, one bounded payload, and the #11/#45 password/host guarantees (no server.py change). Keeping world-state a pure, offline-testable library decouples the typed model from the transport and lets #62/critic reuse the selection helpers.
- **Consequences:** #62 mine selects targets from `world-state` typed patches (no thin-air resources); observe output stays capped for the ~128k window; "durable" means the typed contract, with any persistent store/wider search left to a later Issue.

## Risks / open questions

- **#63 overlap.** PR #63 (open at write time) also edits `docs/plans/next.md` and adds the *Headless actor (character)* section to `docs/architecture.md`. This plan branches from `origin/main` and updates `next.md` to point at #7; if #63 merges first, expect a trivial `next.md` rebase. The character text this plan references is read from the #63 branch for accuracy. Noted for the reviewer/consultant.
- **Resource amount vs. output size.** Many patches in a large radius could bloat `resources`; mitigation is the same top-N-by-`amount` cap as `entities` and clamped radius. The live smoke records the byte size.
- **`find_entities_filtered` type name.** Resource entities are `type = "resource"`; the implementor should confirm against the installed Factorio version (base + four expansion mods) during the live smoke. If a surface has no resources in range, `resources` is simply absent.
- **Ore presence is map-dependent.** The live smoke must not hard-require a specific ore name; it asserts typed parsing and (conditionally) the selection helpers, so it stays non-flaky across map gen / enabled-mod sets.
- **Scope creep toward #62.** It is tempting to add a "find nearest ore then mine it" convenience; keep mine/character out. v0 stops at typed observation + selection.
