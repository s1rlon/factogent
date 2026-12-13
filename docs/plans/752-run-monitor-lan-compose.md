# Plan: Co-located LAN Compose `run-monitor` service (true seed, honest remote fallback)

**GitHub issue:** #752
**After merge:** #741 @ 6a7cffb

## Goal

Run `run-monitor` **where the monitored Factorio instance lives** by adding a co-located `run-monitor` service inside `factorio-api/compose/docker-compose.yml` — zero LAN host-OS tool installs, sharing the stack's `run-data` bind mount (`FACTOGENT_SEED_FILE`) and `factogent-data` RCON password read-only — so the LAN dashboard shows the monitored world's **true seed** instead of a dev-box local-save sidecar. Keep the standing honest-unknown invariant for any dev-box remote fallback (direct-LAN `FACTOGENT_RCON_HOST` or `127.0.0.1` RCON forwarder), leave the local dev path unchanged, document graceful trace-panel degradation (`trace.available: false`), and cover all new wiring with offline tests and updated docs/`pm/skills/start-factorio-session/SKILL.md`.

## In scope

- **Co-located `run-monitor` Compose service (`factorio-api/compose/docker-compose.yml`, `factorio-api/compose/.env.example`):**
  - Service `run-monitor` in the **same** `factorio-api/compose/docker-compose.yml` using `python:3.12-slim` directly (no custom `Dockerfile` and no host-OS installs — every runtime import of `run-monitor/serve.py` is 100% Python stdlib).
  - Read-only bind mounts of the exact five runtime repo subdirectories (verified from `run-monitor/collector.py` and `factorio-mcp/mcp_rcon.py` — `world-state/` is not imported by `run-monitor`, and `.cache/` / `.secrets/` / `.git/` are never mounted):
    - `../../run-monitor:/app/run-monitor:ro`
    - `../../factorio-mcp:/app/factorio-mcp:ro`
    - `../../factorio-api:/app/factorio-api:ro`
    - `../../goal-stack:/app/goal-stack:ro`
    - `../../critic:/app/critic:ro`
  - Shared stack volumes (both read-only into `run-monitor`) + persistent history volume:
    - `factogent-data:/factorio/data:ro` (shares `/factorio/data/rcon.password`, mode 600, root-owned in both `factorio` and `python:3.12-slim` — no `chmod` weakening in `entrypoint.sh`).
    - `${RUN_DATA_DIR:-./run-data}:/factorio/run-data:ro` (shares the `map-seed` sidecar written by `entrypoint.sh` on `--create`).
    - Named volume `run-monitor-state:/run-monitor-state` for `--store /run-monitor-state/run-monitor-history.json` (preserves run history across restarts without writing into the repo checkout or `run-data`).
  - Environment & command:
    - `FACTOGENT_RCON_HOST=factorio`, `FACTOGENT_RCON_PORT=27015`, `FACTOGENT_RCON_PASSWORD_FILE=/factorio/data/rcon.password`, `FACTOGENT_SEED_FILE=/factorio/run-data/map-seed`, `PYTHONDONTWRITEBYTECODE=1`.
    - `depends_on: [factorio]`, `restart: unless-stopped`, `working_dir: /app`.
    - Command: `python3 /app/run-monitor/serve.py --host 0.0.0.0 --port 8765 --store /run-monitor-state/run-monitor-history.json` (full-ladder auto mode; browser Focus remains available).
  - **Dashboard exposure (default + override):**
    - Publish `"${RUN_MONITOR_BIND:-127.0.0.1}:${RUN_MONITOR_PORT:-8765}:8765/tcp"`.
    - Default `127.0.0.1` is safe by default (never accidentally exposes a port on `0.0.0.0` bypassing `ufw`) and works out of the box via SSH tunnel (`ssh -L 8765:127.0.0.1:8765 <demo-host>`). Operators who want direct LAN browsing set `RUN_MONITOR_BIND=<host-LAN-IP>` (matching `RCON_BIND`) in `.env` — documented in `.env.example` and `compose/README.md` (see **Risks / open questions** for consultant choice on default).
