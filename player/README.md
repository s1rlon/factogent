# player

## Codex CLI session

Codex uses [`AGENTS.md`](AGENTS.md) to load the existing [`instructions.md`](instructions.md) contract, starts Factorio MCP from [`.codex/config.toml`](.codex/config.toml), and discovers the shared skills through [`../.agents/skills`](../.agents/skills) → `skill-library/`. It does not create another copy of the skills.

Start the local Factorio server using the steps below, then launch Codex from this directory:

```bash
cd player
codex
```

The repo must be trusted in Codex for its project-scoped MCP config to load. Codex does not load the existing OpenCode global ai-memory plugin; add a local ai-memory MCP connection to the operator’s Codex config if play memory is needed. Never commit the memory URL/token or connect Cloud sessions to the LAN memory server.

Workspace for the AI that **plays** Factorio (completion harness). **Instructions + local MCP-client config only — no code.**

**Local only.** Play sessions run against private RCON on localhost/LAN. Cloud delivery agents never play and never get the Factorio MCP.

**Launch ownership:** this is the **human-launched primary** completion harness (consultant starts the local OpenCode play session) and a registered **LAN-host-only** coordinator-dispatched **`victory-run`** subagent (**never Cloud**). Playtest is a **coordinator-dispatched** worker in a **separate directory** — [`../qa/`](../qa/) — with **`per-feature`** (local or Cloud) and LAN-only **`milestone-run`** (**never Cloud**); not a peer play agent and not full-game e2e. Do not run QA from here.

## Contents

| File | Role |
|---|---|
| `instructions.md` | Client-neutral prompt (goal, tools-only, live-state rules) |
| `opencode.jsonc` | OpenCode project config: starts `factorio-mcp`, discovers `../skill-library`, defines the `player` agent |
| `.ai-memory.toml` | Nearest-marker pin: workspace `player` / project `session1` (not delivery `factogent`) |

No model, provider, endpoint, or key is committed. The local model (preference: Qwen4-35B-A3B on the LAN host) lives in the consultant's global OpenCode config or env.

## OpenCode session

