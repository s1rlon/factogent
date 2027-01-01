# qa

## Codex CLI session

Codex uses [`AGENTS.md`](AGENTS.md) to load the existing [`instructions.md`](instructions.md) contract, starts the local Factorio MCP from [`.codex/config.toml`](.codex/config.toml), and discovers the shared skills through [`../.agents/skills`](../.agents/skills) → `skill-library/`. It does not duplicate the skill files.

The preferred Codex path keeps QA coordinator-dispatched. Start a local coordinator from the repo root with Factorio MCP explicitly enabled, then ask it to spawn the registered `qa` agent:

```bash
codex -c mcp_servers.factorio.enabled=true
```

The root MCP is disabled by default. Do not use this override for generic delivery sessions or Cloud completion play. As a standalone fallback, launch Codex from this directory:

```bash
cd qa
codex
```

The repo must be trusted in Codex for its project-scoped MCP config to load. The root MCP is off in ordinary delivery sessions; when enabled for a local QA run, Codex subagents inherit it. The standalone `qa/` entrypoint is available when a separate session is preferred. In Cloud, use only the VM’s localhost Factorio/RCON; never attach private LAN RCON. Codex does not load the existing OpenCode global ai-memory plugin; if unavailable, follow the git/Issue fallback and never tunnel Cloud to LAN memory.

**Coordinator-dispatched playtest worker** for factogent. **Instructions + MCP-client config only — no code.**

Not a peer primary of completion `player/` and not a second human play agent. The **coordinator/PM** launches this worker in either **`per-feature`** mode (verify + try to break one tool/skill/feature) or **`milestone-run`** mode (**LAN host only — never Cloud**: coordinator-led loop; each fresh dispatch picks and completes **one** next available milestone on the path to `macro_target` via `get_milestones`, writes `friction/` / `layouts/` / `learnings/`, and hands back so the coordinator maintains `milestone-runs/`). Own directory so cwd selects instructions, OpenCode allowlist SoT, and ai-memory pin.

**Launch ownership:** **`player/`** = **human-launched primary** completion agent (sole human primary play harness) **and** a registered **LAN-host-only** coordinator-dispatched **`victory-run`** subagent (**never Cloud**). **`qa`** = **coordinator-dispatched subagent** (registered in [`.opencode/agents/qa.md`](../.opencode/agents/qa.md) + root [`opencode.jsonc`](../opencode.jsonc) allowlist — same catalog as planner/auditor/…; often Cloud/Grok; local OpenCode/Qwen4 when the PM wants a Qwen4 check).

| vs | `player/` (completion) | `qa/` (this dir) |
|---|---|---|
| Role | Human primary play harness **and** LAN-host-only `victory-run` subagent | **Coordinator-dispatched playtest** (`per-feature` or `milestone-run`) |
| Launched by | **Human** (consultant) **or** LAN-host coordinator (`victory-run`; never Cloud) | **Coordinator / PM** (OpenCode `qa` subagent, Grok, or Cloud) |
| Goal | Complete Factorio | Per-feature verify+break **or** LAN-host coordinator-led `milestone-run` (one next available milestone per fresh dispatch; coordinator loops until `macro_target` is done) |
| Instructions | `player/instructions.md` | `qa/instructions.md` |
| OpenCode | Human **primary** harness (`default_agent: player`) **and** LAN-host-only registered `player` subagent for `victory-run` (`mode: all`; never Cloud) | Root-registered **`qa` subagent**; cwd `opencode.jsonc` remains allowlist SoT / secondary entrypoint |
| Memory pin | `player` / `session1` | `qa` / `session1` (worker `friction/` / `layouts/` / `learnings/`; coordinator-owned `milestone-runs/`) |
| Cloud Factorio | **Forbidden** | **Ready** on [`.cursor/environment.json`](../.cursor/environment.json) (in-VM RCON only) |

`qa/opencode.jsonc` is the reviewable allowlist SoT; Grok/Cloud/root-subagent paths must not exceed it. Root `.opencode/agents/qa.md` carries the **identical** allowlist for coordinator dispatch (`mode: all` — same agent ID `qa`, so the two definitions merge; `all` keeps dispatch working and lets `default_agent` here resolve to a primary agent). Cwd `mode: "primary"` here is only a **secondary** `cd qa && opencode` entrypoint — **not** a peer product agent to `player`.

## Contents

| File | Role |
|---|---|
| `instructions.md` | Client-neutral playtest contract (`per-feature` + `milestone-run`) |
| `opencode.jsonc` | OpenCode: Factorio MCP + `skill-library`; sole agent `qa` |
| `.ai-memory.toml` | Nearest-marker pin: workspace `qa` / project `session1` (`milestone-runs/`, `friction/`, `layouts/`, `learnings/`) |

## RCON / MCP