- **RCON password file env (`factorio-api/rcon_client.py`):**
  - Add `FACTOGENT_RCON_PASSWORD_FILE` support to `load_password(path: Path | None)` with explicit precedence:
    1. `FACTOGENT_RCON_PASSWORD` env (non-empty)
    2. `FACTOGENT_RCON_PASSWORD_FILE` env (stripped, non-empty)
    3. Explicit `path` argument (if provided)
    4. `default_password_path()` (`<repo>/.cache/rcon.password`)
  - Why file-env instead of shell-reading into `FACTOGENT_RCON_PASSWORD`: zero password exposure in `docker inspect` / container env, zero startup race on first `docker compose up` (if `factorio` has not written `rcon.password` yet, `load_password` raises `SystemExit` → `mcp_rcon.map_exception` maps to path-free `ERR_PASSWORD` → `run-monitor` reports `DISCONNECTED` and connects automatically on the next 3s poll), and automatic recovery if a volume wipe rotates the password.
- **Standing honest-unknown invariant for dev-box remote fallback (`factorio-mcp/mcp_actions.py`):**
  - Update `read_recorded_seed()` precedence so another machine's local `.cache/map-seed` is never reported for a remote world:
    1. If `FACTOGENT_SEED_FILE` is set (stripped, non-empty) → read that path (explicit caller contract always wins — including the co-located Compose service where `FACTOGENT_RCON_HOST=factorio` and `FACTOGENT_SEED_FILE=/factorio/run-data/map-seed`).
    2. Else if `FACTOGENT_DISABLE_LOCAL_SEED` is truthy (`1`, `true`, `yes`, case-insensitive) → return `None` (explicit suppression for the `127.0.0.1` RCON forwarder path where host-based detection cannot distinguish local Factorio from a loopback tunnel).
    3. Else if `FACTOGENT_RCON_HOST` is set and non-loopback (stripped, lowercased value not in `{"", "127.0.0.1", "localhost", "::1"}`) → return `None` (automatic honest-unknown suppression on direct-LAN fallback).
    4. Else → read `${FACTOGENT_CACHE:-<repo>/.cache}/map-seed` (local dev path 100% unchanged).
- **Offline tests (no Docker daemon, no live Factorio, no secrets):**
  - `factorio-api/test_rcon_client.py`: unit tests for `load_password()` precedence (`FACTOGENT_RCON_PASSWORD` > `FACTOGENT_RCON_PASSWORD_FILE` > `path` arg > default) and missing-file `SystemExit`.
  - `factorio-mcp/test_offline.py`: unit tests for `read_recorded_seed()` covering non-loopback `FACTOGENT_RCON_HOST` suppression, `FACTOGENT_DISABLE_LOCAL_SEED=1` suppression, explicit `FACTOGENT_SEED_FILE` override winning over both, and loopback/unset `FACTOGENT_RCON_HOST` remaining unchanged.
  - `run-monitor/test_run_monitor.py`: offline collector + `RunState` tests exercising `FACTOGENT_SEED_FILE` present/absent/malformed (`null`), non-loopback suppression, and no-secret/no-path pins (verifying `/api/snapshot` never leaks `FACTOGENT_RCON_PASSWORD_FILE` or `FACTOGENT_SEED_FILE` paths).
  - `factorio-api/compose/test_entrypoint_offline.sh` (existing cases A–D stay green) + lightweight offline static wiring test in `factorio-api/test_compose_wiring.py` (stdlib only, discovered by CI `unittest discover -s factorio-api`) verifying `docker-compose.yml` declares `run-monitor` with the expected `:ro` mounts, `FACTOGENT_RCON_HOST`, `FACTOGENT_RCON_PASSWORD_FILE`, `FACTOGENT_SEED_FILE`, and no hardcoded secrets or LAN IPs.
