# Operations

Paths below are relative to the repo root. Do not put personal home directories or account names into docs or commits.

## Factorio install (dev)

1. Download the **Linux x64 headless** build from factorio.com (operator provides the tarball).
2. Place it under `.cache/` (gitignored) and extract so the binary is:

   `.cache/factorio/bin/x64/factorio`

3. Current verified build: **2.1.25** headless with official expansion data.

## Dev server

```bash
factorio-api/scripts/start-server.sh
```

Creates (as needed):

- `.cache/rcon.password` — random secret, mode `600`
- `.cache/server-settings.json` — private, no public listing, no user verification
- `.cache/saves/agent.zip` — agent save with `factogent-api` loaded

Listens on **localhost only**:

- Game UDP `127.0.0.1:34197`
- RCON TCP `127.0.0.1:27015`

Use `--rcon-bind` alone (not together with `--rcon-port`). RCON password appears on the process argv; rotate `.cache/rcon.password` if it leaks into logs.

## Smoke test

With the server running:

```bash
python3 factorio-api/rcon_client.py --ping
python3 factorio-api/rcon_client.py --state
```

Optional env overrides: `FACTOGENT_RCON_HOST`, `FACTOGENT_RCON_PORT`, `FACTOGENT_RCON_PASSWORD`, `FACTOGENT_LOG_LEVEL` (`DEBUG`/`INFO`/…).

Debug client traffic:

```bash
python3 factorio-api/rcon_client.py -vv --state
```

Mod-side lines contain `[factogent-api]` in `.cache/factorio-server.log` (and Factorio’s own log under `.cache/factorio/`).
