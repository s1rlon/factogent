# player-qa

**PM-spawned QA worker** workspace for factogent. **Instructions + MCP-client config only — no code.**

Not a peer of completion `player/` and not a second human play agent. The **PM** launches this worker to verify tools, skills, and instructions. Own directory so cwd alone selects instructions, OpenCode allowlist, and ai-memory pin — no shared-dir footgun.

**Launch ownership:** **`player/`** = top-level **human-launched** completion agent. **`player-qa/`** = **PM subagent** (PM spawns it — often Cloud/Grok; local OpenCode/Qwen4 when the PM wants a Qwen4 check).

| vs | `player/` (completion) | `player-qa/` (this dir) |
|---|---|---|
| Role | Top-level play agent | **PM-spawned QA worker** |
| Launched by | **Human** (consultant) | **PM** |
| Goal | Complete Factorio | Verify tools / skills / instructions |
| Instructions | `player/instructions.md` | `player-qa/instructions.md` |
| OpenCode | `default_agent: player` (tight allowlist) | Session entrypoint `player-qa` when PM `cd`s here (superset) |
| Memory pin | `player` / `session1` | `player-qa` / `session1` |
| Cloud Factorio | **Forbidden** | **Ready** on [`.cursor/environment.json`](../.cursor/environment.json) (in-VM RCON only) |

`player-qa/opencode.jsonc` is the reviewable allowlist SoT; Grok/Cloud paths must not exceed it. (`mode: "primary"` here means “session entrypoint in this cwd,” not “peer product agent to `player`.”)

## Contents

| File | Role |
|---|---|
| `instructions.md` | Client-neutral QA worker prompt (all harnesses) |
| `opencode.jsonc` | OpenCode: Factorio MCP + `skill-library`; sole agent `player-qa` |
| `.ai-memory.toml` | Nearest-marker pin: workspace `player-qa` / project `session1` |

## RCON / MCP

| Path | Factorio / RCON |
|---|---|
| Local Grok CLI / OpenCode | Private LAN or localhost on the play host |
| **Cloud Grok** ([`.cursor/environment.json`](../.cursor/environment.json)) | **In-VM** Factorio + **localhost** RCON only — never private LAN tunnel |
| Completion **`player/`** | Local/LAN only — never run from this QA Cloud path |

Password stays out of prompts, Issues, and PR text.

## How the PM launches QA

Workflow: **START → PICK WORK → PROBE / VERIFY → FILE FEEDBACK → STOP → HANDOFF TO PM** (`instructions.md`). Feedback via **`file-player-feedback`** (#184). Board: Issues labeled **`player-qa`**.

### 1. Local Grok CLI (~80% of QA runtime)

```bash
factorio-api/scripts/start-server.sh   # Terminal A — local/LAN Factorio

cd player-qa
# One-time MCP attach (user or project scope). Never paste RCON password into prompts.
grok mcp add factorio -- python3 ../factorio-mcp/server.py
grok --system-prompt-override "$(cat instructions.md)"
```

Allow surface ≤ OpenCode SoT above. Do not enable `shell *`.

### 2. OpenCode / Qwen4 (when PM wants a Qwen4 check)

```bash
cd player-qa
opencode   # default_agent is player-qa in this cwd only
```

Permissions: deny-`*`, then `factorio_*`, `memory_*`, `skill` `*`, plus narrow shell — create / `list --label player-qa` / `view` on `s1rlon/factogent` only.

### 3. Cloud Grok (common PM launch path)

Env SoT: [`.cursor/environment.json`](../.cursor/environment.json). Ops: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md#player-qa-cloud).

1. PM boots Cloud / Grok Build on that env.
2. Background in-VM Factorio; wait for localhost RCON.
3. `cd player-qa`; load `instructions.md`; attach Factorio MCP to **localhost RCON only**.
4. Cloud-injected Issues credential OK for create/list/view on `s1rlon/factogent` — no PR/merge.

## Check

```bash
cd player-qa
opencode mcp list
```

Prefer a live `factorio_ping` / `factorio_get_state` if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Confirm `memory_*` against **`player-qa` / `session1`**.

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness). Completion play: [`../player/README.md`](../player/README.md).
