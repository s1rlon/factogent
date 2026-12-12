# Plan: MCP `ping` reports the map seed (launcher-recorded sidecar; compose parity + skill session types)

**GitHub issue:** #703
**After merge:** [#702](https://github.com/s1rlon/factogent/pull/702) @ `0b3ca97`
**Revision 2 (2026-12-12):** consultant topology fact — live multiplayer runs via `factorio-api/compose/` (Docker, LAN host); the original sidecar design reported null there. Plan now covers **both** launch topologies (compose parity + configurable MCP seed path).
**Revision 3 (2026-12-12):** consultant confirmed this live-play session is **session type B** per [`pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md) — the SoT for session types: dedicated LAN Compose host, Docker Compose **only** (LXC `start-server.sh` is never joinable — hard rule). Topology matrix below now aligns with the skill's Modes A/B/C and states the type-B null consequence explicitly.

## Goal

MCP `ping` reports the world's map **seed** as `seed` + `seed_source: "launcher-recorded"`, read from a sidecar file the launcher writes at save-creation time — in **both** topologies: the LXC/repo-host path (`factorio-api/scripts/start-server.sh` → `$CACHE/map-seed`) and the **compose Docker path** (`factorio-api/compose/entrypoint.sh` → bind-mounted run-data dir, host-readable). Factorio 2.1.25 exposes **no Lua path** to the seed (probed live: `game.seed`, `map_generator_seed`, `map_seed`, `world_seed`, `map_settings.seed`, `map_generator_settings.seed` all error) and console `/seed` **disables achievements** (gotcha `gotchas/factorio-lua-console-disables-achievements.md`) — so the launcher, which generates/passes `--map-gen-seed` at `--create`, is the only honest seed oracle. An MCP with no filesystem route into the world — the **canonical skill type-B case** (operator-machine harness over LAN RCON) — reports **null — honest unknown**. Done means: both create paths record the seed; QA wipes remove it; `ping` reports `seed`/`seed_source` on every success path (null when absent/malformed — never invented, never console-read); no mod change; SERVER_INFO 0.3.67→0.3.68; offline + live gates and docs (incl. compose docs) updated.

Decision of record: ai-memory `decisions/ping-map-seed-launcher-recorded.md` (consultant-approved 2026-12-12, "run it"). Revisions 2–3 (compose topology; skill session-type alignment) are the consultant's 2026-12-12 follow-up instructions; PM may append them to the decision page post-merge. No new decision page needed.

## Design (fixed — implementer does not re-litigate)

**Seed write sites (create-only, both topologies):**

| Launcher | Sidecar | Notes |
|---|---|---|
| `scripts/start-server.sh` | `$CACHE/map-seed` (`CACHE="${FACTOGENT_CACHE:-$ROOT/.cache}"`, line 10) | All three #698 seed modes record (fixed default / `FACTOGENT_PLAY=1` random / explicit override). Write **after** successful `--create` (`set -e`: failed create → no sidecar → honest null). Resume branch untouched. |
| `compose/entrypoint.sh` | `${RUN_DATA_DIR}/map-seed`; container path fixed `/factorio/run-data` (compose mounts host `${RUN_DATA_DIR:-./run-data}` → `/factorio/run-data`) | **Fixed seed only** (`FACTOGENT_MAP_GEN_SEED:-284042001`) — **no play mode here** (separate concern, Risks). Write after successful `--create`; resume untouched. Bind mount is **host-readable by design** (that's the docker-host-MCP route); document the `.env` knob `RUN_DATA_DIR`. |

**MCP read (one rule):** `FACTOGENT_SEED_FILE` env wins; else `${FACTOGENT_CACHE:-<repo>/.cache}/map-seed` (preserves start-server.sh behavior with zero config). `read_recorded_seed()` in `mcp_actions.py`: parse `int(text.strip())`; **any** `OSError`/`ValueError` (missing/unreadable/malformed) → `None`. Never invent, never console-read, never touch RCON for this.

**Topology matrix (document in `factorio-mcp/README.md`; session types per [`pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md) — the SoT for session types):**

| Skill session type | Where MCP/harness runs | Seed source | MCP config | `ping.seed` |
|---|---|---|---|---|
| **A / C** — QA milestone-run / per-feature (local `start-server.sh`) | co-located with the launcher (LXC / repo host) | `$CACHE/map-seed` | none (default path) | recorded seed (null before first create) |
| **B** — live observe / join-and-watch (dedicated LAN **Compose** host; *never* LXC `start-server.sh` — hard rule, not desktop-joinable) | **canonical: operator machine** (no-LLM demo / local `qa` / human-launched `player/`, LAN `FACTOGENT_RCON_*` env) | none — no filesystem route into the container | unset | **null — honest unknown** (this live-play session). HTTP seed publisher = out of scope / future. |
| **B** — same compose world | **on the docker host itself** | entrypoint → container `/factorio/run-data/map-seed` = host `${RUN_DATA_DIR}/map-seed` (bind mount) | `FACTOGENT_SEED_FILE=<host run-data>/map-seed` | recorded seed |

