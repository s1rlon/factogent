# Roles

Who does what, what file they load, and what “done” means. The delivery loop is in [`workflow.md`](workflow.md). Binding rules: [`../AGENTS.md`](../AGENTS.md).

Every agent session for a named role **must load that role’s contract first** (`*/AGENTS.md`, or `qa/instructions.md` for QA), then follow the required reading below. Do not improvise a different RACI.

**OpenCode:** for the root coordinator, **spawn role = launch the registered subagent** (`.opencode/agents/<id>.md` + root [`../opencode.jsonc`](../opencode.jsonc) allowlist). Agent files are thin wrappers (description + permissions + “load contract first”) — **contracts are not duplicated** there. See [`workflow.md`](workflow.md#opencode-spawn-role--launch-registered-subagent).

**Codex CLI:** root `.codex/agents/*.toml` registers the delivery roles and `qa` as custom agents; each wrapper points to the same role contract above. Project Codex config caps delegation at one subagent at a time. The root Factorio MCP entry is disabled by default; enable it only for local QA coordinator sessions (`codex -c mcp_servers.factorio.enabled=true`) so the spawned `qa` agent inherits it. `player/` and `qa/` also have dedicated entrypoint configs. Existing skills are shared through the root `.agents/skills` symlink to `skill-library/`.

## Quick map

| Role | Contract | OpenCode subagent | Does | Does not |
|---|---|---|---|---|
| **PM** | [`../pm/AGENTS.md`](../pm/AGENTS.md) | `pm` (also coordinator / primary session) | Keep docs current; sequence small PRs; **launch registered role subagents** (incl. **`qa`**); triage audit Issues; own GitHub Issues board; keep the pinned `current-target.md` short-term target page truthful; status reports on request | Merge; default implement/review/audit of a slice; not the human play agent |
| **Consultant** | (human; this doc + root `AGENTS.md`) | — | Merge PRs; veto; environment/secrets; judgment | Default implementer |
| **Planner** | [`../plan/AGENTS.md`](../plan/AGENTS.md) | `planner` | Write `docs/plans/<n>-<slug>.md` after merge (pinned OpenCode wrapper model); **Player skills** (or N/A) when slice touches play | Implement the slice; self-signoff |
| **Auditor** | [`../audit/AGENTS.md`](../audit/AGENTS.md) | `auditor` | Post-merge: tree + plan + skill gate; full-project skills coherence when assigned; GitHub Issues + `Plan signoff` | PR review; merge; implement |
| **Implementor** | [`../implement/AGENTS.md`](../implement/AGENTS.md) | `implementor` | Code a **SIGNOFF**’d plan; keep PR small; update docs + planned skills with behavior | Write the plan; review own PR; merge |
| **Reviewer** | [`../review/AGENTS.md`](../review/AGENTS.md) | `reviewer` | Pre-merge PR diff + Verdict; play-touching PRs check **Player skills** landed (or N/A / plan follow-up) | Merge; implement fixes in-session |
| **QA** | [`../qa/instructions.md`](../qa/instructions.md) | `qa` | Playtest: **`per-feature`** (verify + break; fixture RCON OK; local or Cloud) or **`milestone-run`** (**LAN host only — never Cloud**; coordinator-led loop dispatching a fresh QA worker per step to pick and complete **one** next available milestone on the path to `macro_target` via `get_milestones`, verify `status == "done"`, file friction Issues + `qa`/`session1` `friction/`/`layouts/`/`learnings/`, and hand back so coordinator updates the `milestone-runs/` page and loops); allowlist SoT [`../qa/opencode.jsonc`](../qa/opencode.jsonc) | Completion play; peer of `player`; merge |
| **Player** | [`../player/instructions.md`](../player/instructions.md) | `player` (`mode: all`; human primary **or** **LAN-host-only** `victory-run` subagent) | Local completion play (`cd player`) or LAN coordinator-dispatched **`victory-run`** (random world seed, targeting `victory`) with self-directed Plan→Build→Measure→Rate RSI (`plans/`/`layouts/` in `player`/`session1`) | Delivery-loop role; Cloud play; RCON/git/edits |

Separation for one slice: **planner ≠ implementor ≠ reviewer ≠ auditor**. PM is not the default stand-in for those roles. **`qa`** is coordinator-dispatched like other subagents; **`player`** is the human primary play harness and may also be dispatched by the **LAN-host** coordinator for **`victory-run`** sessions (never Cloud).

## Required reading by role

### PM

1. [`../pm/AGENTS.md`](../pm/AGENTS.md) (including **Status report** when asked)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) (Harnesses: local retrieval + maximize/backport; cloud git-only)
3. open GitHub Issues (slices + `audit:`) + active `docs/plans/<n>-<slug>.md`
4. [`overview.md`](overview.md); issue board; root [`../AGENTS.md`](../AGENTS.md)

