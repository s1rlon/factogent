# Compose stack — LAN join-and-watch Factorio

Headless Factorio + `factogent-api` for the dedicated **LAN Linux** demo host. **Docker Compose only** — no Factorio, mods, Python, or other packages on the host OS.

Full join recipe (client prep, Direct-connect, demo script): [`docs/operations.md`](../../docs/operations.md#join-and-watch-demos-capability-gates). Use `<demo-host>` placeholders; the concrete hostname stays out of git.

## Deploy

On `<demo-host>`, from a checkout of this repo:

```bash
cd factorio-api/compose
cp .env.example .env
# Edit .env: set RCON_BIND to this host's trusted-LAN IP (never 0.0.0.0).
docker compose up -d --build
```

Run **every** `docker compose` command (`up`, `down`, `logs`, `ps`, …) from this directory so `.env` is loaded. `RCON_BIND` is required (`:?`); unset or empty fails fast.

### Volumes

| Mount | Purpose |
|---|---|
| Named volume `factogent-data` → `/factorio/data` | `saves/agent.zip`, rendered `server-settings.json`, `rcon.password` (mode 600), console log |
| Host `${RUN_DATA_DIR:-./run-data}` → `/factorio/run-data` (bind mount; optional `.env` knob — see `.env.example`) | `map-seed` sidecar the entrypoint writes at save create — **host-readable by design** so an MCP on the docker host reports it via `FACTOGENT_SEED_FILE` (#703). Survives `docker volume rm` — wipe parity below |
| `../mod` → `/factorio/mods` (read-only) | `mod-list.json` + `factogent-api`; DLC mods come from the headless image |
| `../map-gen-settings.dev.json` (read-only) | Peaceful map-gen + default **`seed` `1111111111`** (all-1s; coordinate-stable QA runs pin baseline `284042001` via `FACTOGENT_MAP_GEN_SEED`); used only when creating the save |

Image build downloads the **public** headless tarball for `FACTORIO_VERSION` (default `2.1.25`, same URL as `.cursor/install.sh`). The binary is never committed.

### RCON password (out-of-band)

```bash
docker compose exec factorio cat /factorio/data/rcon.password
```

Copy the value to the operator machine via SSH (or similar). Never commit it, put it in docs, or print it from the demo script. Prefer `FACTOGENT_RCON_PASSWORD` on the demo run (env wins over `.cache/rcon.password`).

### Stop

```bash
docker compose down
```

The entrypoint `exec`s Factorio as PID 1; Compose sends SIGTERM and waits up to `stop_grace_period: 30s` so the map can save on shutdown.

### Fresh peaceful save / QA known map

Map-gen changes apply only at save create. For a clean peaceful map (or when QA/demo needs a known baseline, [#284](https://github.com/s1rlon/factogent/issues/284)), wipe the data volume and recreate — **after** `docker compose down` so Factorio is not live:

```bash
docker compose down
docker volume rm compose_factogent-data   # name may be prefixed by the project directory
docker compose up -d --build
```

**Seed sidecar wipe parity (#703):** the bind-mounted run-data dir **survives** `docker volume rm` — a full world wipe also removes `${RUN_DATA_DIR}` (at minimum `map-seed`) so `ping` returns to `seed: null` until the next create. A subsequent `up` recreates the save and rewrites the sidecar (self-heals), but until then ping would report the stale seed.

Alternatively, with the stack stopped, delete only `saves/agent.zip` (and `_autosave*.zip`) inside the volume and `up` again so create-if-absent runs. Destructive for demo hosts — prefer volume wipe when the whole data dir can go. **MCP-forwarder path:** prefer the save-only wipe — a full volume wipe rotates `rcon.password` and silently breaks MCP auth until re-sync (ai-memory `procedures/lan-compose-fresh-save-wipe.md`; [`pm/skills/start-factorio-session/SKILL.md`](../../pm/skills/start-factorio-session/SKILL.md) §2b). Local/Cloud headless QA uses `factorio-api/scripts/reset-qa-world.sh` / `FACTOGENT_FRESH_SAVE=1` instead of Compose `down -v`.

## Trust boundary (RCON)

- Inside the container Factorio binds `0.0.0.0:34197/udp` and `0.0.0.0:27015/tcp` (bridge network; binding the host LAN IP inside the container is fatal).
- Host publish for RCON is `${RCON_BIND}:${RCON_PORT}:27015/tcp`. **`RCON_BIND` must be the host’s trusted-LAN IP — never `0.0.0.0`.**
- **Docker-published ports bypass `ufw` / host INPUT rules.** A firewall is not a substitute for a correct `RCON_BIND`. Never publish RCON to Cloud or the public internet.

## Expected log noise

The read-only mod mount may log a non-fatal:

`Error ModManager.cpp:162: writeModlist threw an exception: Permission denied`

at save create and shutdown. That is expected; it is not a failure.

## AI actor (orphan character — headless-safe)

MCP/mod writes drive a **mod-owned orphan `character`** (product name **Clanker**). No second Factorio client is required ([#341](https://github.com/s1rlon/factogent/issues/341)). Optional map marker is a force chart tag text **`Clanker`**. Server template `max_players` is **2** (observer + spare); existing volume settings are not auto-rewritten.

[`../scripts/start-clanker-client.sh`](../scripts/start-clanker-client.sh) is **optional curiosity only** — tools ignore a connected player named Clanker and never delete the orphan when one joins.

## Observer client prep (consultant desktop)

Before Direct-connect as the **human watcher** (see [operations.md](../../docs/operations.md#join-and-watch-demos-capability-gates) and root [README](../../README.md#install-factogent-api-desktop)):

1. **Primary:** download `factogent-api_*.zip` from [Releases](https://github.com/s1rlon/factogent/releases) and drop the inner folder into desktop Factorio `mods/` (**not** on the mod portal). Match the version the Compose host is running.
2. **Fallback:** copy `factorio-api/mod/factogent-api` from a checkout into `mods/` (server still uses this tree via the Compose bind-mount).
3. Desktop Factorio version must equal `FACTORIO_VERSION` in `.env` (default **2.1.25**).
4. Own **Space Age**; enable `elevated-rails`, `quality`, `recycler`, `space-age` (same set as `mod-list.json`).
5. Join with your own username — tools never hijack the observer; the AI body is visible in-world and may show a **Clanker** chart tag on the map.

## Demo run (operator LAN machine)

```bash
FACTOGENT_RCON_HOST=<demo-host> \
FACTOGENT_RCON_PORT=27015 \
FACTOGENT_RCON_PASSWORD=<LAN-private secret from host> \
python3 factorio-mcp/demo_join_watch_move_mine.py
```

Include `FACTOGENT_RCON_PORT` whenever the published port is not `27015`.

## Not this stack

`factorio-api/scripts/start-server.sh` remains the **LXC/dev smoke** path (localhost RCON). It is **not** the join-and-watch demo host.
