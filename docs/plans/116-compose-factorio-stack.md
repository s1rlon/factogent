# Plan: Docker Compose Factorio stack for LAN join-and-watch demos

**GitHub issue:** [#116](https://github.com/s1rlon/factogent/issues/116)
**After merge:** [#111](https://github.com/s1rlon/factogent/pull/111) @ `e9548ce` (plan [#106](https://github.com/s1rlon/factogent/issues/106) on `main`; mod `factogent-api` **0.3.3+**). **Unblocks** the already-shipped join-and-watch move+mine demo [#93](https://github.com/s1rlon/factogent/issues/93) / [#98](https://github.com/s1rlon/factogent/pull/98) (`factorio-mcp/demo_join_watch_move_mine.py`).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Let implementors ship a committed **Docker Compose** stack that runs **headless Factorio** (with the official expansion mods + `factogent-api`) on the dedicated **LAN Linux demo host**, so the consultant can Direct-connect their desktop client and watch the visible AI character while the no-LLM `factorio-mcp/demo_join_watch_move_mine.py` drives it over RCON. "Done" means a reviewable feature PR exists that brings the stack up with **Docker Compose only** (no Factorio/mods/Python/tools on the host OS), the game UDP port is joinable on the trusted LAN, RCON is reachable **only** on the trusted LAN (never public, never Cloud), the save is peaceful with `max_players ≥ 2` / `visibility.public: false` / `auto_pause: false`, and `docs/operations.md` tells an operator how to deploy, join, and run the demo — all with the concrete hostname kept **out of git**. **This plan PR is docs-only; agents do not merge.**

## Context on `main` (`e9548ce`)

| Piece | Today | This slice uses it |
|---|---|---|
| `factorio-api/scripts/start-server.sh` | LXC/dev smoke: `--mod-directory`, `--map-gen-settings` at `--create`, `auto_pause: false`, RCON `127.0.0.1` only, gen password → `.cache/rcon.password` (mode 600) | **Pattern source** for the Compose entrypoint; **not** the demo host |
| `factorio-api/map-gen-settings.dev.json` | `{ "peaceful_mode": true }` (biters present, peaceful until [#97](https://github.com/s1rlon/factogent/issues/97)) | Bind-mounted; used at save `--create` |
| `factorio-api/mod/` | `mod-list.json` (base + elevated-rails + quality + recycler + space-age + `factogent-api`) and the `factogent-api` mod | Bind-mounted read-only as the container mod dir |
| `.cursor/install.sh` | Downloads **public** headless **2.1.25** tarball from `factorio.com/get-download/<ver>/headless/linux64` (no account; includes expansion data); never commits the binary | **License/obtain contract** reused by the Compose image build |
| `factorio-mcp/demo_join_watch_move_mine.py` | No-LLM move+mine over MCP stdio; barren-map fallback | The consumer this stack unblocks |
| `rcon_client.load_password` / `mcp_rcon.host_port` | `FACTOGENT_RCON_PASSWORD` env wins over `.cache/rcon.password`; `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT` env overrides | How the operator machine reaches the host's RCON |
| ops docs | [`docs/operations.md`](../operations.md#join-and-watch-demos-capability-gates) already states "Where demos run", the join recipe, and the Compose prerequisite (not yet shipped) | Feature PR replaces the "not shipped yet" caveat with the concrete stack |

Durable *why* for the host choice already lives in ai-memory `decisions/remote-factorio-host.md` and `decisions/auto-pause-by-host.md` (local harness). The concrete hostname lives **only** in ai-memory / consultant ops, never in git — this slice introduces **no new** architectural decision, it implements that one. Use `<demo-host>` placeholders everywhere in git.

## In scope (feature PR, after SIGNOFF)

- **New Compose stack under `factorio-api/compose/`** (keep it with the server bits; no repo-root dump, per module-shape):
  - `docker-compose.yml` — one `factorio` service (headless), published ports from env, named volume for the save/config, bind-mounts for mods + map-gen.
  - `Dockerfile` — build-time download of the **pinned public headless** build (reuse the `.cursor/install.sh` URL `https://factorio.com/get-download/${FACTORIO_VERSION}/headless/linux64`, default `FACTORIO_VERSION=2.1.25`), extracted to the image. **Never** `COPY`/commit the binary; built locally on the demo host. (Acceptable alternative the implementor may pick instead: the community `factoriotools/factorio` image **pinned to `2.1.25`**; the Dockerfile route is preferred for exact expansion-data parity with `.cache/factorio` and no third-party-image trust.)
  - `entrypoint.sh` — idempotent, mirrors `start-server.sh`: generate RCON password into the config volume (`chmod 600`) if absent; create the peaceful save with `--mod-directory` + `--map-gen-settings map-gen-settings.dev.json` + `factogent-api` if absent; write `server-settings.json` (from a committed template, password injected at runtime, **not** into git) if absent; then `--start-server` with `--bind`/`--port` (game), `--rcon-bind <lan>:<rcon-port>`, `--rcon-password` from the volume file, `--console-log`.
  - `server-settings.template.json` — `max_players: 2` (≥ 2), `visibility: { public: false, lan: true }`, `require_user_verification: false`, `auto_pause: false`, `auto_pause_when_players_connect: false`, `allow_commands: "admins-only"`. **No `game_password`/token/username committed** (empty or env-substituted).
  - `.env.example` — `FACTORIO_VERSION=2.1.25`, `GAME_PORT=34197`, `RCON_PORT=27015`, `GAME_BIND` / `RCON_BIND` interface placeholders (LAN IP, **not** `0.0.0.0` for RCON), `AUTO_PAUSE=false`. **No hostname, no password, no PII.** Real `.env` stays gitignored.
  - `README.md` (in `factorio-api/compose/`) — SSH-to-host deploy, `docker compose up -d`, where volumes live, how to read the generated RCON password off the host, how to stop (`docker compose down`; map saves on shutdown). All examples use `<demo-host>`.
- **Volumes / mounts (how mod/save/password are provided):**
  - **Mods:** bind-mount repo `../mod` → container mod dir, **read-only**. DLC mods ship inside the headless build; `mod-list.json` enables them; `factogent-api` comes from the bind-mount.
  - **Map-gen:** bind-mount `../map-gen-settings.dev.json` (peaceful) read-only; used only at save `--create`.
  - **Save + config + password:** a **named volume** (e.g. `factogent-data`) holding `saves/agent.zip` (disposable, peaceful, `factogent-api` loaded), the rendered `server-settings.json`, and `rcon.password` (mode 600). Not committed; large/secret/disposable. Document how to wipe it to re-create a fresh peaceful save after a map-gen change (same "delete save to refresh" rule as dev).
- **Env for ports / binds:** game UDP and RCON TCP ports come from `.env`; the game port is published on the **LAN** interface for Direct-connect; **RCON is published only on the trusted-LAN interface** (bind to the host LAN IP, or keep RCON on an internal Compose network reachable only from the LAN/sidecar) — **never** `0.0.0.0`-public, never Cloud.
- **How the demo script reaches RCON:** from a machine on the trusted LAN (operator laptop) or a sidecar on the host, the operator runs `python3 factorio-mcp/demo_join_watch_move_mine.py` with `FACTOGENT_RCON_HOST=<demo-host>`, `FACTOGENT_RCON_PORT=<published RCON port>`, and `FACTOGENT_RCON_PASSWORD=<LAN-private secret read from the host>` (env wins over `.cache/rcon.password`; confirmed in `rcon_client.load_password`). Password is fetched out-of-band (SSH) and **never** committed, printed to demo stdout, or put in docs.
- **Docs touch-list (`docs/operations.md`), honest:** update the **Where demos run** / **Join recipe** sections so the Compose prerequisite is now **shipped** — replace "not shipped yet / do not treat LXC as a substitute" with a concrete pointer to `factorio-api/compose/` and the `FACTOGENT_RCON_HOST`/`FACTOGENT_RCON_PASSWORD` demo-run env. Keep `<demo-host>` placeholders; keep the LXC `start-server.sh` path labeled **smoke only, not the demo host**. Cross-link from `docs/architecture.md` (Join-and-watch gates bullet) if the path changes; a one-line pointer in `factorio-api/compose/README.md` back to `operations.md` is enough. No `docs/roadmap.md` churn.
- **Why one reviewable PR:** a handful of small committed config files (compose YAML + Dockerfile + entrypoint + settings template + `.env.example` + a compose README) plus targeted edits to `docs/operations.md`. No application code, no new MCP tool, no mod change. Expected **≪ 250 lines net**.

## Out of scope

- Any Factorio/mod/MCP behavior change, new MCP tool, or mod version bump.
- Combat / non-peaceful worlds and a shoot demo gate — [#97](https://github.com/s1rlon/factogent/issues/97) and later Issues.
- Running the player/OpenCode LLM harness on the host — [#50](https://github.com/s1rlon/factogent/issues/50).
- Cloud changes: Cursor Cloud stays headless-e2e only; Factorio MCP is never a Cloud tool; RCON never leaves the LAN ([`docs/cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e)).
- Redistributing or committing the Factorio binary, DLC data, or any save — the image downloads the public headless build at build time; saves live in a volume.
- Putting the concrete LAN hostname, RCON password, or any secret anywhere in git.
- Multi-host orchestration, TLS/VPN, reverse proxies, CI that boots the stack, or auto-deploy — manual SSH `docker compose up` is enough for this gate.
- Replacing `factorio-api/scripts/start-server.sh` (stays the LXC/dev smoke path).

## Steps

1. Branch from `main` **only** after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `factorio-api/compose/` (`docker-compose.yml`, `Dockerfile`, `entrypoint.sh`, `server-settings.template.json`, `.env.example`, `README.md`) per In scope; mirror the `start-server.sh` create/settings/password logic.
3. Wire volumes: bind-mount `../mod` (ro) + `../map-gen-settings.dev.json` (ro); named volume for save/config/password.
4. Wire env-driven ports/binds; keep RCON off any public interface; default `auto_pause: false`, `max_players: 2`, `visibility.public: false`.
5. Update `docs/operations.md` (and a one-line `architecture.md` cross-link if needed) to make Compose the concrete deliverable with `<demo-host>` placeholders and the demo-run RCON env; keep LXC labeled smoke-only.
6. **Smoke (conditional):** if the LXC/dev box already has Docker, build/start there and run `python3 factorio-api/rcon_client.py --ping`/`--state` against the published RCON — build validation only, **not** consultant join-and-watch (game port not joinable from the dev env). If Docker is unavailable in the coding env, skip that local smoke; the first real verification is on the LAN demo host. Join-and-watch sign-off remains the consultant Direct-connecting on that host.
7. Open a small `feat:` PR referencing #116. Different-agent review; consultant merges. Do not merge; do not self-signoff.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before any Compose/code work.
- [ ] `docker compose up` on the LAN host brings up headless Factorio with **no Factorio/mods/Python/tools installed on the host OS** (Compose owns the image + volumes).
- [ ] Image obtains the headless build legitimately (build-time download of the pinned **public** headless tarball, same URL/version contract as `.cursor/install.sh`, or `factoriotools/factorio` pinned to `2.1.25`); the binary is **never** committed or redistributed.
- [ ] Save is peaceful (`map-gen-settings.dev.json`) with `factogent-api` + the four expansion mods loaded; `max_players ≥ 2`; `visibility.public: false`; `auto_pause: false`.
- [ ] Game UDP port is joinable from a trusted-LAN desktop (consultant Direct-connect sees the visible mod-managed AI character; tools never drive the human's character).
- [ ] RCON is reachable **only** on the trusted LAN — not `0.0.0.0`-public, not Cloud; password stays in a volume file / env, never in git, docs, or demo stdout.
- [ ] From an LAN machine, `FACTOGENT_RCON_HOST=<demo-host> FACTOGENT_RCON_PASSWORD=… python3 factorio-mcp/demo_join_watch_move_mine.py` reaches RCON and runs the move+mine (or barren `move` + explicit mine-failure) loop.
- [ ] `docs/operations.md` describes deploy + join + demo-run with `<demo-host>` placeholders; LXC `start-server.sh` stays labeled smoke-only; **no concrete hostname / secret in git**.
- [ ] Feature PR ≪ 500 lines net (target ≪ 250); conventional commits; no mod/MCP behavior change; agents do not merge.

## Risks / open questions

- **Expansion data in the headless build:** verify the pinned `2.1.25` headless tarball still carries base + elevated-rails/quality/recycler/space-age data (operations.md records it does). If a future version splits DLC data, note it for the consultant rather than inventing a redistribution path.
- **RCON exposure surface:** the biggest footgun — binding RCON to `0.0.0.0` or publishing it broadly. Default to the LAN IP / internal network; document the trust boundary explicitly. Never Cloud.
- **Password handoff to the operator machine:** the demo runs off-host, so the LAN-private password must travel out-of-band (SSH read of the volume file). Document this without ever printing/committing the value.
- **Save re-create on map-gen change:** entrypoint must not silently reuse a stale non-peaceful `agent.zip`; document wiping the data volume (same rule as the dev `.cache/saves/agent.zip`).
- **auto_pause + zero players:** keep `false` so the sim ticks for unattended agent work (aligns with `decisions/auto-pause-by-host.md`); a human-gated `true` mode is not required here.
- **`factoriotools/factorio` vs own Dockerfile:** if the implementor picks the community image, pin the exact tag and confirm its mod-dir/save/rcon conventions match the bind-mounts above; otherwise prefer the download-at-build Dockerfile.
- **Hostname leakage:** reviewer/auditor should grep the diff for the real LAN hostname and any secret before merge — the plan, compose comments, `.env.example`, and ops edits must use `<demo-host>` only.
- **Issue Status / label:** `active-plan` is on #116 only. Planner tokens may be read-only on Issue Status — if the GraphQL Status write fails, the **PM/consultant** sets Status `Todo`.