**Done when:** next step in the loop is assigned to the right role; docs match reality; upcoming PR scopes stay reviewable; new durable choices have `decisions/` pages (or cloud staging awaiting PM backport); the pinned `current-target.md` short-term target matches the milestones frontier + board; status-report requests follow [`../pm/AGENTS.md`](../pm/AGENTS.md#status-report) (live gather + fixed template).

### Consultant

1. Root [`../AGENTS.md`](../AGENTS.md) (agents do not merge — you do)
2. [`workflow.md`](workflow.md) (when to merge: after different-agent Verdict)
3. PR thread Verdict line (and formal App review state when present) + any blocking audit Issues the PM flags

**Done when:** you have merged, vetoed, or asked one clarifying question.

### Planner

1. [`../plan/AGENTS.md`](../plan/AGENTS.md)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) + [`architecture.md`](architecture.md) + GitHub Issues for the slice
3. Just-merged PR context + current `main`; **harness branch:** local → **read** ai-memory `decisions/` for the slice; cloud → git docs / Issues / staging only (never LAN memory tunnels)
4. Open `audit:` Issues the PM says are gates

**Done when:** `docs/plans/<n>-<slug>.md` is concrete, one reviewable PR, Issue `#n` has `active-plan` + Status `Todo`, handed to PM/auditor; play-touching slices include **Player skills** (updates or explicit N/A); any *new* architectural choice filed under `decisions/` (local) or staged Decision/Why/Consequences for PM backport (cloud). **No feature coding.**

### Auditor

1. [`../audit/AGENTS.md`](../audit/AGENTS.md)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) (**harness:** local read `decisions/`; cloud verify via git/staging/Issues; never write findings to memory)
3. Current `main` + active `docs/plans/<n>-<slug>.md`
4. Root [`../AGENTS.md`](../AGENTS.md) + relevant `docs/`

**Done when:** tree finding Issues (if any) filed + plan signoff posted on the **plan PR** (`gh pr review --approve` / `--request-changes` with `SIGNOFF` or `REQUEST CHANGES`, never a separate signoff Issue); play-touching plans/impls checked for **Player skills**; full-project audits also include skills coherence findings when assigned.

### Implementor

1. [`../implement/AGENTS.md`](../implement/AGENTS.md)
2. Signed `docs/plans/<n>-<slug>.md` + its plan PR review showing `Plan signoff: SIGNOFF`
3. Touched tool docs / [`architecture.md`](architecture.md); **harness branch:** local → **read** relevant `decisions/`; cloud → git/Issues only + stage *why* for PM ([`memory.md`](memory.md))

**Done when:** PR opened that matches the plan, docs updated for any behavior change, planned **Player skills** updates shipped in the same PR (or only the plan-named follow-up Issue), size still reviewable, handed to reviewer. **No merge.** Do not journal the impl into memory.

### Reviewer