- **Docs & coordinator ops skill:**
  - `factorio-api/compose/README.md`: document the co-located `run-monitor` service, `RUN_MONITOR_BIND` / `RUN_MONITOR_PORT` (SSH tunnel default vs trusted-LAN publish), true seed from `RUN_DATA_DIR/map-seed`, wipe parity, and `trace.available: false` tradeoff.
  - `factorio-api/compose/.env.example`: document optional `RUN_MONITOR_BIND` and `RUN_MONITOR_PORT` (placeholder comments only, no real IPs/hostnames).
  - `run-monitor/README.md`: document co-located LAN Compose deployment, `trace.available: false` when `.cache/mcp-events.jsonl` is on the dev box, and remote-fallback honest-unknown seed behavior (`FACTOGENT_RCON_HOST` auto-suppression + `FACTOGENT_DISABLE_LOCAL_SEED=1`).
  - `docs/operations.md`: update the Compose stack paragraph to reflect co-located `run-monitor` reading `FACTOGENT_SEED_FILE` inside the stack.
  - `pm/skills/start-factorio-session/SKILL.md` (Mode B, §2b, §3): promote the co-located Compose `run-monitor` as the canonical LAN monitoring path; document `FACTOGENT_DISABLE_LOCAL_SEED=1` for dev-box forwarder fallback and automatic suppression on direct-LAN fallback; note `trace.available: false` on the LAN host (do not ship `.cache/mcp-events.jsonl` to the LAN host).
- **Expected PR size:** ~300–450 lines net across ~10 focused files (well under the 1000-line CI limit).

## Out of scope

- Shipping or syncing `.cache/mcp-events.jsonl` from the dev box to the LAN host (trace panel degrades gracefully via existing `trace.available: false`).
- Adding any remote RCON/Lua seed-read command (decision `ping-map-seed-launcher-recorded` stands).
- Installing Python, Factorio, or any helper packages on the LAN host OS (Compose-only invariant).
- Adding Factorio play-mode / random-seed support to `factorio-api/compose/entrypoint.sh` (guarded by `test_entrypoint_offline.sh` case D).
- Changes to `player/`, `qa/`, `skill-library/`, `factorio-api/mod/`, or `.github/workflows/ci.yml` (all new Python unittest files live in directories CI already discovers).

## Player skills

**N/A** — `run-monitor` is human-only ops/dashboard infrastructure; `player/` and `skill-library/` are unchanged (the coordinator-only `pm/skills/start-factorio-session/SKILL.md` ops runbook update is tracked in **In scope** above).

## Steps

1. **`factorio-api/rcon_client.py`:** Add `FACTOGENT_RCON_PASSWORD_FILE` support in `load_password()` with precedence `FACTOGENT_RCON_PASSWORD` > `FACTOGENT_RCON_PASSWORD_FILE` > `path` arg > `default_password_path()`. Add `factorio-api/test_rcon_client.py`.
2. **`factorio-mcp/mcp_actions.py`:** Update `read_recorded_seed()` to suppress the default local cache sidecar when `FACTOGENT_SEED_FILE` is unset and either `FACTOGENT_DISABLE_LOCAL_SEED` is truthy or `FACTOGENT_RCON_HOST` is non-loopback; keep loopback/unset behavior unchanged. Add unit tests in `factorio-mcp/test_offline.py`.
3. **`factorio-api/compose/docker-compose.yml` & `.env.example`:** Add the co-located `run-monitor` service (`python:3.12-slim`, `:ro` repo subdir + `factogent-data` + `RUN_DATA_DIR` mounts, `run-monitor-state` volume, `FACTOGENT_RCON_HOST=factorio`, `FACTOGENT_RCON_PASSWORD_FILE=/factorio/data/rcon.password`, `FACTOGENT_SEED_FILE=/factorio/run-data/map-seed`, `PYTHONDONTWRITEBYTECODE=1`, `${RUN_MONITOR_BIND:-127.0.0.1}:${RUN_MONITOR_PORT:-8765}:8765/tcp`).
4. **Offline tests:** Add `run-monitor/test_run_monitor.py` seed-wiring / remote-suppression / no-path-leak tests and `factorio-api/test_compose_wiring.py` static compose wiring test; verify `factorio-api/compose/test_entrypoint_offline.sh` stays green.
5. **Docs & ops skill:** Update `factorio-api/compose/README.md`, `run-monitor/README.md`, `docs/operations.md`, and `pm/skills/start-factorio-session/SKILL.md` (Mode B / §2b / §3).
6. **Live verification (local/LAN gate, post-implementation):** On `<demo-host>`, run `docker compose up -d` in `factorio-api/compose/`, open the dashboard (via SSH tunnel or configured `RUN_MONITOR_BIND`), and verify `/api/snapshot` shows `ACTIVE`, the LAN world's true `connection.seed` (`seed_source: "launcher-recorded"`), and graceful `trace.available: false`.

