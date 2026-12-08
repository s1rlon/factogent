# Plan: Factorio MCP action surface (bridge args + `observe` + `place`)

**GitHub issue:** #6
**After merge:** #52 @ `0e47d97`
**Status:** awaiting-audit

## Goal

Give the player a first **action surface** on the Factorio MCP server (`factorio-mcp/`), backed by the `factogent` Lua remote and RCON — real MCP tools, not script-only. This slice lands the one new piece of plumbing #6 needs (passing **arguments** to a `remote.call` and decoding a JSON `{ok,...}` result), plus the two actions that work on a **headless** server with **zero connected players**: `observe` (a bounded area scan) and `place` (create one entity). `mine` and `craft` are hand/character actions that need a headless actor + inventory/item-cost model that is still unspecified (#53); they ship in a named follow-up once that model is decided, so this PR stays one reviewable slice.

Done means: the MCP server exposes `observe` and `place` with real input schemas, the `factogent` mod answers argument-carrying calls with a compact JSON result, offline stdlib tests pass with no Factorio, a live smoke places an entity and observes it back, outputs stay bounded, and the docs (factorio-mcp README, `docs/factorio-api.md`, `docs/architecture.md`, `player/instructions.md`) match.

## In scope

- **`factorio-api/mod/factogent-api/control.lua`** — argument-carrying calls + result convention:
  - Keep `ping` / `get_state` unchanged (zero-arg, bare string return).
  - New action functions take **one Lua table** (decoded from a JSON argument) and return `helpers.table_to_json(result)` where `result` is `{ok=true, ...}` on success or `{ok=false, error="<short>"}` on failure. All logic stays in the mod (RCON payload stays tiny).
  - `observe(args)` — bounded area read around a point. Args: `x`, `y` (required numbers), optional `radius` (default ~16, **clamped** to a small max e.g. 64), optional `surface` (name; default `nauvis` / `game.surfaces[1]`). Returns a **compact, capped** summary: tile center/radius, a `counts` map of entity name → count within the box, and a short `entities` list (top-N by count, e.g. ≤ 25 rows of `{name, position, …}`), plus resource patch names/amounts if present. Never a raw entity dump.
  - `place(args)` — create one entity. Args: `name` (required, prototype name), `x`, `y` (required), optional `direction` (0/2/4/6), optional `surface` (default `nauvis`), optional `force` (default `player`). Mod runs a `can_place_entity` check first; on collision/invalid prototype returns `{ok=false, error="cannot place"}` / `"unknown entity"`; on success creates it and returns `{ok=true, name, position}`. **v0 does not deduct items from any inventory** (there is no actor yet — see Out of scope / #53); this is documented as a known limitation.
  - Guard with `pcall` so a bad argument returns `{ok=false, error="bad arguments"}` rather than throwing across RCON.
  - Bump mod `version` in `info.json` (0.1.0 → 0.2.0) and log an `[factogent-api]` line per action (tick + short summary, no payload dumps).
- **`factorio-mcp/server.py`** — tool plumbing for argument-carrying calls:
  - Extend `_remote_call` (or add a sibling) to embed a JSON argument: `remote.call("factogent", "<fn>", helpers.json_to_table('<json>'))`, single-quoting the JSON and **rejecting arguments that contain a single quote / are over a small size cap** (fixed `invalid arguments` error) so the console command can never be broken out of. Reuse the existing one-connection-per-call + retry-once pattern.
  - Decode the returned JSON once; if it is not an object with `ok`, return fixed text `action reply was not JSON` / `action error`. On `ok=false`, surface the mod's short `error` string (clamped to a fixed allow-length, never raw Lua) as an `isError` result.
  - Two new `TOOLS` entries with real `inputSchema` (typed `x`/`y`/`radius`/`name`/`direction`/`surface`/`force`, `required` set, `additionalProperties: false`). `observe` gets `annotations.readOnlyHint: true`; `place` does not (it mutates). Keep descriptions one line.
  - Route `observe`/`place` in `tools/call`; keep `ping`/`get_state` on the existing zero-arg path. Reuse the existing fixed `ERR_*` texts for the RCON layer; add at most `ERR_ARGS` (`invalid arguments`), `ERR_ACTION` (`action error`), `ERR_ACTION_NOT_JSON` (`action reply was not JSON`). The password / host path never appears in any tool output (keep the #11/#45 guarantees).
- **`factorio-mcp/test_server.py`** — offline (no Factorio):
  - `tools/list` now returns exactly `ping`, `get_state`, `observe`, `place`; `observe` is `readOnlyHint`, `place` is not.
  - Argument encoding is injection-safe: an `observe`/`place` call whose string arg contains a single quote returns `isError` `invalid arguments` and never reaches RCON.
  - A `place` against a closed port (sentinel password) returns `isError` with a fixed text and the sentinel never appears on stdout/stderr (extends the existing leak test).
  - Unit-test the new result decoder: `{ok=true,...}` → non-error text; `{ok=false,error="cannot place"}` → `isError` with `cannot place`; non-JSON body → `action reply was not JSON`.
  - A `FACTOGENT_LIVE=1` case: `place` a known entity (e.g. `stone-furnace` or `small-electric-pole`) at a free tile, then `observe` the same point and assert the placed name appears in `counts`.
- **Docs (match behavior, in this PR):**
  - `factorio-mcp/README.md`: add `observe` / `place` to the tools table, their args, the new fixed error texts, and the v0 "place does not consume items; no actor yet" note.
  - `docs/factorio-api.md`: document the argument-carrying call pattern (`remote.call("factogent", fn, helpers.json_to_table(...))`) and the `{ok,...}` result convention; list `observe` / `place` under the remote API (now v0.2).
  - `docs/architecture.md`: note the Factorio MCP now carries #6 actions (`observe`, `place`) and that `mine`/`craft` wait on the actor/inventory model (#53).
  - `player/instructions.md`: update the one line that says "Today's tools are read-only: `ping` and `get_state`" to also list `observe` (read) and `place` (write), and keep the "say what's missing and stop" rule for `mine`/`craft`.
- **Why one reviewable PR:** ~5 files touched, mostly additive. Rough size: control.lua +~90, server.py +~90, tests +~110, docs +~60 → **≈ 350 lines net**, well under 500. `rcon_client.py` is unchanged (it already drains multi-packet replies). If the implementor runs past 500, split `place` (and its tests/docs) into a second PR and ship `observe` + the arg plumbing first.

## Out of scope

- **`mine` and `craft`** and any hand/character action. On a headless server with zero connected players there is no character, inventory, or item-cost model — that is open audit finding #53. They ship in a **follow-up Issue** (below) that decides the actor/inventory model first; naming them here keeps this slice coherent and small.
- Realistic **item cost / inventory deduction** for `place`. v0 creates the entity directly (force-owned); consuming items belongs to the same actor/inventory follow-up (#53).
- The broader **world-state model / typed observations** — that is #7. `observe` here is a deliberately small, capped area query, not the world model.
- A **persistent RCON connection**, Streamable HTTP, or any LAN listener. Stdio + one-connection-per-call (as in #11) is enough; a persistent connection is its own later Issue if profiling needs it.
- Goal-stack / critic (#12), skills (#10/#13), and any **Cloud MCP** exposure. The Factorio MCP stays local-only; RCON is private; cloud delivery agents never get it.
- Editing GitHub Issues or ai-memory from a cloud session; any MCP tunnel to the LAN memory server.

## Steps

1. Branch from `main`. In `control.lua`, add the arg-decoding dispatch + `observe` and `place` (pcall-guarded, clamped radius, `can_place_entity` check), returning `{ok,...}` JSON. Bump `info.json` to `0.2.0`.
2. In `server.py`, add the argument-carrying `_remote_call` variant (JSON embed + single-quote/size rejection), the result decoder + new fixed error texts, and the two `TOOLS` entries with real input schemas; route them in `tools/call`.
3. Extend `test_server.py` (tools/list set, injection-safe args, closed-port leak test for `place`, result-decoder unit cases). `python3 -m unittest discover -s factorio-mcp -v` passes with no Factorio.
4. Live smoke on a host with Factorio + the updated mod installed:
   - Start the server (`factorio-api/scripts/start-server.sh`).
   - `FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v` passes: `place` then `observe` round-trips the placed entity.
   - Manually confirm an invalid `place` (collision / unknown prototype) returns the fixed `isError` text, and that `observe` output stays small (record its byte size). Paste redacted output into the PR.
5. Update `factorio-mcp/README.md`, `docs/factorio-api.md`, `docs/architecture.md`, and the one line in `player/instructions.md`.
6. Confirm the password never appears in any tool output/log and that no `.cursor/` or cloud MCP config is touched. Open a PR with a `feat:` commit referencing #6. A different agent reviews; the consultant merges.

## Done when

- [ ] `factorio-mcp` exposes `observe` and `place` as MCP tools with real input schemas; `tools/list` is exactly `ping`, `get_state`, `observe`, `place`.
- [ ] The `factogent` mod answers argument-carrying `remote.call`s and returns `{ok=true,...}` / `{ok=false,error}`; logic stays in the mod and RCON payloads stay tiny.
- [ ] Multi-packet RCON is handled (existing `rcon_client.py` drain) and tool output is **bounded/capped** (`observe` returns counts + a top-N list, not a raw dump); the cap is documented.
- [ ] `python3 -m unittest discover -s factorio-mcp -v` passes without Factorio; the `FACTOGENT_LIVE=1` round-trip (`place` → `observe`) passes against a local server and its output is recorded on the PR.
- [ ] Argument encoding is injection-safe (single-quote / oversize args → fixed `invalid arguments`, never reach RCON). The RCON password and host path never appear in any tool output or log.
- [ ] Docs match: `factorio-mcp/README.md`, `docs/factorio-api.md`, `docs/architecture.md`, and `player/instructions.md` describe the new tools, the arg/result convention, and the v0 "place does not consume items / no actor yet" limitation.
- [ ] `mine`/`craft` and item-cost are explicitly deferred to the named follow-up Issue tied to #53; no Cloud MCP exposure added.
- [ ] PR is ≪ 500 lines net, conventional commits, references #6. Auditor **`Plan signoff: SIGNOFF`** precedes implementation.

## Follow-ups (deferred, name the Issues)

- **`feat: Factorio MCP mine/craft + headless actor/inventory model`** — resolve #53 (what entity/inventory acts when zero players are connected: a script-managed character, a force-level inventory, or direct item transfer), then add `mine` and `craft` MCP tools and realistic item cost for `place`. PM to open/retarget after this slice signs off.
- **World-state v0 (#7)** — the typed world model; `observe` here is only a bounded area query and will likely feed it.
- **Optional, small:** `.gitignore` for `__pycache__/` (open audit #57) so running these tests does not dirty git — may ride along in this PR as a one-line add or stay its own chore.

## Durable why (staged for PM backport)

Target ai-memory page: **`decisions/mcp-action-call-convention.md`** (local harness ingests per [`docs/memory.md`](../memory.md); this plan is the git staging). Complements `decisions/player-harness-local-mcp.md` (#11).

- **Decision:** Factorio MCP actions pass a **single JSON argument** through `remote.call("factogent", fn, helpers.json_to_table(<json>))` and the mod returns a JSON `{ok, ...}` / `{ok=false, error}` envelope. The MCP server rejects args containing a single quote or over a small size cap, keeps one-connection-per-call, caps action output, and maps the mod's short `error` to fixed `isError` text. `observe`/`place` (no actor needed) ship first; `mine`/`craft` wait on the headless actor/inventory model.
- **Why:** RCON executes a console command, so an embedded JSON arg must be injection-safe and bounded; a uniform `{ok,...}` envelope lets the Python side map errors with the existing fixed-text pattern (no password / host leak). A headless server has zero connected players, so hand actions need an actor/inventory decision (#53) that should not block the first action slice.
- **Consequences:** New actions follow the arg/result envelope and stay compact for the ~128k player window; `place` v0 does not consume items; `mine`/`craft` and item-cost are a separate Issue gated on #53.

## Risks / open questions

- **Console-command injection / escaping.** The JSON arg is embedded in a `/silent-command` string. Mitigation: single-quote the JSON (JSON uses double quotes), reject any arg containing a single quote or over a small byte cap, and `pcall` the mod side. Tested offline.
- **Headless actor model (#53).** `place` v0 creates entities without inventory cost and there is no character; `mine`/`craft` are deferred. If the auditor wants `place` to be inventory-accurate now, that pulls #53 into this slice and the PR grows — prefer the split.
- **Output size.** `observe` must stay bounded (counts + top-N, clamped radius) for the ~128k context budget; the live smoke records the byte size. A large raw area could exceed the multi-packet drain window otherwise.
- **Default surface/force on an empty server.** Defaults `nauvis` / force `player` exist even with zero players; the mod falls back to `game.surfaces[1]` / validates the force and returns `{ok=false,error}` if absent.
- **Prototype names depend on enabled mods.** With the four expansion mods on, `place` prototype names must be valid for that set; the live smoke uses a base-game entity to stay robust.
