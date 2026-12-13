# factorio-api

Game bridge for factogent: a small Lua mod (`factogent-api`) plus a stdlib Python RCON client. Consumed by the local Factorio MCP server (`factorio-mcp/`).

Full picture: [docs/factorio-api.md](../docs/factorio-api.md), [docs/operations.md](../docs/operations.md). Desktop join clients: install `factogent-api` from [Releases](https://github.com/s1rlon/factogent/releases) ([root README](../README.md#install-factogent-api-desktop)); not on the mod portal.

## Layout

- `mod/factogent-api/` — Factorio mod exposing `remote` interface `factogent`
  - `control.lua` — remote registration + lifecycle; requires domain modules
  - `util.lua`, `agent.lua` — shared helpers / mod-owned character
  - `observe.lua`, `inspect_terrain.lua`, `find_nearest.lua`, `place_preview.lua`, `place.lua`, `move.lua`, `mine.lua`, `craft.lua` — remote action bodies
  - `tick.lua` — path-finish + per-tick walk/mine drivers (`move.request_walk` for Factorio 2.1 `request_path`)
- `rcon_client.py` — Source-RCON client (`--ping`, `--state`, or raw commands)
- `api_docs.py` — offline Factorio API docs helper for QA (#745; logic in the `api_docs/` domain-module package): `lookup` / `search` / `defines` read the version-pinned `.cache/factorio-docs/` cache (fetched at setup by `scripts/start-server.sh` / `.cursor/install.sh`); `dump --name … --position x,y` prints one entity's raw runtime+prototype JSON over a verify-only RCON probe (readable attributes + side-effect-free getters only, pcall-wrapped). Stdlib only; **no docs-fetching network code** — the no-web QA constraint is structural. Tests: `test_api_docs.py` (offline, fixture cache)
- `map-gen-settings.dev.json` — `peaceful_mode: true` and default **`seed`: `1111111111`** (all-1s) for new saves via `scripts/start-server.sh` / compose (identical wipe+recreate maps; demos until combat #97). Coordinate-stable scripted tests pin the QA baseline **`284042001`** via `FACTOGENT_MAP_GEN_SEED` (#284). Play sessions override the seed at create: `FACTOGENT_PLAY=1` → random seed per fresh world (#698); explicit `FACTOGENT_MAP_GEN_SEED` still wins. Every successful create records the resolved seed to the `map-seed` sidecar for MCP `ping` (#703)
- `compose/` — Docker Compose stack for the LAN join-and-watch demo host ([README](compose/README.md); see [`docs/operations.md`](../docs/operations.md#join-and-watch-demos-capability-gates))
- `scripts/` — host/demo ops helpers: `start-server.sh` (play mode `FACTOGENT_PLAY=1` → random seed at create, #698; best-effort Factorio docs-cache fetch #745), `reset-qa-world.sh`, `fresh-save-lib.sh`, `test_fresh_save_offline.sh`, `test_start_server_offline.sh`, and `install-factogent-api-mod.ps1` + `.cmd` wrapper (Windows desktop one-shot installer for the latest mod release; the wrapper sidesteps the default execution-policy block)
- Runtime (gitignored): Factorio under `../.cache/factorio/`, RCON password in `../.cache/rcon.password`, version-pinned Lua API docs JSONs in `../.cache/factorio-docs/` (#745)

## Smoke

```bash
# from repo root, with headless server already running and mod installed
python3 factorio-api/rcon_client.py --ping
python3 factorio-api/rcon_client.py --state
```

Control style: programmatic factory tools; defense via automated turrets (see ai-memory decisions).
