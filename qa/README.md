# qa

**PM-spawned per-feature adversarial playtest worker** for factogent. **Instructions + MCP-client config only — no code.**

Not a peer of completion `player/` and not a second human play agent. The **PM** launches this worker to **verify and try to break** one **feature / tool / skill** at a time — not happy-path only, and **not** full-game completion e2e. Own directory so cwd alone selects instructions, OpenCode allowlist, and ai-memory pin.

**Launch ownership:** **`player/`** = top-level **human-launched** completion agent. **`qa/`** = **PM subagent** (PM spawns it — often Cloud/Grok; local OpenCode/Qwen4 when the PM wants a Qwen4 check).

| vs | `player/` (completion) | `qa/` (this dir) |
|---|---|---|
| Role | Top-level play agent | **PM-spawned per-feature playtest** (verify + try to break) |
| Launched by | **Human** (consultant) | **PM** |
| Goal | Complete Factorio | Per-feature adversarial e2e (verify + break); not full-game |
| Instructions | `player/instructions.md` | `qa/instructions.md` |
| OpenCode | `default_agent: player` (tight allowlist) | Session entrypoint `qa` when PM `cd`s here (superset) |
| Memory pin | `player` / `session1` | `qa` / `session1` |
| Cloud Factorio | **Forbidden** | **Ready** on [`.cursor/environment.json`](../.cursor/environment.json) (in-VM RCON only) |

`qa/opencode.jsonc` is the reviewable allowlist SoT; Grok/Cloud paths must not exceed it. (`mode: "primary"` here means “session entrypoint in this cwd,” not “peer product agent to `player`.”)

## Contents

| File | Role |
|---|---|
| `instructions.md` | Client-neutral per-feature adversarial playtest prompt |
| `opencode.jsonc` | OpenCode: Factorio MCP + `skill-library`; sole agent `qa` |
| `.ai-memory.toml` | Nearest-marker pin: workspace `qa` / project `session1` |

## RCON / MCP

| Path | Factorio / RCON |
|---|---|
| Local Grok CLI / OpenCode | Private LAN or localhost on the play host |
| **Cloud Grok** ([`.cursor/environment.json`](../.cursor/environment.json)) | **In-VM** Factorio + **localhost** RCON only — never private LAN tunnel |
| Completion **`player/`** | Local/LAN only — never run from this QA Cloud path |

Password stays out of prompts, Issues, and PR text.

### Fixture setup (spawn/give)

QA may **cheat inventory via RCON** to set preconditions (skip mine/craft/gather that are not under test). The **happy path under test** still uses real MCP `place` / `insert` / `take` / … — do not spawn the outcome of the slice. Prefer:

```bash
# from qa/ — password from .cache/rcon.password / FACTOGENT_RCON_PASSWORD (never paste it)
python3 ../factorio-api/rcon_client.py '/silent-command <minimal Lua insert into agent character>'
```

Details and boundaries: [`instructions.md`](instructions.md#fixture-setup-rcon-spawngive). Completion `player/` must not use this path.

## How the PM launches QA

Workflow: **START → PICK SLICE → FIXTURE SETUP (optional) → VERIFY + TRY TO BREAK → FILE FEEDBACK → STOP → HANDOFF TO PM** (`instructions.md`). Feedback via **`file-player-feedback`** (#184). Board: Issues labeled **`qa`**.

### 1. Local Grok CLI (~80% of QA runtime)

```bash
factorio-api/scripts/start-server.sh   # Terminal A — local/LAN Factorio

cd qa
# One-time MCP attach (user or project scope). Never paste RCON password into prompts.
grok mcp add factorio -- python3 ../factorio-mcp/server.py
grok --system-prompt-override "$(cat instructions.md)"
```

Allow surface ≤ OpenCode SoT above. Do not enable `shell *`.

### 2. OpenCode / Qwen4 (when PM wants a Qwen4 check)

```bash
cd qa
opencode   # default_agent is qa in this cwd only
```

Permissions: deny-`*`, then `factorio_*`, `memory_*`, `skill` `*`, plus narrow shell — create / `list --label qa` / `view` on `s1rlon/factogent`, and `python3 ../factorio-api/rcon_client.py *` for **fixture setup only**.

### 3. Cloud Grok (common PM launch path)

Env SoT: [`.cursor/environment.json`](../.cursor/environment.json). Ops: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md#qa-cloud).

1. PM boots Cloud / Grok Build on that env.
2. Background in-VM Factorio; wait for localhost RCON.
3. `cd qa`; load `instructions.md`; attach Factorio MCP to **localhost RCON only**.
4. Cloud-injected Issues credential OK for create/list/view on `s1rlon/factogent` — no PR/merge.

## Check

```bash
cd qa
opencode mcp list
```

Prefer a live `factorio_ping` / `factorio_get_state` if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Confirm `memory_*` against **`qa` / `session1`**.

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness). Completion play: [`../player/README.md`](../player/README.md).
