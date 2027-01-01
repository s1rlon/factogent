# Cursor Cloud

How to develop factogent from **Cursor Cloud** (cursor.com). Local Factorio ops remain in [`operations.md`](operations.md). Memory harness rules: [`memory.md`](memory.md).

Cloud Agents **build** the repo. They may run the headless server and the `factorio-mcp/` tests inside their own VM for smoke tests. They never run the **completion `player` harness** against private LAN RCON, and Factorio MCP is never attached as a **generic delivery** Cloud agent tool. Completion play stays local ([`architecture.md`](architecture.md#player-harness)).

**`qa` exception (#185):** Cloud Grok may run the PM-spawned **per-feature adversarial playtest** worker on this **ready** env ([`.cursor/environment.json`](../.cursor/environment.json) + Dockerfile/`install.sh`) with **in-VM localhost RCON only** — see [qa (Cloud)](#qa-cloud). Never tunnel private LAN RCON from Cloud.

## Environment config

Committed Cloud Agent config lives under [`.cursor/`](../.cursor/):

| File | Role |
|---|---|
| `environment.json` | Names the Dockerfile + idempotent `install` hook |
| `Dockerfile` | Base image tools (`python3`, `openssl`, `curl`, …). **Does not `COPY` app source** — the agent clones the repo |
| `install.sh` | Idempotent prep: verify tools; download Factorio headless **2.1.28** into `.cache/factorio/` when missing |

`install` runs during each **Build** (disk snapshot). It does **not** start the headless server — start on demand (below).

### Saved vs repo `environment.json`

A personal/team saved environment may still be dashboard-managed (`environmentJson: {}`) and ignore the committed file until the consultant points that environment at the repo file (or recreates the env so Builds read `.cursor/environment.json`). After this lands on `main`, trigger a Build from the dashboard if the binary/tools are not yet on the active snapshot.

## Clone / branch / PR

Cloud Agents already land in a workspace clone of this repo. Role contracts are unchanged (`*/AGENTS.md`):

1. Branch from `main` (`cursor/<slug>-…` per Cloud Agent naming).
2. Implement only with auditor **`Plan signoff: SIGNOFF`**.
3. Open a PR with ManagePullRequest / `gh` as the harness allows.
4. A **different** agent reviews; the **consultant** merges. Agents never merge.

Do **not** commit machine paths or owner account URLs. For `*/repo-location`: cloud sessions use the workspace clone cwd; leave `repo-location` unset (or fill only if a role script requires it). Examples stay generic placeholders and remain gitignored when filled.

## Factorio headless

Binary contract (same as local ops):

`.cache/factorio/bin/x64/factorio`

Verified build: **2.1.28** (override with `FACTORIO_VERSION` only if ops docs change).

Build `install.sh` downloads the public **headless** tarball when the binary is missing. Set `FACTORIO_SKIP_DOWNLOAD=1` to skip. If factorio.com is unreachable during Build, bake the extract into a snapshot manually — still **never** commit the binary.

On-demand server (do not auto-start on every agent boot):

```bash
factorio-api/scripts/start-server.sh
python3 factorio-api/rcon_client.py --ping
python3 factorio-api/rcon_client.py --state
```

`start-server.sh` **blocks** (`exec` Factorio). In Cloud, run it in a **background shell or tmux**, then smoke from another shell. There is no `stop-server.sh` — stop with `kill -TERM` on the Factorio PID (it saves the map on shutdown).

**Fresh disposable save (QA / live e2e preference, [#284](https://github.com/s1rlon/factogent/issues/284)):** after TERM, run `factorio-api/scripts/reset-qa-world.sh`, **or** start with `FACTOGENT_FRESH_SAVE=1 factorio-api/scripts/start-server.sh`. Both refuse while localhost RCON answers — never unlink `agent.zip` under a live server. Default unset `FACTOGENT_FRESH_SAVE` still resumes an existing save.

RCON password is generated under gitignored `.cache/rcon.password` (mode `600`) by the start script — not a dashboard secret.

## Live MCP tests (e2e)

Cloud Agents may run `factorio-mcp` **unit tests against the in-VM headless server** (localhost RCON). That is smoke/e2e for the bridge — **not** completion `player` play, and **not** a join-and-watch consultant demo (those run on the dedicated LAN Compose host — [`operations.md`](operations.md#join-and-watch-demos-capability-gates); **not** Cloud and **not** the isolated LXC/container dev env). Live e2e uses the same peaceful-biters save contract as local demos until combat [#97](https://github.com/s1rlon/factogent/issues/97) (`start-server.sh` + `map-gen-settings.dev.json`, default **`seed` `1111111111`** — the single QA baseline; scripted runs are seed-agnostic against it, #767). Prefer a fresh map for comparable results: stop → `reset-qa-world.sh` or `FACTOGENT_FRESH_SAVE=1` → start ([#284](https://github.com/s1rlon/factogent/issues/284)). The default seed keeps wipe+recreate worlds reproducible; programmatic/`FACTOGENT_LIVE` tests are seed-agnostic: they discover coords on the live world (#767). Policy still forbids private LAN RCON from Cloud and forbids Factorio MCP on **generic delivery** Cloud agents. **`qa`** may attach Factorio MCP in Cloud **only** against this in-VM RCON ([qa (Cloud)](#qa-cloud)).

Recipe (repo root; Build has prepared `.cache/factorio`):

```bash
# Prefer fresh map (after any prior TERM)
factorio-api/scripts/reset-qa-world.sh
# Or: FACTOGENT_FRESH_SAVE=1 factorio-api/scripts/start-server.sh

# Terminal A — blocks until stopped
factorio-api/scripts/start-server.sh

# Terminal B — wait until RCON answers (first Lua reply may be empty once; client retries)
python3 factorio-api/rcon_client.py --ping
python3 factorio-api/rcon_client.py --state

# Live full suite (skipped unless FACTOGENT_LIVE=1; only live_tests/,
# excludes colliding test_smoke_*.py scripts)
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -p 'test_live_*.py' -v

# Stop Factorio (no stop script)
kill -TERM "$(pgrep -f '/.cache/factorio/bin/x64/factorio')"
```

Offline (no server): `python3 -m unittest discover -s factorio-mcp -v` still passes; live cases skip. Run `test_smoke_*.py` standalone on a fresh world — they share fixture geometry and collide if run beside the live suite ([details](../factorio-mcp/README.md#tests)). Issue tracker: [#80](https://github.com/s1rlon/factogent/issues/80).

## qa (Cloud)

**PM-spawned `per-feature` adversarial playtest** workspace [`qa/`](../qa/) (#185) — **not** a peer of completion `player/`, **not** full-game e2e, and **never `milestone-run`** (`milestone-run` is **LAN-host only** because it requires LAN Factorio + LAN `ai-memory` `qa` / `session1`). **Launch ownership:** PM spawns this worker (Cloud/Grok is a common path for `per-feature`); completion **`player/`** stays a **human-launched primary** play harness and a **LAN-host-only** coordinator-dispatched **`victory-run`** subagent (**never Cloud**; Cloud completion play stays forbidden). Env SoT is **[`.cursor/environment.json`](../.cursor/environment.json)** (already carries Factorio via Dockerfile/`install.sh`; not a future env project). Full recipes: [`qa/README.md`](../qa/README.md).

```bash
# Stop prior Factorio if any, then wipe (or FACTOGENT_FRESH_SAVE=1 on start)
kill -TERM "$(pgrep -f '/.cache/factorio/bin/x64/factorio')" 2>/dev/null || true
factorio-api/scripts/reset-qa-world.sh

# Terminal A — in-VM Factorio (blocks)
factorio-api/scripts/start-server.sh

# Terminal B — localhost RCON only (never FACTOGENT_RCON_HOST=LAN)
python3 factorio-api/rcon_client.py --ping
cd qa
# Attach Factorio MCP to this VM’s RCON; load this dir’s instructions.md (Grok:
#   grok --system-prompt-override "$(cat instructions.md)")
# Start probes research / machines / #338 project starters — fail-closed on dirty map (#284).
# Optional fixture setup (only after baseline): rcon_client.py /silent-command inserts
# only — never paste the RCON password; happy path under test still uses real factorio_* tools.
# Feedback: file-player-feedback + gh issue list/view for label qa.
# Ambient Cloud Issues credential OK for create/list/view on s1rlon/factogent —
# (env GH_TOKEN PAT and/or built-in cursor token). Start: gh auth status only —
# do not gate on gh api user (integration 403 is a false fail; create still works).
# Do not wrap QA create with scripts/gh-app-token (shell allowlist). Secrets
# inject at boot only — new run after attach/rotate. No PR/merge; never paste
# tokens/passwords (#351).
```

Hard fails: private LAN RCON from Cloud; treating Cloud QA as blocked pending a new env; running completion **`player/`** as Cloud play; starting QA from `player/` cwd; using RCON spawn/give to fake the slice under test; continuing verify/break on a dirty resumed map without an explicit mission opt-in (#284).

## Secrets (dashboard only)

Inject via the Cloud Agents **Secrets** tab (not `environment.json`). **Inject-at-boot only** — attaching or rotating a secret does not update an already-running VM; start a **new** agent run. Never commit values; never paste secrets into prompts, Issues, or PR text.

| Secret | When |
|---|---|
| *(none required for headless download)* | Public headless URL works without an account |
| `FACTORIO_USERNAME` + `FACTORIO_TOKEN` | Optional authenticated `get-download` path (Build or Runtime) |
| `FACTORIO_SKIP_DOWNLOAD` | Set to `1` to skip install download |
| `DONOTMAKEMISTAKE_APP_ID` | Numeric GitHub App ID for `donotmakemistake` (reviewer/auditor bot identity) |
| `DONOTMAKEMISTAKE_INSTALLATION_ID` | Installation ID for **this** repo |
| `DONOTMAKEMISTAKE_APP_PRIVATE_KEY` | App private key **PEM body** (preferred Cloud path; `scripts/gh-app-token` writes a mode-`600` temp file and deletes it on exit — never log it) |
| `DONOTMAKEMISTAKE_APP_PRIVATE_KEY_B64` | Optional base64 of the PEM if the dashboard mangles multiline secrets |
| `GH_TOKEN` | Fine-grained PAT for Issue write ACL / same-account reviews; **ambient** credential for locked-down **`qa/`** `gh issue create` (App wrap not allowlisted there). Still useful when App secrets exist |

### donotmakemistake App (preferred over PAT for reviews)

- **Prefer App token for reviewer/auditor writes** whenever `DONOTMAKEMISTAKE_APP_ID` + `DONOTMAKEMISTAKE_INSTALLATION_ID` + PEM material are present: `GH_TOKEN="$(scripts/gh-app-token)" gh …`. No local `.secrets/*.env` file is required in Cloud — env vars alone are enough ([#137](https://github.com/s1rlon/factogent/issues/137)).
- **`qa/` / `file-player-feedback`:** use **ambient** `GH_TOKEN` or the built-in cursor token for `gh issue create` — do **not** require App wrap (OpenCode QA shell denies `GH_TOKEN="$(scripts/gh-app-token)" …`). Built-in cursor can create Issues; `gh api user` 403 on integration tokens is **not** an auth failure for create ([#351](https://github.com/s1rlon/factogent/issues/351)).
- Local machines still use gitignored `.secrets/donotmakemistake.env` + `DONOTMAKEMISTAKE_APP_KEY_PATH` (see `scripts/donotmakemistake.env.example`).
- Reviewer/auditor contracts: App mode default; same-account Verdict/`gh` fallback if App secrets missing ([`../review/AGENTS.md`](../review/AGENTS.md), [`../audit/AGENTS.md`](../audit/AGENTS.md)).
- **Harness write-deny:** some Cloud sessions forbid `gh` writes even with a valid token. Do **not** bypass with the raw GitHub HTTP API. Draft the review/Issue body and hand it to the PM or a local session that can post as the App ([#138](https://github.com/s1rlon/factogent/issues/138)).
- Author side (open PRs) must **not** switch to the App token, or formal self-review rules break again.

## No ai-memory (hard constraint)

**ai-memory is unavailable from cloud by project policy — never wire or tunnel MCP to the LAN memory server.**

Cloud sessions:

- Skip ai-memory tools entirely.
- Operate from **git only**: root `AGENTS.md`, `docs/`, `docs/plans/`, GitHub Issues.
- Put durable *why* in git docs and/or Issue comments (Decision / Why / Consequences), then stage for local PM ingest — see [`memory.md`](memory.md) and [`staging-cloud-harness-git-only.md`](staging-cloud-harness-git-only.md).
- Do **not** invent harness-local wikis or claim “Cursor cannot run MCP.” Platform MCP is fine for other tools; **this project** keeps memory on the LAN.

Closing GitHub Issues from cloud may 403 (App ACL). Leave board cleanup to a local session / the Project cleanup log — not a Done-when for env smoke.
