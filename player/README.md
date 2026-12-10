# player

Workspace for Factorio agents. **Instructions + local MCP-client config only — no code.**

Two **sibling** primary agents share this cwd:

| Agent | Role | Instructions | Cloud Factorio? |
|---|---|---|---|
| **`player`** (default) | Completion play | `instructions.md` | **No** — local/LAN only |
| **`player-qa`** | Separate QA verifier (superset tools) | `qa-instructions.md` | **Yes** — ready path on [`.cursor/environment.json`](../.cursor/environment.json), **in-VM RCON only** |

`player-qa` is **not** a subset of `player` and **not** “player + adversarial prompt.” Play skills are a small subset of QA work. OpenCode `agents.player-qa` is the reviewable allowlist SoT; other harnesses must not exceed it.

## Contents

| File | Role |
|---|---|
| `instructions.md` | Completion `player` prompt (client-neutral) |
| `qa-instructions.md` | QA `player-qa` prompt (client-neutral; shared across harnesses) |
| `opencode.jsonc` | OpenCode: starts `factorio-mcp`, discovers `../skill-library`, defines `player` + `player-qa` |
| `.ai-memory.toml` | Nearest-marker pin: workspace `player` / project `session1` (not delivery `factogent`) |

No model, provider, endpoint, or key is committed.

## RCON / MCP by path

| Path | Factorio / RCON |
|---|---|
| Local Grok CLI / OpenCode | Private LAN or localhost on the play host |
| **Cloud Grok** ([`.cursor/environment.json`](../.cursor/environment.json)) | **In-VM** Factorio + **localhost** RCON only — never private LAN tunnel; never publish LAN RCON |
| Completion **`player`** | Local/LAN only — never Cloud play / never Factorio MCP on generic delivery Cloud agents |

Password stays out of prompts, Issues, and PR text.

---

## `player-qa` — triple harness

Whole-session workflow (all paths): **START → PICK WORK → PROBE / VERIFY → FILE FEEDBACK → STOP → HANDOFF TO PM**. Details in `qa-instructions.md`. Feedback via skill **`file-player-feedback`** (#184). Board pick: Issues labeled **`player-qa`** (seed queue is a follow-up after this harness lands).

### 1. Local Grok CLI (primary ~80%)

```bash
# Terminal A — headless Factorio (local/LAN)
factorio-api/scripts/start-server.sh

# Terminal B — from this directory
cd player
# One-time (user or project scope). Do not paste RCON password into prompts.
grok mcp add factorio -- python3 ../factorio-mcp/server.py
# QA session: override system prompt; keep allow surface ≤ OpenCode player-qa SoT
grok --system-prompt-override "$(cat qa-instructions.md)"
```

Confirm with a live `factorio_ping` / `factorio_get_state` (or `grok mcp doctor`). Use `file-player-feedback` + allowlisted `gh issue list/view` for the `player-qa` queue. Do not enable `shell *`.

### 2. OpenCode / Qwen4 (secondary)

```bash
cd player
opencode   # select agent player-qa (default_agent stays player)
```

Permissions: deny-`*`, then `factorio_*`, `memory_*`, `skill` `*`, plus narrow shell — `gh issue create --repo s1rlon/factogent *`, `gh issue list --repo s1rlon/factogent --label player-qa *`, `gh issue view * --repo s1rlon/factogent *`.

### 3. Cloud Grok (ready third path)

Env SoT is **[`.cursor/environment.json`](../.cursor/environment.json)** (Dockerfile + [`install.sh`](../.cursor/install.sh) already install Factorio under `.cache/` — not a future build-out). Ops: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md).

1. Boot a Cloud / Grok Build session on that env.
2. Background in-VM Factorio (`factorio-api/scripts/start-server.sh`); wait for localhost RCON (`rcon_client.py --ping`).
3. `cd player`; load `qa-instructions.md`; attach Factorio MCP to **localhost RCON only** (same intent as local Grok; never LAN host/password from Cloud).
4. Cloud-injected Issues credential OK for create/list/view on `s1rlon/factogent` only — no PR/merge; never App merge powers.

Contrast: **QA Cloud ready** on this env vs **completion `player` Cloud forbidden**.

---

## Completion `player` (OpenCode, local only)

1. Start the headless Factorio server (`factorio-api/scripts/start-server.sh`).
2. From this directory:

```bash
cd player
opencode
```