## Done when

- [ ] `factorio-api/compose/docker-compose.yml` starts `run-monitor` alongside `factorio` with zero LAN host-OS tool installs, sharing `run-data` (`FACTOGENT_SEED_FILE`) and `factogent-data` (`FACTOGENT_RCON_PASSWORD_FILE`) read-only.
- [ ] `factorio-api/rcon_client.py:load_password()` supports `FACTOGENT_RCON_PASSWORD_FILE` with documented precedence and zero password/path leaks in `run-monitor` snapshots or errors.
- [ ] `factorio-mcp/mcp_actions.py:read_recorded_seed()` suppresses the default local sidecar on non-loopback `FACTOGENT_RCON_HOST` and when `FACTOGENT_DISABLE_LOCAL_SEED=1`, honors explicit `FACTOGENT_SEED_FILE`, and leaves local dev (`127.0.0.1`/unset) unchanged.
- [ ] Offline CI green (`factorio-mcp`, `factorio-api`, `run-monitor`, `world-state`, `goal-stack`, `critic` suites) + `bash factorio-api/compose/test_entrypoint_offline.sh` green.
- [ ] `compose/README.md`, `compose/.env.example`, `run-monitor/README.md`, `docs/operations.md`, and `pm/skills/start-factorio-session/SKILL.md` §2b/§3 reflect co-located LAN monitoring, `trace.available: false`, and honest remote fallback.
- [ ] Live LAN gate (consultant / operator host): `docker compose up -d` serves the dashboard showing the LAN world's true seed, read-only.

## Risks / open questions

- **Consultant decision (Requirement 6 — dashboard bind default):** This plan recommends defaulting `RUN_MONITOR_BIND` to `127.0.0.1` (SSH tunnel works immediately; safe against Docker bypassing `ufw`; one-line `.env` override `RUN_MONITOR_BIND=<host-LAN-IP>` publishes on the trusted LAN). Alternative: default `RUN_MONITOR_BIND` to `${RCON_BIND}` so the read-only, secret-free dashboard is directly reachable at `http://<demo-host>:8765` on the trusted LAN with zero extra `.env` config. Confirm preferred default at plan signoff / before implementation.
- **First-boot startup race:** `depends_on: [factorio]` starts `run-monitor` as soon as the `factorio` container starts, before `entrypoint.sh` finishes creating `rcon.password` and `map-seed`. Mitigated structurally: `load_password()` and `read_recorded_seed()` are called per poll (every 3s), so `run-monitor` cleanly reports `DISCONNECTED` / `seed: null` for a few seconds and self-heals on the next poll with no restart needed.
- **Container UID alignment for mode-600 `rcon.password`:** Both `factorio-api/compose/Dockerfile` and `python:3.12-slim` run as UID 0, so `run-monitor` can read `/factorio/data/rcon.password` over the `:ro` volume mount without loosening `chmod 600`. If a future slice drops `factorio` to a non-root UID, `run-monitor` will need the same UID/GID.
- **Queue / label bookkeeping:** `#66` holds `active-plan`; `#752` carries `parallel` per `docs/workflow.md` so it does not steal the `active-plan` slot.
