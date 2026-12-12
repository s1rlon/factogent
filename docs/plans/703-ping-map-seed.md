# Plan: MCP `ping` reports the map seed (launcher-recorded sidecar)

**GitHub issue:** #703
**After merge:** [#702](https://github.com/s1rlon/factogent/pull/702) @ `0b3ca97`

## Goal

MCP `ping` reports the world's map **seed** as `seed` + `seed_source: "launcher-recorded"`, read from a sidecar file the launcher writes at save-creation time. Factorio 2.1.25 exposes **no Lua path** to the seed (probed live: `game.seed`, `map_generator_seed`, `map_seed`, `world_seed`, `map_settings.seed`, `map_generator_settings.seed` all error) and console `/seed` **disables achievements** (gotcha `gotchas/factorio-lua-console-disables-achievements.md`) — so the launcher, which generates/passes `--map-gen-seed` at `--create`, is the only honest seed oracle. Done means: create-path launches record the seed to `.cache/map-seed`; QA wipe removes it; `ping` reports `seed`/`seed_source` on every success path (null when absent — never invented, never console-read); no mod change; SERVER_INFO 0.3.67→0.3.68; offline + live gates and docs updated.

Decision of record: ai-memory `decisions/ping-map-seed-launcher-recorded.md` (consultant-approved 2026-12-12, "run it"). No new decision page needed — after merge the PM may flip that page's Status line to shipped.

## Design (fixed by the decision — implementer does not re-litigate)

- **Sidecar:** `$CACHE/map-seed`, single line: the seed integer + newline. `CACHE="${FACTOGENT_CACHE:-$ROOT/.cache}"` — the variable `start-server.sh` already computes (line 10).
- **Write timing:** the `--create` branch of `start-server.sh` **only**, after `--create` succeeds (`set -e` means a failed create leaves no sidecar — honest null). All three seed modes record: fixed default `284042001`, `FACTOGENT_PLAY=1` random, explicit `FACTOGENT_MAP_GEN_SEED` (#698 precedence untouched). **Resume never reaches the create branch → sidecar untouched.**
- **Stale-vs-resume semantics (decided):** the sidecar reflects the **last launcher create**, not a live read of the running save (there is no live read — that is the whole point). Documented in the tool description as *launcher-recorded, not live game truth*. QA wipe (`reset-qa-world.sh`) deletes the sidecar with the saves, so the stale window is narrow (manual save swaps aside — Risks).
- **QA parity:** `reset-qa-world.sh` removes `$CACHE/map-seed` alongside `factogent_delete_disposable_saves`. The inline `FACTOGENT_FRESH_SAVE=1` path in `start-server.sh` self-heals (wipe → create rewrites the sidecar); no change there.
- **MCP read:** `read_recorded_seed()` in `mcp_actions.py` — path = `${FACTOGENT_CACHE:-<repo>/.cache}/map-seed` (mirrors the launcher's CACHE resolution; repo-relative default follows the `rcon_client.default_password_path()` precedent). Parse `int(text.strip())`; **any** `OSError`/`ValueError` (missing, unreadable, malformed) → `None`. Never invent, never run a console command, never touch RCON for this.
- **Ping payload:** `ping_success_payload()` gains `seed` (int|null) + `seed_source` (`"launcher-recorded"` when a seed was recorded, else null). **Always present** on every success path — RCON up (plain-`pong` and JSON pongs), RCON down (#335 invariant: still succeeds), so one construction site covers all. Ping never hard-fails on the sidecar.
- **Versions:** `SERVER_INFO` 0.3.67→**0.3.68** (`mcp_constants.py`); mod stays **0.3.69** — **no mod / remote-interface change** (the mod's `factogent.ping` remote keeps returning what it returns; the seed is merged MCP-side).

## In scope

| File | Change |
|---|---|
| `factorio-api/scripts/start-server.sh` | After successful `--create`: `printf '%s\n' "$MAP_GEN_SEED" > "$CACHE/map-seed"` + comment (~4 lines). Resume branch untouched. |
| `factorio-api/scripts/reset-qa-world.sh` | `rm -f -- "$CACHE/map-seed"` + log note (~2 lines). |
| `factorio-api/scripts/test_start_server_offline.sh` | Sidecar assertions: cases A/B/C (default/play/override) → sidecar equals the resolved seed; case D (resume) → pre-existing sidecar unchanged. |
| `factorio-api/scripts/test_fresh_save_offline.sh` | One assertion: after `reset-qa-world.sh`, `$CACHE/map-seed` is gone. |
| `factorio-mcp/mcp_actions.py` | `read_recorded_seed()` + `seed`/`seed_source` in `ping_success_payload()` (~20 lines). |
| `factorio-mcp/mcp_constants.py` | `SERVER_INFO` → `0.3.68`; ping description: seed fields + provenance (launcher-recorded sidecar; null when absent; not live game truth; never console-read). |
| `factorio-mcp/test_offline.py` | New cases: sidecar present → int + `"launcher-recorded"`; absent → null/null; malformed → null/null; RCON-down path carries the fields (extend the #335 test's `McpSession(env=…)` with `FACTOGENT_CACHE=<tmp>`). **Update existing full-dict ping assertions** (~L336 `test_ping_closed_port_hides_sentinel`, ~L346–372 decode tests) for the new keys. |
| `factorio-mcp/test_live.py` | Extend `test_ping_and_get_state` (FACTOGENT_LIVE-gated): `seed`/`seed_source` keys present, types correct (`int`|null / str|null), and — when `.cache/map-seed` exists — `seed` equals its content. Read-only; no console command. |
| `factorio-mcp/README.md` | Ping tool-table row (L65): add the two fields + provenance. |
| `docs/factorio-api.md` | Ping row (L23, MCP-merge side) + `start-server.sh` script row: sidecar note. |
| `factorio-api/README.md` | Map-gen bullet (L15): one clause — create records the seed to `.cache/map-seed` for `ping` (#703). |

One reviewable PR: ~11 files, well under 100 net lines (shell ~10, Python ~35, tests ~90, docs ~8). Offline CI runs `unittest discover` — the Python changes are covered there; the shell tests are local offline gates like their predecessors.

**Verified unchanged (no edits):** `factorio-api/mod/` (0.3.69 stays), `factorio-api/compose/entrypoint.sh` (demo-host mirror — out of scope below), `mcp_rcon.py` / `rcon_client.py` (RCON path untouched), smoke scripts pinning `284042001`, `fresh-save-lib.sh` (wipe semantics untouched — sidecar removal is a reset-script line, not a lib change).

## Out of scope

- Console `/seed` anywhere in the player path — **forbidden** (achievements); this design exists to avoid it. No mod-side seed exposure (impossible — no Lua path).
- Reading the seed from the save file (binary scrape — not the decision).
- `compose/entrypoint.sh` seed recording (demo host keeps fixed seed; #698 precedent: independent mirror verified unchanged — compose-host `ping` reports null until a follow-up, acceptable).
- Cloud in-VM e2e seed behavior; `map-gen-settings.dev.json` content; #698 seed precedence rules.

## Player skills

**N/A** — `ping` is a diagnostic/version probe, not a gameplay mechanic: no `skill-library/` skill documents the ping payload (verified by grep — no ping-related how-skill exists), and the PM skill `pm/skills/start-factorio-session/` checks only `mcp_version`/`mod_version` drift (its ping references are version checks, not payload pins). The new fields are additive; no allowlist/README change.

## Steps

1. **`start-server.sh`:** write the sidecar after the successful `--create` invocation (all three seed modes flow through the same `--map-gen-seed "$MAP_GEN_SEED"` line — one write covers them). Resume branch untouched.
2. **`reset-qa-world.sh`:** delete `$CACHE/map-seed` next to the save wipe.
3. **Shell tests:** extend `test_start_server_offline.sh` (A/B/C sidecar content; D resume-untouched) and `test_fresh_save_offline.sh` (wipe removes sidecar). Stub harness keeps everything in tmp `FACTOGENT_CACHE` — the real `.cache/` is never touched.
4. **`mcp_actions.py`:** `read_recorded_seed()` (env-aware path, int-or-None) + the two payload fields in `ping_success_payload()`.
5. **`mcp_constants.py`:** SERVER_INFO `0.3.68`; ping description provenance sentence.
6. **`test_offline.py`:** new present/absent/malformed/RCON-down cases; update the existing full-dict ping assertions.
7. **`test_live.py`:** extend the ping test (keys/types/sidecar consistency; FACTOGENT_LIVE gate; read-only).
8. **Docs:** the four touchpoints above.
9. **Verify + PR** referencing #703 (implement PR carries `Closes #703`); different-agent review; **no merge by agents**.

## Done when

- [ ] `start-server.sh` create (default / play / explicit override) writes `$CACHE/map-seed` = the resolved seed; resume leaves it byte-identical; a failed `--create` leaves no sidecar.
- [ ] `reset-qa-world.sh` removes the sidecar; `test_start_server_offline.sh` + `test_fresh_save_offline.sh` pass offline (scratch `FACTOGENT_CACHE` only — the real `.cache/saves/` is never created/wiped by verification).
- [ ] `ping` carries `seed` + `seed_source` on **every** success path (RCON up/down, plain-pong, JSON-pong); absent sidecar → `null`/`null`; malformed → `null`/`null`; RCON-down still succeeds (#335).
- [ ] `SERVER_INFO` = `0.3.68`; mod `info.json` still `0.3.69`; no mod/remote diff.
- [ ] No console command (`/seed` or otherwise) anywhere in the new code paths — grep guard; achievements stay intact (the live play server is never probed with console during verification).
- [ ] **Offline CI green** (`.github/workflows/ci.yml` — `factorio-mcp` discover includes the new cases; no hand re-run needed).
- [ ] Live gate (local, manual, `FACTOGENT_LIVE=1`): read-only `ping` against the running QA world — keys present, types correct, `seed` consistent with `.cache/map-seed` when it exists; a scratch-cache create loop (separate tmp `FACTOGENT_CACHE` + stub binary) shows the recorded seed end-to-end. **No wipe/recreate of the real `.cache/` save during verification** (scratch cache like #698's implementor); no console command against the live server.
- [ ] Docs updated: `mcp_constants.py` ping description, `factorio-mcp/README.md` tool table, `docs/factorio-api.md` ping + script rows, `factorio-api/README.md` map-gen bullet.
- [ ] PR reviewed by a different agent; **agents do not merge**.

## Risks / open questions

- **Sidecar-vs-running-save drift:** manual save swaps (drop in an `agent.zip` without a launcher create) leave the sidecar describing the last create. Accepted: the field is *launcher-recorded* provenance by name; QA wipe narrows the window; the tool description says "not live game truth".
- **FRESH_SAVE wipe → failed create:** the inline wipe path deletes saves before `--create`; if create then fails, a previous sidecar could linger until the next successful create. Narrow (next create overwrites; QA wipe removes); not worth lib surgery.
- **`FACTOGENT_CACHE` seam:** if the launcher runs with a scratch cache but the MCP process doesn't see that env, `ping` reports null — honest by design; same env-seam pattern the offline tests already use (`McpSession(env=…)`).
- **Existing full-dict ping assertions break** on the new keys — updated in the same PR (Steps 6); QA parsers keying on exact body equality should note the additive fields in the PR description.
- No open Issue currently carries `active-plan` (verified at plan time) — #703 takes the slot; no PM clearing needed. Issue **Status** field: the repo has no linked Projects board on #698/#703 (`projectItems: []`) and the local `gh` token lacks `read:project`, so the label is the working mechanism — PM: set Status `Todo` if a board exists.
- Post-merge (PM): flip `decisions/ping-map-seed-launcher-recorded.md` Status to shipped.
