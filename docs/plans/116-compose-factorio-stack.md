# Plan: Docker Compose Factorio stack for LAN join-and-watch demos

**GitHub issue:** [#116](https://github.com/s1rlon/factogent/issues/116)
**After merge:** [#117](https://github.com/s1rlon/factogent/pull/117) @ `62d90cc` (this plan + [#118](https://github.com/s1rlon/factogent/pull/118) LAN demo-host ops docs on `main`; mod `factogent-api` **0.3.3+**). **Unblocks** the already-shipped join-and-watch move+mine demo [#93](https://github.com/s1rlon/factogent/issues/93) / [#98](https://github.com/s1rlon/factogent/pull/98) (`factorio-mcp/demo_join_watch_move_mine.py`).

**Plan amend:** 2026-12-09 — addresses auditor **REQUEST CHANGES** [#125](https://github.com/s1rlon/factogent/issues/125): RCON bind model under Docker bridge [#121](https://github.com/s1rlon/factogent/issues/121) (dup [#120](https://github.com/s1rlon/factogent/issues/120)), client join prerequisites [#122](https://github.com/s1rlon/factogent/issues/122), touch-list nits [#123](https://github.com/s1rlon/factogent/issues/123). Re-audit required before implementation.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Let implementors ship a committed **Docker Compose** stack that runs **headless Factorio** (with the official expansion mods + `factogent-api`) on the dedicated **LAN Linux demo host**, so the consultant can Direct-connect their desktop client and watch the visible AI character while the no-LLM `factorio-mcp/demo_join_watch_move_mine.py` drives it over RCON. "Done" means a reviewable feature PR exists that brings the stack up with **Docker Compose only** (no Factorio/mods/Python/tools on the host OS), the game UDP port is joinable on the trusted LAN (after documented desktop client prep), RCON is published **only** on a required trusted-LAN host IP (never public, never Cloud), the save is peaceful with `max_players ≥ 2` / `visibility.public: false` / `auto_pause: false`, and `docs/operations.md` tells an operator how to deploy, join, and run the demo — all with the concrete hostname kept **out of git**. **This plan PR is docs-only; agents do not merge.**

## Context on `main` (`62d90cc`)

| Piece | Today | This slice uses it |
|---|---|---|
| `factorio-api/scripts/start-server.sh` | LXC/dev smoke: `--mod-directory`, `--map-gen-settings` at `--create`, `auto_pause: false`, RCON `127.0.0.1` only, gen password → `.cache/rcon.password` (mode 600) | **Pattern source** for the Compose entrypoint; **not** the demo host |
| `factorio-api/map-gen-settings.dev.json` | `{ "peaceful_mode": true }` (biters present, peaceful until [#97](https://github.com/s1rlon/factogent/issues/97)) | Bind-mounted; used at save `--create` |
| `factorio-api/mod/` | `mod-list.json` (base + elevated-rails + quality + recycler + space-age + `factogent-api`) and the `factogent-api` mod (`info.json` 0.3.3; **not on the mod portal**) | Bind-mounted read-only as the container mod dir; also the source the consultant copies to the desktop client |
| `.cursor/install.sh` | Downloads **public** headless **2.1.25** tarball from `factorio.com/get-download/<ver>/headless/linux64` (no account; includes expansion data); never commits the binary | **License/obtain contract** reused by the Compose image build |
| `factorio-mcp/demo_join_watch_move_mine.py` | No-LLM move+mine over MCP stdio; barren-map fallback | The consumer this stack unblocks |
| `rcon_client.load_password` / `mcp_rcon.host_port` | `FACTOGENT_RCON_PASSWORD` env wins over `.cache/rcon.password`; `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT` env overrides | How the operator machine reaches the host's RCON |
| ops docs | [`docs/operations.md`](../operations.md#join-and-watch-demos-capability-gates) already states "Where demos run", the join recipe, and the Compose prerequisite (not yet shipped) — landed in [#118](https://github.com/s1rlon/factogent/pull/118). The "Player harness → Factorio MCP server" bullet still says the password comes from `.cache/rcon.password` only | Feature PR replaces the "not shipped yet" caveat with the concrete stack, adds client prep, and fixes the password-source bullet |
| root `.gitignore` | No `.env` entry | Feature PR adds `factorio-api/compose/.env` (holds the host LAN IP) |

Durable *why* for the host choice already lives in ai-memory `decisions/remote-factorio-host.md` and `decisions/auto-pause-by-host.md` (local harness). The concrete hostname lives **only** in ai-memory / consultant ops, never in git. This slice implements that decision; its only new durable choice is the Compose **RCON bind model** (staged under **Durable why** below for PM backport). Use `<demo-host>` placeholders everywhere in git.

## In scope (feature PR, after SIGNOFF)

- **New Compose stack under `factorio-api/compose/`** (keep it with the server bits; no repo-root dump, per module-shape):
  - `docker-compose.yml` — one `factorio` service (headless) on Compose's **default bridge network** (no `network_mode: host`, no extra networks), host-side published ports per **Network / RCON bind model** below, named volume for the save/config, bind-mounts for mods + map-gen, `stop_grace_period: 30s` so the shutdown save can finish.
  - `Dockerfile` — build-time download of the **pinned public headless** build (reuse the `.cursor/install.sh` URL `https://factorio.com/get-download/${FACTORIO_VERSION}/headless/linux64`, default `FACTORIO_VERSION=2.1.25`), extracted to the image. **Never** `COPY`/commit the binary; built locally on the demo host. (Acceptable alternative the implementor may pick instead: the community `factoriotools/factorio` image **pinned to `2.1.25`**; the Dockerfile route is preferred for exact expansion-data parity with `.cache/factorio` and no third-party-image trust.)
  - `entrypoint.sh` — idempotent, mirrors `start-server.sh`: generate RCON password into the config volume (`chmod 600`) if absent; create the peaceful save with `--mod-directory` + `--map-gen-settings map-gen-settings.dev.json` + `factogent-api` if absent; write `server-settings.json` (from a committed template, password injected at runtime, **not** into git) if absent; then `exec` Factorio (so it is **PID 1** and receives `docker compose down`'s SIGTERM, which triggers the save-on-shutdown) with `--start-server`, `--bind 0.0.0.0 --port 34197` (game, container-internal; separate flags as in `start-server.sh`), `--rcon-bind 0.0.0.0:27015` (RCON, container-internal — **never** the host LAN IP, which does not exist inside the container), `--rcon-password` from the volume file, `--console-log`. Container-internal ports are fixed; only the host side is configurable.
  - `server-settings.template.json` — `max_players: 2` (≥ 2), `visibility: { public: false, lan: true }`, `require_user_verification: false`, `auto_pause: false`, `auto_pause_when_players_connect: false`, `allow_commands: "admins-only"`. **No `game_password`/token/username committed** (empty or env-substituted).
  - `.env.example` — `FACTORIO_VERSION=2.1.25`, `GAME_PORT=34197`, `RCON_PORT=27015`, `GAME_BIND=0.0.0.0` (or the LAN IP), `RCON_BIND=<host-LAN-IP>` (placeholder; **never** `0.0.0.0`). **No `AUTO_PAUSE` variable** — `auto_pause: false` is fixed in the template for this host (`decisions/auto-pause-by-host.md`); a toggle is out of scope. **No hostname, no password, no PII.** Real `.env` is gitignored by a new root `.gitignore` line `factorio-api/compose/.env`.
  - `README.md` (in `factorio-api/compose/`) — SSH-to-host deploy, copy `.env.example` → `.env` and set `RCON_BIND`, `docker compose up -d`, where volumes live, how to read the generated RCON password off the host, how to stop (`docker compose down`; map saves on shutdown because Factorio is PID 1). Must also state: (a) the trust boundary is the `RCON_BIND` host IP — Docker-published ports **bypass `ufw`/host INPUT firewall rules**, so a firewall is not a substitute; (b) the read-only mod mount logs a non-fatal `Error ModManager.cpp:162: writeModlist threw an exception: Permission denied` at create and shutdown — expected, not a failure; (c) **client prep** (see below), or a pointer to the operations.md Join recipe that carries it. All examples use `<demo-host>`.
- **Root `.gitignore`:** add `factorio-api/compose/.env`.
- **Volumes / mounts (how mod/save/password are provided):**
  - **Mods:** bind-mount repo `../mod` → container mod dir, **read-only**. DLC mods ship inside the headless build; `mod-list.json` enables them; `factogent-api` comes from the bind-mount.
  - **Map-gen:** bind-mount `../map-gen-settings.dev.json` (peaceful) read-only; used only at save `--create`.
  - **Save + config + password:** a **named volume** (e.g. `factogent-data`) holding `saves/agent.zip` (disposable, peaceful, `factogent-api` loaded), the rendered `server-settings.json`, and `rcon.password` (mode 600). Not committed; large/secret/disposable. Document how to wipe it to re-create a fresh peaceful save after a map-gen change (same "delete save to refresh" rule as dev).
- **Network / RCON bind model (one model: Docker bridge + host-side publish restriction):**
  - Inside the container Factorio binds `0.0.0.0` on fixed ports (game `34197/udp`, RCON `27015/tcp`). Binding the host LAN IP inside a bridge container is **fatal** (verified on headless 2.1.25: `Can't bind socket: Cannot assign requested address`, exit 1).
  - The **host side** is restricted in `docker-compose.yml`:

    ```yaml
    ports:
      - "${GAME_BIND:-0.0.0.0}:${GAME_PORT:-34197}:34197/udp"
      - "${RCON_BIND:?set RCON_BIND to the host LAN IP}:${RCON_PORT:-27015}:27015/tcp"
    ```

    `RCON_BIND` is **required** (`:?`): unset fails `docker compose up` fast instead of falling back to all interfaces. Operators set it to the host's trusted-LAN IP; `0.0.0.0` is documented as forbidden (Compose cannot enforce the value, so README + reviewer grep carry it).
  - **Docker-published ports bypass `ufw` / host INPUT rules** (Docker inserts its own DNAT/forward rules), so the published bind IP **is** the RCON trust boundary. Never Cloud, never public internet.
  - `network_mode: host` is **not** used (rejected: couples container ports to host namespace; bridge + `RCON_BIND` is enough). No internal-only Compose network is shipped: a future on-host sidecar could reach `factorio:27015` over the default bridge without publishing, but no sidecar is in this slice.
- **How the demo script reaches RCON:** from a machine on the trusted LAN (operator laptop) that can reach `RCON_BIND:RCON_PORT`, the operator runs `python3 factorio-mcp/demo_join_watch_move_mine.py` with `FACTOGENT_RCON_HOST=<demo-host>`, `FACTOGENT_RCON_PORT=<published RCON port>`, and `FACTOGENT_RCON_PASSWORD=<LAN-private secret read from the host>` (env wins over `.cache/rcon.password`; confirmed in `rcon_client.load_password`). Password is fetched out-of-band (SSH) and **never** committed, printed to demo stdout, or put in docs.
- **Client prep (consultant desktop) — required for the join Done-when:**
  - `factogent-api` is **not on the mod portal** (`mods.factorio.com/api/mods/factogent-api` → 404), so "sync mods with server" cannot fetch it. Copy `factorio-api/mod/factogent-api` (version = its `info.json`, today **0.3.3**) into the desktop's Factorio `mods/` folder by hand. Re-copy whenever the mod version bumps.
  - Desktop Factorio version must **equal** `FACTORIO_VERSION` in `.env` (default **2.1.25**). An auto-updated desktop is refused; either pin the desktop (Steam beta branch / standalone version) or bump `FACTORIO_VERSION` in `.env` and rebuild the image (then the server and `.cursor/install.sh` default differ — note it for the PM).
  - **Space Age** DLC owned and enabled on the desktop, with `elevated-rails`, `quality`, `recycler`, `space-age` enabled (same set as `mod-list.json`).
- **Docs touch-list, honest:**
  - `docs/operations.md` **Where demos run** / **Join recipe:** the Compose prerequisite is now **shipped** — replace "not shipped yet / do not treat LXC as a substitute" with a concrete pointer to `factorio-api/compose/`, the required `RCON_BIND`, and the `FACTOGENT_RCON_HOST`/`FACTOGENT_RCON_PORT`/`FACTOGENT_RCON_PASSWORD` demo-run env. Add a **client prep** step (the three bullets above) before the current Direct-connect step 3. Keep `<demo-host>` placeholders; keep the LXC `start-server.sh` path labeled **smoke only, not the demo host**.
  - `docs/operations.md` **Player harness → Factorio MCP server** bullet: say `FACTOGENT_RCON_PASSWORD` env wins over `.cache/rcon.password` (matches `rcon_client.load_password`; it is the Compose demo path).
  - Cross-link from `docs/architecture.md` (Join-and-watch gates bullet) if the path changes; a one-line pointer in `factorio-api/compose/README.md` back to `operations.md` is enough. No `docs/roadmap.md` churn.
- **Why one reviewable PR:** a handful of small committed config files (compose YAML + Dockerfile + entrypoint + settings template + `.env.example` + a compose README) plus one `.gitignore` line and targeted edits to `docs/operations.md`. No application code, no new MCP tool, no mod change. Expected **≪ 250 lines net**.

## Out of scope

- Any Factorio/mod/MCP behavior change, new MCP tool, or mod version bump.
- Combat / non-peaceful worlds and a shoot demo gate — [#97](https://github.com/s1rlon/factogent/issues/97) and later Issues.
- Running the player/OpenCode LLM harness on the host — [#50](https://github.com/s1rlon/factogent/issues/50).
- Cloud changes: Cursor Cloud stays headless-e2e only; Factorio MCP is never a Cloud tool; RCON never leaves the LAN ([`docs/cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e)).
- Redistributing or committing the Factorio binary, DLC data, or any save — the image downloads the public headless build at build time; saves live in a volume.
- Putting the concrete LAN hostname, RCON password, or any secret anywhere in git.
- Multi-host orchestration, TLS/VPN, reverse proxies, CI that boots the stack, or auto-deploy — manual SSH `docker compose up` is enough for this gate.
- Replacing `factorio-api/scripts/start-server.sh` (stays the LXC/dev smoke path).
- `network_mode: host`, an internal-only Compose network, or an on-host RCON sidecar service.
- An `AUTO_PAUSE` env toggle (fixed `false` for this host).
- Publishing `factogent-api` to the mod portal or automating client mod install.

## Steps

1. Branch from `main` **only** after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `factorio-api/compose/` (`docker-compose.yml`, `Dockerfile`, `entrypoint.sh`, `server-settings.template.json`, `.env.example`, `README.md`) per In scope; mirror the `start-server.sh` create/settings/password logic; entrypoint ends with `exec` Factorio. Add `factorio-api/compose/.env` to root `.gitignore`.
3. Wire volumes: bind-mount `../mod` (ro) + `../map-gen-settings.dev.json` (ro); named volume for save/config/password.
4. Wire the bridge bind model: container binds `0.0.0.0` on fixed `34197/udp` + `27015/tcp`; host publish uses `GAME_BIND`/`GAME_PORT` and **required** `RCON_BIND:?`/`RCON_PORT`. Template fixes `auto_pause: false`, `max_players: 2`, `visibility.public: false`.
5. Update `docs/operations.md` (Join recipe with client prep + `RCON_BIND` + demo-run env; MCP-server password-source bullet) and a one-line `architecture.md` cross-link if needed; `<demo-host>` placeholders; keep LXC labeled smoke-only.
6. **Smoke (conditional):** if the LXC/dev box already has Docker, build/start there (`RCON_BIND=127.0.0.1`) and run `python3 factorio-api/rcon_client.py --ping`/`--state` against the published RCON; also confirm `docker compose up` with `RCON_BIND` unset fails fast and `docker compose down` logs the shutdown save — build validation only, **not** consultant join-and-watch (game port not joinable from the dev env). If Docker is unavailable in the coding env, skip that local smoke; the first real verification is on the LAN demo host. Join-and-watch sign-off remains the consultant Direct-connecting on that host.
7. Open a small `feat:` PR referencing #116. Different-agent review; consultant merges. Do not merge; do not self-signoff.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before any Compose/code work.
- [ ] `docker compose up` on the LAN host brings up headless Factorio with **no Factorio/mods/Python/tools installed on the host OS** (Compose owns the image + volumes).
- [ ] Image obtains the headless build legitimately (build-time download of the pinned **public** headless tarball, same URL/version contract as `.cursor/install.sh`, or `factoriotools/factorio` pinned to `2.1.25`); the binary is **never** committed or redistributed.
- [ ] Save is peaceful (`map-gen-settings.dev.json`) with `factogent-api` + the four expansion mods loaded; `max_players ≥ 2`; `visibility.public: false`; `auto_pause: false`.
- [ ] Bridge bind model as specified: Factorio binds `0.0.0.0` on fixed container ports; `docker-compose.yml` publishes RCON as `${RCON_BIND:?…}:${RCON_PORT}:27015/tcp` (unset `RCON_BIND` fails `up`); no `network_mode: host`, no internal-only network.
- [ ] Entrypoint `exec`s Factorio (PID 1); `docker compose down` saves the map (shutdown save visible in the log).
- [ ] After the documented client prep (manual `factogent-api` copy matching `info.json`, desktop version == `FACTORIO_VERSION`, Space Age + expansion mods enabled), the game UDP port is joinable from a trusted-LAN desktop (consultant Direct-connect sees the visible mod-managed AI character; tools never drive the human's character).
- [ ] RCON is reachable **only** on the trusted LAN — published on the `RCON_BIND` LAN IP, not `0.0.0.0`, not Cloud; README states Docker-published ports bypass `ufw`; password stays in a volume file / env, never in git, docs, or demo stdout.
- [ ] Root `.gitignore` ignores `factorio-api/compose/.env`; `.env.example` has no `AUTO_PAUSE`, no hostname, no secret.
- [ ] Compose README notes the expected non-fatal `writeModlist … Permission denied` log line from the read-only mod mount.
- [ ] From an LAN machine, `FACTOGENT_RCON_HOST=<demo-host> FACTOGENT_RCON_PASSWORD=… python3 factorio-mcp/demo_join_watch_move_mine.py` reaches RCON and runs the move+mine (or barren `move` + explicit mine-failure) loop.
- [ ] `docs/operations.md` describes deploy + **client prep** + join + demo-run with `<demo-host>` placeholders; the Factorio MCP server bullet names `FACTOGENT_RCON_PASSWORD` env (wins over `.cache/rcon.password`); LXC `start-server.sh` stays labeled smoke-only; **no concrete hostname / secret in git**.
- [ ] Feature PR ≪ 500 lines net (target ≪ 250); conventional commits; no mod/MCP behavior change; agents do not merge.

## Durable why (staged for PM backport)

- **Decision:** The LAN demo-host Compose stack uses Docker's default **bridge** network. Factorio binds `0.0.0.0` on fixed container ports; the RCON trust boundary is the **host-side publish IP**, a **required** `RCON_BIND` set to the host's trusted-LAN IP. No `network_mode: host`, no internal-only network.
- **Why:** Binding the host LAN IP inside a bridge container is fatal on headless 2.1.25 (audit [#121](https://github.com/s1rlon/factogent/issues/121)); an internal-only network is unreachable from the operator laptop that runs the demo; bridge keeps container ports isolated from the host namespace while `ports:` host-IP binding still scopes exposure. Requiring `RCON_BIND` (`:?`) turns a missing value into a startup error instead of an all-interfaces publish.
- **Consequences:** Docker-published ports bypass `ufw`, so the operator's `RCON_BIND` value is the only RCON exposure control and README/reviewers must police it. A future on-host sidecar (e.g. running the player) can reach `factorio:27015` on the bridge without publishing. Desktop clients need manual `factogent-api` install + exact version match until the mod is distributed another way.

## Risks / open questions

- **Expansion data in the headless build:** verify the pinned `2.1.25` headless tarball still carries base + elevated-rails/quality/recycler/space-age data (operations.md records it does). If a future version splits DLC data, note it for the consultant rather than inventing a redistribution path.
- **RCON exposure surface:** the biggest footgun — publishing RCON on host `0.0.0.0`. The container-internal `0.0.0.0` bind is intended; the host-side `RCON_BIND` is the boundary and is required. Docker-published ports bypass `ufw`, so a host firewall does not save a wrong `RCON_BIND`. Reviewer greps the diff for a non-placeholder `RCON_BIND` and for `0.0.0.0` on the RCON publish line. Never Cloud.
- **Client/server version drift:** a desktop auto-update past `FACTORIO_VERSION`, or a `factogent-api` bump without re-copying the mod to the desktop, breaks join. Client prep is documented; bumping either version means repeating it.
- **Password handoff to the operator machine:** the demo runs off-host, so the LAN-private password must travel out-of-band (SSH read of the volume file). Document this without ever printing/committing the value.
- **Shutdown save timing:** Compose's default 10 s stop grace may cut a slow save; `stop_grace_period: 30s` covers the small demo map.
- **Save re-create on map-gen change:** entrypoint must not silently reuse a stale non-peaceful `agent.zip`; document wiping the data volume (same rule as the dev `.cache/saves/agent.zip`).
- **auto_pause + zero players:** keep `false` so the sim ticks for unattended agent work (aligns with `decisions/auto-pause-by-host.md`); a human-gated `true` mode is not required here.
- **`factoriotools/factorio` vs own Dockerfile:** if the implementor picks the community image, pin the exact tag and confirm its mod-dir/save/rcon conventions match the bind-mounts above; otherwise prefer the download-at-build Dockerfile.
- **Hostname leakage:** reviewer/auditor should grep the diff for the real LAN hostname and any secret before merge — the plan, compose comments, `.env.example`, and ops edits must use `<demo-host>` only.
- **Issue Status / label:** `active-plan` is on #116 only. Planner tokens may be read-only on Issue Status — if the GraphQL Status write fails, the **PM/consultant** sets Status `Todo`.