**Type-B consequence (explicit):** the MCP runs **where the harness runs**. The canonical type-B player harness is human-launched on the **operator machine** with LAN `FACTOGENT_RCON_*` env (skill Mode B §4) → no filesystem route into the compose host → `ping` reports `seed: null` — **expected and honest, not a bug**. Only a harness running **on the docker host** gets the recorded seed (bind-mounted run-data + `FACTOGENT_SEED_FILE`). This session is type B per the consultant.

**Ping payload:** `ping_success_payload()` gains `seed` (int|null) + `seed_source` (`"launcher-recorded"` when recorded, else null). **Always present** on every success path — RCON up (plain-`pong` and JSON pongs), RCON down (#335 invariant: still succeeds) — one construction site covers all. Ping never hard-fails on the sidecar. Provenance text: *launcher-recorded, not live game truth* (sidecar = seed of the **last create**, never verified against the running save).

**Versions:** `SERVER_INFO` 0.3.67→**0.3.68** (`mcp_constants.py`); mod stays **0.3.69** — **no mod / remote-interface change**.

**Wipe parity:** `scripts/reset-qa-world.sh` removes `$CACHE/map-seed` with the saves. Compose: the skill Mode B wipe (`docker compose down` + `docker volume rm <project>_factogent-data`) removes the save **volume** but the bind-mounted run-data dir **survives** — the compose README must document that a full world wipe also removes `${RUN_DATA_DIR}` (at minimum `map-seed`), so ping returns to null until the next create. The inline `FACTOGENT_FRESH_SAVE=1` path self-heals (wipe → create rewrites).

## In scope

| File | Change |
|---|---|
| `factorio-api/scripts/start-server.sh` | After successful `--create`: `printf '%s\n' "$MAP_GEN_SEED" > "$CACHE/map-seed"` + comment (~4 lines). Resume untouched. |
| `factorio-api/scripts/reset-qa-world.sh` | `rm -f -- "$CACHE/map-seed"` + log note (~2 lines). |
| `factorio-api/compose/entrypoint.sh` | `RUN_DATA_DIR="${RUN_DATA_DIR:-/factorio/run-data}"`; after successful `--create`: `mkdir -p` + write `${RUN_DATA_DIR}/map-seed` (~5 lines). No play mode, no seed-resolution change. |
| `factorio-api/compose/docker-compose.yml` | Volume `- ${RUN_DATA_DIR:-./run-data}:/factorio/run-data` (1 line). |
| `factorio-api/compose/.env.example` | Commented `RUN_DATA_DIR` knob (host run-data dir; readable-by-design) (~3 lines). |
| `factorio-api/scripts/test_start_server_offline.sh` | Sidecar assertions: A/B/C (default/play/override) → sidecar equals resolved seed; D (resume) → pre-existing sidecar unchanged. |
| `factorio-api/scripts/test_fresh_save_offline.sh` | One assertion: after `reset-qa-world.sh`, `$CACHE/map-seed` is gone. |
| `factorio-api/compose/test_entrypoint_offline.sh` (new) | Stub-binary offline test (same pattern as `test_start_server_offline.sh`; all entrypoint paths are env-overridable): A default create → sidecar `284042001` + recorded argv; B `FACTOGENT_MAP_GEN_SEED=777` → `777`; C resume (pre-placed save) → sidecar unchanged; D **play ignored**: `FACTOGENT_PLAY=1` → still `284042001` (guards the no-play-mode boundary). |
| `factorio-mcp/mcp_actions.py` | `read_recorded_seed()` (`FACTOGENT_SEED_FILE` → `${FACTOGENT_CACHE:-<repo>/.cache}/map-seed`, int-or-None) + `seed`/`seed_source` in `ping_success_payload()` (~25 lines). |
| `factorio-mcp/mcp_constants.py` | `SERVER_INFO` → `0.3.68`; ping description: seed fields + provenance (launcher-recorded sidecar; null when absent **or no filesystem route**; not live game truth; never console-read). |
| `factorio-mcp/test_offline.py` | Cases: `FACTOGENT_SEED_FILE` override present → int + `"launcher-recorded"`; absent → null/null; malformed → null/null; default `FACTOGENT_CACHE` path; RCON-down path carries fields (extend #335 test's `McpSession(env=…)`). **Update existing full-dict ping assertions** (~L336 `test_ping_closed_port_hides_sentinel`, ~L346–372 decode tests) for the new keys. |
| `factorio-mcp/test_live.py` | Extend `test_ping_and_get_state` (FACTOGENT_LIVE-gated): keys present, types correct (`int`|null / str|null), consistent with the sidecar file when configured/present. Read-only; no console command. |
| `factorio-mcp/README.md` | Ping tool-table row (L65): fields + provenance; env table (~L50–55): `FACTOGENT_SEED_FILE` (+ `FACTOGENT_CACHE`) rows; **topology matrix** (above, condensed; cites `start-factorio-session` as session-type SoT). |
| `docs/factorio-api.md` | Ping row (L23, MCP-merge side) + `start-server.sh` script row: sidecar note. |
| `factorio-api/README.md` | Map-gen bullet (L15): one clause — create records the seed to `.cache/map-seed` for `ping` (#703). |
| `factorio-api/compose/README.md` | Volumes table: run-data row (bind mount, host-readable by design); wipe-parity note aligned with the skill Mode B wipe (`docker volume rm` leaves the bind mount — remove `${RUN_DATA_DIR}`/`map-seed` with it → null); `.env` knob. |
| `docs/operations.md` | Compose-stack paragraph (~L62/L92): sidecar recorded at create; docker-host MCP sets `FACTOGENT_SEED_FILE`; **skill type-B** operator-machine harness → null (session types per `start-factorio-session`). |

One reviewable PR: ~17 files, well under 200 net lines (shell ~15 + ~70 test, Python ~30, docs ~25). Offline CI runs `unittest discover` for the Python side; both shell tests are local offline gates (stub binary, tmp dirs — the real `.cache/` and the demo host are never touched).

**Verified unchanged (no edits):** `factorio-api/mod/` (0.3.69 stays), `factorio-api/compose/Dockerfile` + `server-settings.template.json`, `mcp_rcon.py` / `rcon_client.py` (RCON path untouched), smoke scripts pinning `284042001`, `fresh-save-lib.sh`, compose seed resolution / fixed-seed behavior (only the sidecar write is added).

## Out of scope

- Console `/seed` anywhere in the player path — **forbidden** (achievements); this design exists to avoid it. No mod-side seed exposure (impossible — no Lua path). Reading the seed from the save file (binary scrape).
- **Compose play mode / random seed** — compose stays fixed-seed; #698 play-mode parity for compose is a **separate follow-up** (Risks; PM nominates).
- **HTTP seed publisher** (third-machine MCP route) — future work; today that topology honestly reports null.
- Cloud in-VM e2e seed behavior; `map-gen-settings.dev.json` content.

## Player skills

**N/A** — `ping` is a diagnostic/version probe, not a gameplay mechanic: no `skill-library/` skill documents the ping payload (verified by grep — no ping-related how-skill exists), and the PM skill `pm/skills/start-factorio-session/` checks only `mcp_version`/`mod_version` drift (its ping references are version checks, not payload pins). The new fields are additive; no allowlist/README change.

## Steps

1. **`start-server.sh`:** write the sidecar after the successful `--create` (all three seed modes flow through the same `--map-gen-seed "$MAP_GEN_SEED"` line — one write covers them). Resume untouched.
2. **`reset-qa-world.sh`:** delete `$CACHE/map-seed` next to the save wipe.
3. **Compose parity:** `docker-compose.yml` volume + `.env.example` knob + `entrypoint.sh` create-only write (`RUN_DATA_DIR` default `/factorio/run-data`). No seed-resolution/play-mode change.
4. **Shell tests:** extend `test_start_server_offline.sh` (A/B/C sidecar content; D resume-untouched), `test_fresh_save_offline.sh` (wipe removes sidecar); new `compose/test_entrypoint_offline.sh` (A–D incl. play-ignored guard). Stub harness keeps everything in tmp dirs.
5. **`mcp_actions.py`:** `read_recorded_seed()` (`FACTOGENT_SEED_FILE` → cache default; int-or-None) + the two payload fields in `ping_success_payload()`.
6. **`mcp_constants.py`:** SERVER_INFO `0.3.68`; ping description provenance sentence (incl. "no filesystem route → null").
7. **`test_offline.py`:** new cases (env override / default path / absent / malformed / RCON-down); update existing full-dict ping assertions.
8. **`test_live.py`:** extend the ping test (keys/types/sidecar consistency; FACTOGENT_LIVE gate; read-only).
9. **Docs:** the six touchpoints above (incl. compose README wipe parity + operations.md topology note).
10. **Verify + PR** referencing #703 (implement PR carries `Closes #703`); different-agent review; **no merge by agents**.

## Done when

- [ ] `start-server.sh` create (default / play / explicit override) writes `$CACHE/map-seed` = the resolved seed; resume leaves it byte-identical; a failed `--create` leaves no sidecar.
- [ ] `compose/entrypoint.sh` create writes `${RUN_DATA_DIR}/map-seed` (fixed default and explicit override); resume untouched; `FACTOGENT_PLAY=1` is **ignored** (fixed seed — test D guard); compose volume + `.env.example` knob + README wipe-parity note land.
- [ ] `reset-qa-world.sh` removes the sidecar; `test_start_server_offline.sh` + `test_fresh_save_offline.sh` + new `compose/test_entrypoint_offline.sh` pass offline (scratch tmp dirs only — the real `.cache/saves/` is never created/wiped by verification, and no docker command touches the demo host).
- [ ] `ping` carries `seed` + `seed_source` on **every** success path (RCON up/down, plain-pong, JSON-pong); `FACTOGENT_SEED_FILE` override honored; absent/malformed/no-route → `null`/`null`; RCON-down still succeeds (#335).
- [ ] Topology matrix (skill types **A/C** · **B operator-machine** · **B docker-host**) documented in `factorio-mcp/README.md`, citing `pm/skills/start-factorio-session/SKILL.md` as the session-type SoT; the type-B operator-machine **null** consequence is stated explicitly as expected/honest (HTTP publisher named as future/out-of-scope).
- [ ] `SERVER_INFO` = `0.3.68`; mod `info.json` still `0.3.69`; no mod/remote diff.
- [ ] No console command (`/seed` or otherwise) anywhere in the new code paths — grep guard; achievements stay intact (the live play server is never probed with console during verification).
- [ ] **Offline CI green** (`.github/workflows/ci.yml` — `factorio-mcp` discover includes the new cases; no hand re-run needed).
- [ ] Live gate (local, manual, `FACTOGENT_LIVE=1`): read-only `ping` against the running QA world — keys present, types correct, `seed` consistent with the configured sidecar when it exists; scratch-cache create loop (tmp `FACTOGENT_CACHE` + stub) shows the recorded seed end-to-end. **No wipe/recreate of the real `.cache/` save during verification**; no console command against the live server.
- [ ] Docs updated: `mcp_constants.py` ping description, `factorio-mcp/README.md` (ping row + env table + matrix), `docs/factorio-api.md`, `factorio-api/README.md`, `compose/README.md`, `docs/operations.md`.
- [ ] PR reviewed by a different agent; **agents do not merge**.

## Risks / open questions

- **Compose has NO `FACTOGENT_PLAY` parity (fixed seed `284042001` only)** — the #698 random-seed play decision **does not reach the compose stack** until a separate follow-up slice; flag for the **PM** (out of this slice). This plan deliberately does not touch compose seed resolution; test D guards the boundary so a future play-mode PR can't silently drift here.
- **Bind-mounted sidecar survives a volume-only wipe** (Mode B's `docker volume rm <project>_factogent-data` removes the save volume, not `${RUN_DATA_DIR}`) → stale seed until removed. Mitigation: compose README wipe-parity note (remove run-data dir with the volume); semantics stay "last create".
- **Sidecar-vs-running-save drift** (manual save swaps): accepted — field is *launcher-recorded* provenance by name; tool description says "not live game truth"; wipes narrow the window.
- **FRESH_SAVE wipe → failed create** (LXC inline path): a previous sidecar could linger until the next successful create. Narrow; not worth lib surgery.
- **`FACTOGENT_SEED_FILE` / `FACTOGENT_CACHE` seam:** a misconfigured harness env reports null — honest by design; the env table + topology matrix make the fix obvious.
- **Existing full-dict ping assertions break** on the new keys — updated in the same PR (Step 7); QA parsers keying on exact body equality should note the additive fields in the PR description.
- Issue **Status** field: no linked Projects board on #698/#703 (`projectItems: []`) and the local `gh` token lacks `read:project` — the `active-plan` label (applied) is the working mechanism; PM: set Status `Todo` if a board exists.
- Post-merge (PM): flip `decisions/ping-map-seed-launcher-recorded.md` Status to shipped; append the revision-2 topology note; nominate the compose play-mode follow-up Issue.