OpenCode picks the `player` agent (`default_agent`), starts `factorio-mcp` over stdio, and loads client skills from `../skill-library`. Permissions: deny-`*`, then allow `factorio_*`, minimal `memory_*` (existing [ai-memory](https://github.com/akitaonrails/ai-memory) **global** OpenCode plugin — no second server in this repo), allowlisted skill IDs (`setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`, `burner-copper-plates`, `make-red-science`, `goal-stack`, `critic-check`, `file-player-feedback`), plus one narrow shell allow — `gh issue create --repo s1rlon/factogent *` only (for `file-player-feedback`). Not `skill` / `shell` / `*` broadly, and not edit/web / `gh pr` / Issue comment-close. Skills are OpenCode procedures; game actions stay on Factorio MCP tools.

### Player feedback (`gh` on the play host)

Feedback/bugs from a **completion** play session land on GitHub Issues via skill **`file-player-feedback`** (#184) — **not** GitHub MCP, **not** Cloud Agent `GH_TOKEN`, **not** the `donotmakemistake` App token.

1. On the **local play host**: `gh auth login` (or existing local credential) with Issues write on `s1rlon/factogent`. Check with `gh auth status`.
2. In `cd player && opencode`, load skill `file-player-feedback` and create one throwaway labeled Issue (`player-feedback` + `bug` or `enhancement`); consultant may close it after verify.
3. Confirm deny still blocks unrelated shell (e.g. `gh pr list`, bare `echo`). Cloud delivery agents do not play and do not use this path.

(`player-qa` reuses the same create skill; Cloud QA may use Cloud-injected Issues auth — see above.)

### ai-memory (local SI / learning)

The consultant’s OpenCode already installs the ai-memory **global plugin** against the **existing** local instance. This workspace does not add an MCP server entry for memory — attach is via that plugin.

**Must** start from this directory (`cd player && opencode`) so the **nearest** marker is `player/.ai-memory.toml` → workspace **`player`** / project **`session1`**. Running OpenCode from the repo root would pick delivery `.ai-memory.toml` (`default` / `factogent`) instead — do not do that for play. Wipe play memory by bumping `project` to `session2` (then `session3`, …) in `player/.ai-memory.toml`. Root `.ai-memory.toml` stays delivery-only. See [`docs/memory.md`](../docs/memory.md#player-harness-local). Remaining #99 write-matrix / handoff ★ items stay design-open.

**LLM Providers** ([upstream](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)): consolidation / optional `memory_explore` / `answer=true` use the operator’s **local** provider config for that **instance** (env or local `config.toml` — **never** commit keys or base URLs). Providers are instance-level; isolation is the `(workspace, project)` pair. Prefer the already-running setup; a LAN-model path is typically `openai-compat` or `opencode` against the local model host. That config is for the **ai-memory server**, not a substitute for OpenCode’s play model.

### Check

```bash
cd player
opencode mcp list
```

Expect `factorio` connected. On some OpenCode builds (e.g. 2.4.5) `mcp list` can show empty even when the server is attached — confirm with a real `factorio_ping` / `factorio_get_state` tool call if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Locally, confirm allowlisted skills are listed/loadable (`skill` tool → burner + red-science + `goal-stack` / `critic-check` / `file-player-feedback`), and that a `memory_*` tool (e.g. `memory_query` / `memory_briefing`) is callable under lockdown against **`player` / `session1`** (not delivery `factogent`). Cloud builds usually lack OpenCode and **must not** tunnel LAN memory; run this locally.

## Other MCP clients

Reuse `instructions.md` (completion) or `qa-instructions.md` (QA) as the system prompt. Launch the server with:

```bash
python3 <repo>/factorio-mcp/server.py
```

**No-LLM reference paths:** `#89` walk-without-mine — `factorio-mcp/smoke_move.py` (`move` → `get_state.agent.position`); `#8` iron vertical — `factorio-mcp/smoke_mine_iron.py` (`observe` → world-state iron find → `mine` → `get_state` poll); `#10` burner plates — `factorio-mcp/smoke_burner_plates.py` (place/fuel drill+furnace → insert ore → take plates); `#12` goal/critic — `factorio-mcp/smoke_goal_critic.py` (ordered milestone checks over live MCP snapshots); `#13` red science — `factorio-mcp/smoke_red_science.py` (plates → gear → `automation-science-pack`). Not an RCON CLI bypass; see [`factorio-mcp/README.md`](../factorio-mcp/README.md). Skills live in [`skill-library/`](../skill-library/).

**Join-and-watch (not this harness):** consultant observes scripted move+mine demos without OpenCode — `factorio-mcp/demo_join_watch_move_mine.py` (#93). Join recipe: [`docs/operations.md`](../docs/operations.md#join-and-watch-demos-capability-gates). LLM play while a human watches remains [#50](https://github.com/s1rlon/factogent/issues/50).

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness).