1. [`../review/AGENTS.md`](../review/AGENTS.md)
2. `gh pr view` / `gh pr diff` for the assigned PR; confirm **Offline CI** is green when the PR touches Python suites ([`workflow.md`](workflow.md); [Offline CI vs live](operations.md#offline-ci-vs-live)) — do not re-run offline `unittest discover` by hand
3. Root [`../AGENTS.md`](../AGENTS.md) + docs for touched areas ([`memory.md`](memory.md): findings stay on the PR)

**Done when:** review posted with **Verdict** line (App formal state preferred; same-account `--comment` fallback if App secrets missing; draft-to-PM on harness write-deny); play-touching PRs checked for **Player skills** (updates or justified N/A / plan-named follow-up); summary back to PM. **No merge.**

## Shared obligations (all roles)

- **Everything in git** — work is not done until committed (and PRd when it is a change).
- **No merge** except the consultant.
- **No PII / no secrets** in git, Issues, PR text, outbound prompts, or ai-memory pages.
- **Channels:** PR review thread ≠ GitHub Issues (board/audit/signoff) ≠ ai-memory — see [`workflow.md`](workflow.md) and [`memory.md`](memory.md).
- **GitHub identity split:** author side = human / default `gh` (or Cursor); reviewer/auditor prefer `donotmakemistake[bot]` via [`../scripts/gh-app-token`](../scripts/gh-app-token). Missing App secrets → same-account Verdict/`gh` fallback. Harness write-deny → draft + hand to PM/local (no raw API bypass).
- **ai-memory:** follow [`memory.md`](memory.md) (local MCP vs cloud git-only; never LAN tunnels). **Commits:** conventional commits ([`process.md`](process.md#conventional-commits)). Durable **why** → `decisions/` (or cloud staging for PM backport); **how it works** → `docs/`; **board** → GitHub Issues.
- **Per-machine paths:** each role dir may have gitignored `repo-location` (see that dir’s `repo-location.example`).

### QA

1. [`../qa/instructions.md`](../qa/instructions.md)
2. Allowlist SoT [`../qa/opencode.jsonc`](../qa/opencode.jsonc); how-to [`../qa/README.md`](../qa/README.md)
3. Mission mode: open Issues labeled `qa` / named slice (**`per-feature`**, local or Cloud), **or** coordinator-dispatched step with `macro_target` / `target_milestone` (**`milestone-run`**, **LAN host only — never Cloud**)

**Done when:**
- **`per-feature`:** slice verified + stressed; findings filed (or clean handoff); stop. Fixture RCON spawn/give allowed for preconditions only.
- **`milestone-run` (LAN host only):** **one** chosen next available milestone on the path to `macro_target` verified **`status == "done"`** via `critic-check` + `get_milestones(id)` (fail closed on unknown id) or hard-blocked; mid-step friction Issues filed; `friction/`, `layouts/`, and `learnings/` updated in `qa` / `session1`; step summary handed back so the **coordinator** appends to the `milestone-runs/` page and dispatches a fresh QA worker for the next available milestone until `macro_target` is `done`. Do **not** write timing “Reached? yes” or `outcome: reached` without `get_milestones(id)` `status == "done"`. RCON is **verify-only** (read/probe gaps) — do **not** change world state with RCON.

**No merge.** Prefer `cd qa` for memory pin `qa` / `session1`.

### Player (human primary + LAN-only `victory-run` subagent)

1. [`../player/instructions.md`](../player/instructions.md)
2. [`../player/opencode.jsonc`](../player/opencode.jsonc) — local OpenCode only (`mode: all`, mirrored by [`.opencode/agents/player.md`](../.opencode/agents/player.md))

**Done when:**
- **Human primary (`cd player`):** the human’s completion-play session goal is met.
- **LAN-host `victory-run` (coordinator-dispatched — never Cloud; random world seed):** continuous play toward `victory` reaches `victory`, a hard blocker, or the coordinator’s budget limit; `player` runs its own **inner RSI loop** (`plans/` → build → live MCP measure → rate `1–5` / `keep`→`layouts/` / `revise` / `retire` in `player`/`session1`), files `player-feedback` Issues on real tool/skill bugs, and returns a concise run summary (including world seed) so the coordinator can run the **outer RSI loop** (measure → triage/PRs + memory hygiene → replay on a new random seed).

Not part of the delivery-role spawn table. **Zero RCON, zero git, zero file edits.**

## Where contracts live

```
pm/AGENTS.md                 # project manager (coordinator)
plan/AGENTS.md               # planner
implement/AGENTS.md          # implementor
review/AGENTS.md             # reviewer
audit/AGENTS.md              # auditor
qa/instructions.md           # qa playtest (allowlist: qa/opencode.jsonc)
player/instructions.md       # human primary + LAN-only victory-run player (allowlist: player/opencode.jsonc)
.opencode/agents/*.md        # OpenCode subagent wrappers (not contract SoT)
opencode.jsonc               # root coordinator subagent allowlist
.codex/config.toml           # Codex CLI project config and delegation settings
.codex/agents/*.toml         # Codex CLI custom delivery-role wrappers
.agents/skills               # symlink to skill-library/; no duplicate skill files
player/AGENTS.md             # Codex player entrypoint; loads player/instructions.md
player/.codex/config.toml    # player-local Factorio MCP
qa/AGENTS.md                 # Codex QA entrypoint; loads qa/instructions.md
qa/.codex/config.toml        # QA-local Factorio MCP
docs/workflow.md             # loop + invariants (auditable)
docs/roles.md                # this index
```

If a role file and `workflow.md` disagree, **fix `workflow.md` and fix the role file** in a docs PR (PM owns that consistency).