1. Start the headless Factorio server: `FACTOGENT_PLAY=1 factorio-api/scripts/start-server.sh` — play mode creates with a **random map seed** at fresh create (consultant-joinable worlds stay unspoiled; QA/dev default `1111111111`, #698); resume of an existing save is untouched — delete `.cache/saves/agent.zip` for a fresh random world.
2. From this directory:

```bash
cd player
opencode
```

OpenCode picks the `player` agent (`default_agent`), starts `factorio-mcp` over stdio, and loads client skills from `../skill-library`. Permissions: deny-`*`, then allow `factorio_*`, minimal `memory_*` (existing [ai-memory](https://github.com/akitaonrails/ai-memory) **global** OpenCode plugin — no second server in this repo), allowlisted skill IDs (add-only in `opencode.jsonc` — catalog in [`../skill-library/README.md`](../skill-library/README.md), including `chop-tree` for wood), plus one narrow shell allow — `gh issue create --repo s1rlon/factogent *` only (for `file-player-feedback`). Not `skill` / `shell` / `*` broadly, and not edit/web / `gh pr` / Issue comment-close. Skills are OpenCode procedures (**how** / mechanics only — not goals or strategy); game actions stay on Factorio MCP tools.

### Player feedback (`gh` on the play host)

Feedback/bugs from a play session land on GitHub Issues via skill **`file-player-feedback`** (#184) — **not** GitHub MCP, **not** Cloud Agent `GH_TOKEN`, **not** the `donotmakemistake` App token. (Cloud **`qa/`** may use ambient Cloud Issues credentials for the same skill — see [`../qa/instructions.md`](../qa/instructions.md) / [#351](https://github.com/s1rlon/factogent/issues/351); completion play stays local-auth only.)

1. On the **local play host**: `gh auth login` (or existing local credential) with Issues write on `s1rlon/factogent`. Check with `gh auth status`.
2. In `cd player && opencode`, load skill `file-player-feedback` and create one throwaway labeled Issue (`player-feedback` + `bug` or `enhancement`); consultant may close it after verify.
3. Confirm deny still blocks unrelated shell (e.g. `gh pr list`, bare `echo`). Cloud delivery agents do not play and do not use this path.

(`qa/` reuses the same create skill; see [`../qa/README.md`](../qa/README.md).)

### ai-memory (local SI / learning)

The consultant’s OpenCode already installs the ai-memory **global plugin** against the **existing** local instance. This workspace does not add an MCP server entry for memory — attach is via that plugin.

**Must** start from this directory (`cd player && opencode`) so the **nearest** marker is `player/.ai-memory.toml` → workspace **`player`** / project **`session1`**. Running OpenCode from the repo root would pick delivery `.ai-memory.toml` (`default` / `factogent`) instead — do not do that for play. Wipe play memory by bumping `project` to `session2` (then `session3`, …) in `player/.ai-memory.toml`. Root `.ai-memory.toml` stays delivery-only. See [`docs/memory.md`](../docs/memory.md#player-harness-local). Remaining #99 write-matrix / handoff ★ items stay design-open.

**LLM Providers** ([upstream](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md)): consolidation / optional `memory_explore` / `answer=true` use the operator’s **local** provider config for that **instance** (env or local `config.toml` — **never** commit keys or base URLs). Providers are instance-level; isolation is the `(workspace, project)` pair. Prefer the already-running setup; a LAN-model path is typically `openai-compat` or `opencode` against the local model host. That config is for the **ai-memory server**, not a substitute for OpenCode’s play model.

### Check

```bash
cd player
opencode mcp list
```

Expect `factorio` connected. On some OpenCode builds (e.g. 2.4.5) `mcp list` can show empty even when the server is attached — confirm with a real `factorio_ping` / `factorio_get_state` tool call if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Locally, confirm allowlisted skills are listed/loadable (`skill` tool → burner + red-science + `goal-stack` / `critic-check` / `file-player-feedback`), and that an `ai-memory_*` tool (e.g. `ai-memory_memory_query` / `ai-memory_memory_briefing` — direct registration, #576) is callable under lockdown against **`player` / `session1`** (not delivery `factogent`; pass `workspace`/`project` explicitly — scope-omitted calls silently resolve to the root scope). Cloud builds usually lack OpenCode and **must not** tunnel LAN memory; run this locally.

## Other MCP clients

Reuse `instructions.md` as the system prompt. Launch the server with:

```bash
python3 <repo>/factorio-mcp/server.py
```

**No-LLM reference paths:** `#89` walk-without-mine — `factorio-mcp/smoke_move.py` (`move` → `get_state.agent.position`); `#8` iron vertical — `factorio-mcp/smoke_mine_iron.py` (`observe` → world-state iron find → `mine` → `get_state` poll); `#10` burner plates — `factorio-mcp/smoke_burner_plates.py` (place/fuel drill+furnace → insert ore → take plates); `#13`/`#227` red science — `factorio-mcp/smoke_red_science.py` (2.1 lab unlock → `automation-science-pack`); `#252`/`#261` lab research — `factorio-mcp/smoke_lab_research.py` (pack-tech unlock or honest lab craft → place → power → feed → `set_research` → `automation` researched); `#290` assembler craft+place — `factorio-mcp/smoke_assembler_place.py` (test-only tech unlock → MCP craft → place → verify; seed-agnostic, #767). Milestone verification is MCP **`get_milestones`** (#813/#814 — the old `smoke_goal_critic.py` was retired with `goal-stack/` + `critic/`). Not an RCON CLI bypass; see [`factorio-mcp/README.md`](../factorio-mcp/README.md). Skills live in [`skill-library/`](../skill-library/).

**Join-and-watch (not this harness):** consultant observes scripted move+mine demos without OpenCode — `factorio-mcp/demo_join_watch_move_mine.py` (#93). Join recipe: [`docs/operations.md`](../docs/operations.md#join-and-watch-demos-capability-gates). LLM play while a human watches remains [#50](https://github.com/s1rlon/factogent/issues/50).

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness). QA: [`../qa/README.md`](../qa/README.md).
