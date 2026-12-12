# Plan: play-session servers use a random map seed (fixed seed stays QA-only)

**GitHub issue:** #698
**After merge:** [#695](https://github.com/s1rlon/factogent/pull/695) @ `3f9b834`

## Goal

A **consultant-joinable play launch** (`player/` completion path) creates its Factorio world with a **random map seed**, while the **QA/dev default stays fixed seed `284042001`** (#284 reproducibility, smoke-test pins). Mechanism: an explicit **play mode** on `factorio-api/scripts/start-server.sh` — env flag `FACTOGENT_PLAY=1` — that only affects the `--create` path; resume of an existing save is untouched. The chosen seed is logged to stderr (like the existing create line) so bug reports can cite it. `player/README.md` and the docs surfaces that describe server startup are updated. Done means: play launch → random seed + logged; default/QA launch → `284042001` unchanged; offline test covers all four seed cases.

Decision of record: ai-memory `decisions/play-session-random-seed.md` (consultant, 2026-12-12; "decided, implementation pending"). No new decision page needed — after merge the PM may flip that page's Status line.

## Mechanism choice (plan picks one, with justification)

**Env flag `FACTOGENT_PLAY=1` on `start-server.sh`** — not a `start-play-server.sh` wrapper.

- The script is already env-driven (`FACTOGENT_FRESH_SAVE`, `FACTOGENT_MAP_GEN_SEED`, `FACTOGENT_RCON_HOST`, …); a flag is the established pattern and adds no second entry point to document, test, or keep in sync.
- Play mode shares the whole server lifecycle (password file, settings template, save path, RCON binds) — a mode of the same script; a wrapper would only re-exec with an env and add a divergent second name.
- One-line play launch: `FACTOGENT_PLAY=1 factorio-api/scripts/start-server.sh`.

Rejected alternatives: thin wrapper `start-play-server.sh` (extra file, duplicated exec surface, no behavioral gain); flag name `FACTOGENT_RANDOM_SEED=1` (names the mechanism, not the mode — the decision frames this as *play mode*; equivalent if the implementer disagrees, but this plan commits to `FACTOGENT_PLAY`).

**Precedence rules (all at `--create` only):**

| `FACTOGENT_PLAY` | `FACTOGENT_MAP_GEN_SEED` | Seed used |
|---|---|---|
| unset | unset | `284042001` (QA default — **unchanged**) |
| unset | set | explicit override (unchanged) |
| `1` | unset | **random** (generated) |
| `1` | set | explicit override wins (deliberate operator choice); log says which |

Existing save present → no create branch runs; both flags are no-ops (resume untouched — Factorio bakes the seed into the map). `FACTOGENT_PLAY=1` + `FACTOGENT_FRESH_SAVE=1` is allowed (wipe → fresh random world; no special handling — existing refuse-while-live logic unchanged).

**Random seed constraints:** integer in `[2, 2^31-1]`; avoid `0` (Factorio "random" sentinel in map-gen JSON) and `1` (see `map-gen-settings.dev.json` comment). Generate with `openssl rand -hex 4`, `/dev/urandom` + `od` fallback — mirroring the existing `gen_password()` pattern. Pass via the existing `--map-gen-seed` CLI flag (already overrides the JSON seed). **No change** to `map-gen-settings.dev.json` (peaceful_mode + fixed seed stay for QA/compose).

**Logging:** keep the create-line shape; default line unchanged (`seed=284042001 from map-gen-settings.dev.json`); play mode logs e.g. `creating save … (play mode: peaceful_mode + random seed=<seed>)`. Seed on stderr so bug reports can cite it.

## In scope

| File | Change |
|---|---|
| `factorio-api/scripts/start-server.sh` | Play-mode seed resolution + random seed generation + create-line log (~15-line diff). Create branch only. |
| `factorio-api/scripts/test_start_server_offline.sh` (new) | Offline stub-binary test — 4 cases below. No Factorio required. |
| `player/README.md` | Launch step 1 → `FACTOGENT_PLAY=1 …` + one-line note (random seed at fresh create; resume unchanged; delete `agent.zip` for a fresh world). |
| `factorio-api/README.md` | Lines 15 + 17 bullets: mention play mode / random seed at create. |
| `docs/factorio-api.md` | Line 12 (`start-server.sh` row): add `FACTOGENT_PLAY=1`; line 15 (map-gen row): note play mode overrides seed via CLI. |
| `docs/operations.md` | Dev server section (near lines 30/34): note play-session creates use a random seed; QA/dev default unchanged. |

One reviewable PR: ~6 files, well under 100 net lines. No Python/MCP/mod changes → Offline CI unaffected (it runs unittest suites only); the new shell test is a local offline gate like `test_fresh_save_offline.sh`.

**Verified unchanged (no edits):** `qa/instructions.md`, `qa/README.md`, `factorio-api/compose/entrypoint.sh` (independent mirror — demo host keeps fixed seed), `docs/cursor-cloud.md` (Cloud e2e keeps fixed seed), `pm/skills/start-factorio-session/` (QA path, fixed seed), smoke scripts pinning `284042001`, `reset-qa-world.sh` / `fresh-save-lib.sh` / `test_fresh_save_offline.sh` (wipe semantics untouched).

## Out of scope

- Peaceful-mode setting (seed only — decision page + Issue).
- QA wipe scripts / QA fresh baseline / smoke-test seed pins (all stay `284042001`).
- Compose demo-host seed behavior; Cloud in-VM e2e seed.
- Changing the default (no-flag) behavior; resume semantics.
- `map-gen-settings.dev.json` content.

## Player skills

**N/A** — seed selection at server start is an operator/harness launch concern (docs + script), not an in-game mechanic; no `skill-library/` change. The play-facing surface is `player/README.md` (harness doc, not a skill). The QA-facing `start-factorio-session` PM skill describes the fixed-seed QA path and stays as-is (verified).

## Steps

1. **`start-server.sh`:** resolve seed before the create branch — `FACTOGENT_MAP_GEN_SEED` set → use it (log source); else `FACTOGENT_PLAY=1` → generate random seed (constraints above) and log `play mode`; else default `284042001` (log unchanged). Create branch passes the resolved value via `--map-gen-seed` (already does). Update the create log line per mode. Resume branch untouched.
2. **`test_start_server_offline.sh` (new):** stub harness — tmp `FACTOGENT_ROOT` (copy of `map-gen-settings.dev.json`) + tmp `FACTOGENT_CACHE` with fake executable `$CACHE/factorio/bin/x64/factorio` that appends argv to a record file and exits 0 (also serves the final `--start-server` exec). Cases:
   - **A (QA regression):** default run → recorded argv has `--map-gen-seed 284042001`; stderr contains `284042001`.
   - **B (play):** fresh tmp cache, `FACTOGENT_PLAY=1` → seed is an integer ≥2, ≠ `284042001`, stderr contains it; run twice → seeds differ.
   - **C (precedence):** `FACTOGENT_PLAY=1 FACTOGENT_MAP_GEN_SEED=777` → `777`.
   - **D (resume):** pre-place `agent.zip` → no `--create` in recorded argv (play mode on).
   `FACTOGENT_FRESH_SAVE` stays unset (RCON-refuse path not exercised). Exit non-zero on any mismatch, `ok:`/`FAIL:` lines like `test_fresh_save_offline.sh`.
3. **Docs:** the four doc edits above (play-mode command in `player/README.md` launch step; script/ops references note random-seed-at-create + unchanged QA default).
4. **Verify:** run `test_fresh_save_offline.sh` (must still pass) + new `test_start_server_offline.sh` offline; live gates below; PR referencing #698.

## Done when

- [ ] `FACTOGENT_PLAY=1 factorio-api/scripts/start-server.sh` on a cold cache creates with a seed ≠ `284042001`, integer ≥2, logged to stderr; a second cold create gets a different seed.
- [ ] Default `start-server.sh` (cold) still creates with `284042001` and the existing log line — **QA regression gate** (also `FACTOGENT_FRESH_SAVE=1` cold create → `284042001`).
- [ ] `FACTOGENT_PLAY=1 FACTOGENT_MAP_GEN_SEED=777` → `777` (override wins, logged).
- [ ] Restart with an existing save → resume log line, no `--create`, world untouched (both modes).
- [ ] `test_fresh_save_offline.sh` still passes; new `test_start_server_offline.sh` passes all 4 cases offline (no Factorio binary).
- [ ] `player/README.md` launch step 1 uses the play-mode command; `factorio-api/README.md`, `docs/factorio-api.md`, `docs/operations.md` mention play mode; QA/compose/Cloud docs untouched.
- [ ] Offline CI green (unchanged suites); PR reviewed by a different agent; **agents do not merge**.
- [ ] Live gate (local, manual): stop Factorio → wipe → play-mode create → confirm logged random seed + consultant can join the world; then QA regression default create → `284042001`.

## Risks / open questions

- Modulo bias in `hex % 2147483646 + 2` is negligible for a game seed; collision across two creates is ~2⁻³¹ — acceptable, noted.
- Stub test relies on the existing `FACTOGENT_ROOT` / `FACTOGENT_CACHE` env seams; if those are ever removed the test fails loudly (acceptable coupling — it tests the real script, not a re-implementation).
- Issue #690 currently carries `active-plan` (its plan `690-qa-automation-steering.md` is signed off per #691). Per contract, `active-plan` moves to #698 when this plan lands; **PM: please clear it from #690** if that slice is no longer the sequenced one.
- Post-merge (PM): flip `decisions/play-session-random-seed.md` Status to shipped.
