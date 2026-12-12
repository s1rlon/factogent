# Plan: run-monitor shows the map seed next to the mod version and persists it into run history

**GitHub issue:** #705
**After merge:** [#707](https://github.com/s1rlon/factogent/pull/707) @ `c6e1973`

## Goal

run-monitor shows the world's map **seed** next to the mod version in the RCON badge, and **persists it into every run-history row** (`RunHistoryStore`) so cross-run comparisons know which seed each run was on. The seed source of truth stays the launcher-recorded sidecar that MCP `ping` reports (`seed` + `seed_source: "launcher-recorded"`, #703/#707) — run-monitor's collector imports `mcp_actions` in-process and `mcp_actions.call_tool("ping")` routes through `ping_success_payload()` on every path, so **the seed already reaches run-monitor: no lift, no second reader, no sidecar read here**. This slice is display + persistence only. Done means: snapshot `connection.seed`/`connection.seed_source`, UI badge (hidden when null — honest unknown, never invented), history rows carry `seed` (int|null), offline tests (present/absent/null + the no-secret pins stay green), and a read-only live gate on scratch `FACTOGENT_CACHE` only.

Decision of record: ai-memory `decisions/ping-map-seed-launcher-recorded.md` (#703). This slice consumes that payload — **no new durable choice → no new decision page**.

## Dependency (already satisfied)

#707 is **merged** (`c6e1973`, 2026-12-12): `ping_success_payload()` in `factorio-mcp/mcp_actions.py` carries `seed` (int|null) + `seed_source` on every success path (plain-pong, JSON-pong, RCON-down #335). `run-monitor/collector.py` imports `mcp_actions` in-process and calls `call_tool("ping")` → the seed is already in the payload the collector sees. The Issue's design note ("lift the merge to the layer run-monitor calls") is **moot — verified on main**; one source of truth, zero new readers. This plan branches from `origin/main` @ `c6e1973`.

## In scope

| File | Change |
|---|---|
| `run-monitor/collector.py` | `PollResult` (frozen dataclass) gains additive `seed: int \| None = None` + `seed_source: str \| None = None`. `collect_snapshot` extracts both from the decoded ping payload in the existing `raw_ping_obj` block — **before** `_check_ping`, same pattern as `mcp_version`, so seed survives the RCON-down error path — with a bool-guarded `isinstance(..., int)` guard in `_check_ping` style; carried on the success return **and both error returns**. `_check_ping` itself unchanged. |
| `run-monitor/state.py` | `MonitorState` holds `_seed`/`_seed_source` next to `_mcp_version`/`_mod_version`; `update()` follows the **mod_version convention** (`if poll.seed is not None or poll.connected`) so an RCON-down poll never wipes the last-known seed; `_build_active_run_record_locked` adds `"seed"`; `_build_snapshot_locked`'s `connection` block adds `"seed"` + `"seed_source"`. (The Issue says "serve.py passthrough" — verified: serve.py only wires `MonitorState` and serves `state.snapshot()`/`state.history_snapshot()`; **no serve.py edit**.) |
| `run-monitor/history.py` | `_sanitize_run` whitelist adds `"seed": _clean_int(raw.get("seed"))` beside `mcp_version`/`mod_version`. **No `SCHEMA_VERSION` bump** — additive optional field; the loader's `.get` tolerates absence (pre-change rows → `seed` None). `history_snapshot()` passes sanitized records through, so `/api/history` carries seed automatically. `seed_source` is **not** persisted (derivable: seed≠null ⟺ "launcher-recorded"). |
| `run-monitor/index.html` | RCON badge (~L1240): append `" · seed <n>"` only when `typeof conn.seed === "number"` — **hidden when null/absent** (type-B honest unknown; never invent). History meta (`addMeta` block ~L1806): a `Seed` badge only when `typeof run.seed === "number"` — the cross-run comparison surface. All via `textContent`/`makeEl` (no-`innerHTML` invariant unchanged). |
| `run-monitor/README.md` | `/api/snapshot` + `/api/history` field rows (L46–47): mention `seed` (+ `seed_source` in the snapshot). The "No secrets or host paths" paragraph stays true — the seed is a map parameter `ping` already exposes, not a secret. |
| `run-monitor/test_run_monitor.py` | FakeActions ping payload gains `seed`/`seed_source` keys. New cases: seed present → `PollResult` + `connection.seed` + run record; **legacy payload without the keys** → None/None (backward compat); seed null → connection null + history row null; RCON-down → `PollResult.seed` None (honest). The existing no-secret pin (`test_factory_filters_ambient_and_snapshot_has_no_secrets_or_host_paths`, ~L539, `rcon_host`/host-path assertions) **stays green untouched** — seed is not a secret and nothing else new enters the raw payload. |
| `run-monitor/test_history.py` | `_sanitize_run` keeps a seed int; null round-trip; unknown keys still stripped; a pre-change row (no `seed` key) loads as `seed` None. |

One reviewable PR: ~7 files, well under 200 net lines (~25 code + ~80 tests + ~6 docs). Offline CI already runs the `run-monitor` discover step (`.github/workflows/ci.yml`) → new cases are covered automatically.

**Verified unchanged (no edits):** `factorio-mcp/` (ping payload shipped with #707), `run-monitor/serve.py` (wiring only), `format_timing_tsv` (QA TSV columns unchanged — seed is not a milestone column), the mod, sidecar/launcher scripts (#703 owns them).

## Out of scope

- **Network seed publisher** (third-machine / compose-host route) — future work named in #703; a type-B operator-machine monitor honestly shows null here.
- Sidecar/ping design changes (#707/#703 own them); mod changes; console `/seed` — **forbidden** (achievements; `gotchas/factorio-lua-console-disables-achievements.md`).
- `seed_source` in history rows or the UI (derivable from seed).
- Any touch of the server.lan type-B play world, QA-world wipes, or the local dev Factorio server (the live gate is scratch-only and read-only).

## Player skills

**N/A** — run-monitor is a human-only read-only dashboard (#483); grep-verified no `skill-library/` skill references it. This slice changes no MCP tool, mod API, player harness, or gameplay mechanic (the ping fields shipped with #707); it adds dashboard display + history persistence only. No allowlist/README change.

## Steps

1. **`collector.py`:** `PollResult` fields + `raw_ping_obj` extraction (bool-guarded int; before `_check_ping`; carried on all three return paths).
2. **`state.py`:** hold + `update()` (mod_version convention) + run-record `"seed"` + snapshot `connection.seed`/`connection.seed_source`.
3. **`history.py`:** `_sanitize_run` `"seed": _clean_int(...)` (no schema bump).
4. **`index.html`:** conn-badge seed suffix + history-meta `Seed` badge (number-guarded; hidden when null; `textContent` only).
5. **Tests:** `test_run_monitor.py` (present / legacy-absent / null / RCON-down; no-secret pin green), `test_history.py` (sanitize / round-trip / old rows).
6. **`README.md`:** the two API field rows.
7. **Verify + PR** referencing #705; different-agent review; **no merge by agents**.

## Done when

- [ ] `/api/snapshot` carries `connection.seed`/`connection.seed_source`; seed is extracted on every ping success path (RCON-down → None, #335 symmetry); a legacy ping payload without the keys yields None/None (no crash).
- [ ] Run records + `/api/history` rows carry `seed` (int|null); an old store (no key) loads as null; unknown keys are still stripped; `SCHEMA_VERSION` unchanged.
- [ ] UI: seed next to the mod version when present; **hidden when null/absent**; history panel shows a per-run `Seed` badge when present; no `innerHTML`.
- [ ] No-secret pins (`rcon_host` / host-path assertions) stay green; README field rows updated.
- [ ] **Offline CI green** (the run-monitor discover includes the new cases; no hand re-run needed).
- [ ] Live gate (read-only, scratch-only): a scratch server (`FACTOGENT_CACHE=<tmp>` + `FACTOGENT_FRESH_SAVE=1` + free `FACTOGENT_RCON_PORT`/`FACTOGENT_GAME_PORT` + `FACTOGENT_MAP_GEN_SEED=<test>`) with run-monitor against the same scratch cache (`--store <tmp>`) shows the seed in snapshot + history row; a null case (no sidecar / `FACTOGENT_SEED_FILE=<nonexistent>`) shows null everywhere. **No console command anywhere**; never touch server.lan; never disturb the local dev Factorio server (scratch ports/cache — `start-server.sh` refuses `FACTOGENT_FRESH_SAVE=1` when RCON appears live on the target port); no wipe of the real `.cache/`.
- [ ] PR reviewed by a different agent; **agents do not merge**.

## Risks / open questions

- **Parallel adjacency — PR #709** (`feat/706-factory-force-filter`, open, approved): touches `collector.py`'s `obs_args` region; #705 touches the ping-parse region + the `PollResult` dataclass. Different sections — keep the diff **section-scoped**; if #709 merges first, rebase (`PollResult` additions are additive; no semantic overlap). The local checkout was on the feat/706 branch — this plan's branch is cut from `origin/main` @ `c6e1973`.
- **Task context said #707 was "awaiting merge"** — re-checked: **merged** (`c6e1973`). No wait; the seed is already on main.
- **Type-B topology:** an operator-machine monitor has no filesystem route into the Compose host → ping carries null → UI hidden + history null. Expected and honest (#703 topology matrix; decision page), not a bug.
- **Issue's "serve.py passthrough"** — verified `state.py` is the actual passthrough; serve.py needs no edit (noted in scope).
- **`active-plan` contention:** #706 currently holds `active-plan` while its feature PR #709 is open. Per contract the planner does not remove another slice's label — **PM asked to clear #706** when #705 takes the slot.
- Issue **Status**: #705 has no linked Projects board (`projectItems: []`, same as #703) — the `active-plan` label (applied) is the working mechanism; PM: set Status `Todo` if a board exists.
- **`seed_source` not persisted** in history — derivable (seed≠null ⟺ launcher-recorded); revisit only if a second seed source ever appears.