| Path | Factorio / RCON |
|---|---|
| Local Grok CLI / OpenCode | Private LAN or localhost on the play host |
| **Cloud Grok** ([`.cursor/environment.json`](../.cursor/environment.json)) | **In-VM** Factorio + **localhost** RCON only — never private LAN tunnel |
| Completion **`player/`** | Local/LAN only — never run from this QA Cloud path |

Password stays out of prompts, Issues, and PR text.

### Fixture setup (spawn/give) — `per-feature` only

In **`per-feature`** mode, QA may **cheat inventory via RCON** to set preconditions (skip mine/craft/gather that are not under test). The **happy path under test** still uses real MCP `place` / `insert` / `take` / … — do not spawn the outcome of the slice. Prefer:

```bash
# from qa/ — password from .cache/rcon.password / FACTOGENT_RCON_PASSWORD (never paste it)
python3 ../factorio-api/rcon_client.py '/silent-command <minimal Lua insert into agent character>'
```

**Lab / research ([#261](https://github.com/s1rlon/factogent/issues/261)):** giving red packs does **not** unlock technology `automation`. Before `set_research automation`, either honestly craft a **`lab` item** (2.1 `craft-item: lab` trigger → `automation-science-pack` tech) or test-only set that tech `.researched=true`. Details: [`instructions.md`](instructions.md#fixture-setup-rcon-spawngive). Completion `player/` must not use this path.

### Milestone-run RCON — verify-only

In **`milestone-run`** mode, RCON may be used only to **read/probe and verify gaps** (corroborate bugs MCP cannot show). **Do not** change world state with RCON — no spawn/give, inventory inserts, tech unlocks, entity create/destroy, or other cheat fixtures. Honest play + timings stay MCP-only. Contract: [`instructions.md`](instructions.md#rcon-on-milestone-run-verify-only).

## How the coordinator launches QA

### Modes

| Mode | Mission input | Workflow (`instructions.md`) | RCON |
|---|---|---|---|
| **`per-feature`** (default) | Name a tool/skill/feature, or empty → pick from Issues labeled **`qa`** (local or Cloud) | START → PICK SLICE → FIXTURE (optional) → VERIFY + BREAK → FILE FEEDBACK → STOP → HANDOFF | Fixture spawn/give OK |
| **`milestone-run`** (**LAN host only — never Cloud**) | **Required:** `macro_target: <id>` (from `factorio-mcp/mcp_milestones.py` / `docs/milestones.md`), plus `fresh_world: true` (Step 1) or `resume_world: true` (Steps 2+) | Coordinator-led loop: each fresh `qa` worker calls `get_milestones`, picks **ONE** next available milestone on the path, completes it honestly, verifies `status == "done"`, logs friction Issues + `qa`/`session1` `friction/`/`layouts/`/`learnings/`, and stops; **coordinator** updates `milestone-runs/` and dispatches the next worker until `macro_target` is `done` | Verify-only read/probe; **no** world changes |

Feedback / friction via skill **`file-player-feedback`** (#184 / #605) — **dedupe first** (list open `player-feedback`), then **comment** still-repro on a match or **create** when novel; prefer allowlisted `python3 …/create_issue.py` (create or `comment --issue <N>`) / repo-pinned `gh`; no OpenCode heredoc/`$(cat)`. On LAN `milestone-run`, also write durable notes under **`friction/`**, **`layouts/`**, and **`learnings/`** in `qa` / `session1` ai-memory, and re-check prior friction on later steps. Milestone-run recaps (`milestone-runs/`) are maintained by the **coordinator** in **ai-memory** (`qa` / `session1`), **not** git and **not** Project Library. List: `memory_recent` with `path_prefix: "milestone-runs/"` or `"friction/"`.

### Start a milestone-run (example — LAN host only)

```text
mode: milestone-run
macro_target: green-science-scaled
fresh_world: true   # Step 1 only; Steps 2+ pass resume_world: true
# seed 1111111111
```

Coordinator/operator (LAN host only): wipe+recreate Factorio once at run start (below), initialize the `milestone-runs/` page in `qa` / `session1` ai-memory, dispatch a fresh `qa` worker per milestone step, record each completed step, and loop until `macro_target` returns `status == "done"`.

### 1. Local Grok CLI (~80% of QA runtime — LAN host)

Fresh/known map before Start ([#284](https://github.com/s1rlon/factogent/issues/284)): stop Factorio if running (`kill -TERM`), wipe disposable saves, then start. Wipe stays **operator/coordinator** — QA detects+refuses dirty worlds on Step 1; do not widen the QA shell for `rm` / `start-server`. Recreate uses the fixed default map-gen seed **`1111111111`** (`factorio-api/map-gen-settings.dev.json` + `--map-gen-seed`) so coords stay stable across wipes; scripted live tests are seed-agnostic against this baseline and discover coords on the live world (#767).

```bash
# After TERM (or when no Factorio is up):
factorio-api/scripts/reset-qa-world.sh
# Or cold recreate in one step:
#   FACTOGENT_FRESH_SAVE=1 factorio-api/scripts/start-server.sh

factorio-api/scripts/start-server.sh   # Terminal A — local/LAN Factorio (create path)

cd qa
# One-time MCP attach (user or project scope). Never paste RCON password into prompts.
# Optional FACTOGENT_TRACE_LOG=1 appends redacted JSONL tool calls to <repo-root>/.cache/mcp-events.jsonl (#482).
grok mcp add factorio -- env FACTOGENT_TRACE_LOG=1 python3 ../factorio-mcp/server.py
# Milestone-run step: pass macro_target + fresh_world/resume_world in the mission prompt
grok --system-prompt-override "$(cat instructions.md)"
```

Allow surface ≤ OpenCode SoT above. Do not enable `shell *`. Milestone-run needs working LAN `ai-memory_*` tools on `qa` / `session1` (pass `workspace`/`project` explicitly — scope-omitted calls silently resolve to the root scope, #576).

### 2. OpenCode / Qwen4 (LAN host)

**Preferred (coordinator):** from repo root on the LAN host, launch the registered **`qa`** subagent (`.opencode/agents/qa.md`). Still prefer the child’s working directory under `qa/` for the memory pin.

**Secondary (cwd entrypoint):**

```bash
cd qa
opencode   # default_agent is qa in this cwd only
```

Permissions: deny-`*`, then `factorio_*`, `memory_*` + `ai-memory_*` (direct memory tools, #576), `skill` `*`, narrow **`read`** (`qa/*` + `skill-library/**` how-skills + version-pin paths for Start; not mod/Lua beyond those pins), plus narrow shell (below). Contract load uses OpenCode `read`, not `cat`/`head` ([#228](https://github.com/s1rlon/factogent/issues/228) / [#270](https://github.com/s1rlon/factogent/issues/270)).

#### Commands that work

Scannable SoT lives in [`instructions.md` → Commands that work](instructions.md#commands-that-work). Copy these shapes (**one shell argv per call** — no `;` / `&&` / `|`):

```text
# OpenCode read — file path required (qa/*); bare qa / qa/ DENIES
qa/instructions.md
gh auth status
gh --version
date -u                                          # UTC only; bare date / echo DENIES
python3 ../skill-library/file-player-feedback/create_issue.py --label bug --title "…" --body "…"
python3 ../skill-library/file-player-feedback/create_issue.py comment --issue <N> --body "…"  # still-repro
gh issue create --repo s1rlon/factogent --label player-feedback --label bug --title "…" --body "…"  # one line
gh issue comment <N> --repo s1rlon/factogent --body "…"   # repo-pinned; bare comment DENIES
gh issue view <N> --repo s1rlon/factogent …
gh issue list --repo s1rlon/factogent --label qa   # BOTH flags required; bare list DENIES
gh issue list --repo s1rlon/factogent --label player-feedback --state open  # dedupe (#605)
python3 ../factorio-api/rcon_client.py '…'         # per-feature fixture / milestone-run verify-only
```

OpenCode `read` needs a **file** path (`qa/instructions.md` works; bare `qa` / `qa/` is denied — allowlist is `qa/*` only). `gh issue list` without **`--repo s1rlon/factogent` and** the right **`--label`** (`qa` queue or `player-feedback` dedupe) is denied. Create/comment: no heredoc / `$(cat)` / `\` continuations under OpenCode. **`permission.rejected: shell` = shape mismatch**, not “gh broken” — see [On permission.rejected](instructions.md#on-permissionrejected-shell-566); retry one allowlisted single (#566).

### 3. Cloud Grok (`per-feature` only — never `milestone-run`)

Env SoT: [`.cursor/environment.json`](../.cursor/environment.json). Ops: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md#qa-cloud).

1. PM boots Cloud / Grok Build on that env for **`per-feature`** playtests only (**do not** run `milestone-run` in Cloud — `milestone-run` requires the LAN host + LAN `ai-memory`).
2. Stop any prior in-VM Factorio (`kill -TERM`), then wipe (`reset-qa-world.sh`) **or** start with `FACTOGENT_FRESH_SAVE=1` (both refuse while RCON is live).
3. Background in-VM Factorio; wait for localhost RCON.
4. `cd qa`; load `instructions.md`; attach Factorio MCP to **localhost RCON only**. Start probes research / player machines / #338 project starters and fail-closes on dirt.
5. Ambient Cloud Issues credential OK for create/list/view on `s1rlon/factogent` (env `GH_TOKEN` and/or cursor token; Start = `gh auth status` only, not `gh api user`) — no PR/merge; secrets inject at boot only ([#351](https://github.com/s1rlon/factogent/issues/351)).

## Check

```bash
cd qa
opencode mcp list
```

Prefer a live `factorio_ping` / `factorio_get_state` if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Confirm the `ai-memory_*` tools against **`qa` / `session1`** (explicit `workspace`/`project` args — scope-omitted calls silently resolve to the root scope, #576).

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness). Completion play: [`../player/README.md`](../player/README.md).
