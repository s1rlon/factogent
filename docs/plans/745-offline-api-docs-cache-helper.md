# Plan: Offline Factorio API docs cache + read-only QA helper

**GitHub issue:** #745
**After merge:** #742 @ 0e5e712

## Goal

QA gets a **100% offline, version-pinned Factorio 2.1 API docs capability**: a setup-time local docs cache (`.cache/factorio-docs/`) fetched at the exact server version, plus **one allowlisted read-only CLI helper** (`factorio-api/api_docs.py`) that dumps a live entity + its prototype over verify-only RCON and answers class/concept/define lookups from the local JSON — so QA stops guessing 2.x field names and signatures (#744) and never needs web at QA runtime. Done = cache wired into both setup scripts, helper implemented + offline-tested, QA instructions + both allowlists wired with parity, verified gotchas seeded into `docs/factorio-lua-api.md`.

## In scope

- **Setup-time docs cache** — `.cache/factorio-docs/` (gitignored via `.cache/`), holding `runtime-api.json` + `prototype-api.json` from `https://lua-api.factorio.com/<FACTORIO_VERSION>/` + a version sidecar:
  - `factorio-api/scripts/start-server.sh`: resolve the version from the headless binary (`factorio --version` → `Version: 2.1.25 …`, verified), fetch both JSONs (plain `curl`), re-fetch only when missing or sidecar-mismatched, **best-effort** — a failed fetch logs and continues, never blocks server start.
  - `.cursor/install.sh`: same fetch using its existing `FACTORIO_VERSION` (default 2.1.25), placed so the early "Factorio already present → exit 0" path **still** refreshes the docs cache (Cloud QA parity).
  - **The helper itself contains zero network code** — fetching lives only in the setup scripts, so "no web at QA runtime" is structural, not conventional. Missing/stale cache → the helper prints a clear error with the exact setup command (no auto-fetch).
- **One read-only CLI helper** `factorio-api/api_docs.py` (stdlib-only; peer of the already-allowlisted `factorio-api/rcon_client.py`; module shape: single file while ≤~500 lines, else split into `factorio-api/api_docs/` domain modules per `docs/architecture.md`):
  - `dump --name <proto> --position <x,y> [--surface <name>] [--unit-number N]` — builds a bounded Lua probe over RCON `/silent-command` (same channel as `rcon_client.py`; import it for password handling):
    - Resolve the entity via `find_entities_filtered{name=…, position=…, radius=…, limit=…}` (`EntitySearchFilters` — verified: `name`/`position`/`radius`/`limit` are filter keys in runtime-api.json; `find_entities` takes only an optional `area`, hence the #744 gotcha). Default surface = `game.surfaces[1]`; `--unit-number` scans with `limit` (no direct index filter exists).
    - Walk **runtime-api.json** (verified: both classes live there) for `LuaEntity`→`LuaControl` and `LuaEntityPrototype`→`LuaPrototypeBase`: readable attributes (present `read_type`; ~20 write-only attrs lack it) + zero-arg / all-optional-arg `get_*()` getters. Verified: prototype getters take **only an optional `quality`** (one has a required `index` → excluded by the rule) — hence the dot-call rule; `LuaEntity` has 39 zero-arg + 4 all-optional `get_*` (36 required-arg excluded).
    - `pcall`-wrap every read (skip error/`nil` — e.g. `get_health_ratio` returns `nil` for health-less entities); sanitize userdata → `<Class:name>` strings; bound table recursion; emit clean JSON `{runtime, prototype}`.
    - **Verify-only by construction:** attribute reads + `get_*` getters only — no `set_*`, no mutating/unsafe calls, no required-arg getters; the whitelist rule is stated in a code comment.
    - Serialization: generated Lua carries a small self-contained bounded JSON writer (no `helpers`-in-console assumption; identical local ↔ Cloud). `helpers.table_to_json` on pre-sanitized tables is an optional simplification **only if** an implementation-time console probe confirms `helpers` exists in `/silent-command` context (unverified at plan time — no live RCON).
  - `lookup <Class|Concept|Define>` — methods/attributes (names, param types + optionality, `read_type`), concept, or define-group detail from the local JSON.
  - `search <query>` — substring match over class/method/attribute/concept/define names (+ short description); local only.
  - `defines <group>` — enum values for a `defines.*` group (62 groups verified in runtime-api.json).
- **QA wiring:**
  - `qa/instructions.md`: link `docs/factorio-lua-api.md` + helper usage in the verify-only RCON section and "Commands that work" (root + `qa/` cwd forms).
  - Allowlist additions to **both** `qa/opencode.jsonc` and `.opencode/agents/qa.md` (**byte-identical** lists — #742 parity rule): `read` `docs/factorio-lua-api.md` (+ `../docs/…` form) and `shell` `python3 factorio-api/api_docs.py *` (+ `python3 ../factorio-api/…` form) — mirroring the `verify_milestone.py` / `create_issue.py` / `rcon_client.py` patterns. No `shell *`, no `cat`, no other widening.
- **Gotchas add-on (separate commit, same PR — decision 1 below):** seed the verified 2.1 console-probe gotchas into `docs/factorio-lua-api.md` → "High-signal Factorio 2.1 gotchas".
- **Offline test + CI:** `factorio-api/test_api_docs.py` (unittest; fixture cache JSON — no RCON/network/Factorio) + CI step `python3 -m unittest discover -s factorio-api -v` in `.github/workflows/ci.yml` (CI currently covers factorio-mcp/world-state/goal-stack/critic/run-monitor only).

### Scope decisions (explicit)

1. **Gotchas add-on: IN SCOPE** (separate commit in this PR). The helper's getter whitelist / pcall / sanitize / dot-call rules *are* these gotchas, and `qa/instructions.md` points QA at the same page — same-PR keeps docs and tool coherent. The issue explicitly allows a separate commit; docs-only, ~20 lines. Seeds (from the #745 body, cross-checked against runtime-api.json 2.1.25 where checkable): `find_entities(area?)` vs `find_entities_filtered{filter}`; `wooden-power-pole`→`small-electric-pole` rename; `get_health()`→`get_health_ratio()`; `to_be_deconstructed()` is a method; prototype getters must be **dot**-called (colon shifts the receiver into the `quality` param); `rcon.print(table)` with string values fails → bounded serializer / `helpers.table_to_json`.
2. **`factorio --dump-data` static `data.raw`: OUT OF SCOPE** (issue Notes). Different artifact (`script-output/data-raw-dump.json`), needs a data-stage Factorio run, and QA's friction is runtime entity/prototype probes — the runtime-api.json walk covers it. Revisit as its own issue only if static-prototype depth is ever needed.
3. **`doc-html/` fallback: not implemented.** The version-pinned JSON URLs are the machine-readable source and work for headless + Cloud; a dual code path adds nothing (issue allows either; we choose JSON-only).
4. **Helper location: `factorio-api/`** (issue: not repo root, not `qa/`) — peer of `rcon_client.py`; **no mod changes** (raw RCON console Lua; no `factogent-api` version bump).
5. **#190 (QA mod-API / inspect MCP tools): untouched** — related, distinct slice.

## Out of scope

- Any web access for QA at runtime (helper has zero network code; lookups read `.cache/` only).
- `factorio --dump-data` / static `data.raw` (decision 2).
- #190 mod-API/inspect MCP tools; `player/` harness; `skill-library/`; mod remote-interface changes.
- Allowlist widening beyond the exact read+shell patterns above.

## Player skills

**N/A** — QA-facing docs/tooling slice: no gameplay behavior, no MCP tools, no mod APIs, no player-harness changes, no player-facing mechanics. The helper is QA-only (allowlisted to `qa`); `player/` untouched.

## Steps

1. `factorio-api/scripts/start-server.sh`: version-resolve + best-effort docs fetch (curl, version sidecar, re-fetch on mismatch; failure never blocks start).
2. `.cursor/install.sh`: same fetch on both the fresh-install and already-present paths (Cloud QA parity).
3. `factorio-api/api_docs.py`: cache load + `lookup` / `search` / `defines` (pure local JSON; clear stale/missing-cache error).
4. Same file: `dump` — runtime-api.json walk (attribute/getter whitelist), Lua probe generation (pcall + sanitize + bounded JSON writer), RCON via imported `rcon_client`, clean `{runtime, prototype}` JSON output.
5. `factorio-api/test_api_docs.py` + `.github/workflows/ci.yml` step (offline, fixture cache).
6. QA wiring: `qa/instructions.md` links; allowlist additions in `qa/opencode.jsonc` **and** `.opencode/agents/qa.md` (identical lists).
7. Gotchas commit: `docs/factorio-lua-api.md` "High-signal Factorio 2.1 gotchas" seeds.
8. Live smoke (local gate, not CI): `dump` a known entity on a running 2.1.25 server; `lookup`/`search`/`defines` offline.

## Done when

- [ ] Both setup scripts create `.cache/factorio-docs/{runtime-api.json,prototype-api.json}` + version sidecar; re-fetch on version mismatch; `start-server.sh` continues on fetch failure.
- [ ] `api_docs.py dump/lookup/search/defines` work from the local cache only (no network code in the helper — grep-provable); `dump` emits `{runtime, prototype}` JSON; every read pcall-wrapped; userdata sanitized; recursion bounded; verify-only whitelist rule commented.
- [ ] Offline unittest green in CI (`unittest discover -s factorio-api`).
- [ ] `qa/opencode.jsonc` and `.opencode/agents/qa.md` permission lists byte-identical incl. the new read+shell patterns; no `shell *`/`cat` widening.
- [ ] `qa/instructions.md` verify-only section links the docs page + helper commands (both cwd forms).
- [ ] `docs/factorio-lua-api.md` gotchas section seeded (separate commit).
- [ ] Live (local gate): `dump --name small-electric-pole …` on a running 2.1.25 server returns clean JSON.

## Risks / open questions

- **`helpers` in console** — unverified whether `helpers.table_to_json` exists in `/silent-command` context (no live RCON at plan time). Mitigation: default = generated bounded serializer (zero assumption); `helpers` path only if an implementation-time probe confirms.
- **Dump output size** — a full LuaEntity+prototype dump (~260 + ~600 members) can be tens of KB; `rcon_client.py` drains continuation packets, but the helper should cap per-value string length and keep depth small. A `--fields` filter is a possible follow-up, not in this slice.
- **Cache staleness vs server version** — the sidecar pins the fetch version; QA Start already compares `ping` versions, and a mismatch surfaces as a helper error with the setup command, not silent drift.
- **`--unit-number` resolution** scans entities (no direct index filter in `EntitySearchFilters`); bounded by `limit` — fine at QA probe scale.
- **Label/status bookkeeping** — #745 carries `parallel`, so per `docs/workflow.md` it does **not** occupy the `active-plan` slot (stays on #66); the issue has no project Status field (PM tracks via labels).

Related: #744 (closed — superseded by this slice), #190 (related, distinct). Decision page: `decisions/qa-offline-api-docs-cache.md` (ai-memory).
