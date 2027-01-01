# Workflow

**Canonical delivery loop** for factogent. Role files (`pm/`, `plan/`, `implement/`, `review/`, `audit/`) and `docs/process.md` must stay consistent with this document. Auditors treat **this file** as the process checklist for “are we following the workflow?”

**Who does what (index):** [`roles.md`](roles.md) — every role’s contract path, required reading, and done-when.

Binding rules still live in root [`../AGENTS.md`](../AGENTS.md).

**Delivery board:** GitHub Issues (slices, standing work, tree audit findings). Plan signoff lives on the **plan PR**.  
**Plans in git:** `docs/plans/<issue-number>-<slug>.md` — see [`plans/README.md`](plans/README.md).  
**Commits:** [conventional commits](process.md#conventional-commits).  
**Docs exception:** documentation / process / role-contract PRs **do not need a GitHub Issue** or plan signoff (still: focused PR → different-agent Verdict → consultant merge).

## Roles (who does what)

| Role | Contract | Job in this loop | OpenCode model dispatch |
|---|---|---|---|
| **PM** | [`../pm/AGENTS.md`](../pm/AGENTS.md) | Keeps docs current; sequences small reviewable PRs via **GitHub Issues**; orchestrates loop; triages audit/signoff Issues; answers **status reports** from live Issues/PRs/plans (see `pm/AGENTS.md`); does not merge | Wrapper pins `local/qwen4#xhigh`; pass `model` explicitly |
| **Consultant** | root `AGENTS.md` | Merges PRs; veto; environment access | — |
| **Planner** | [`../plan/AGENTS.md`](../plan/AGENTS.md) | After merge, writes `docs/plans/<n>-<slug>.md` for the next Issue (no feature coding) | Wrapper pins `local/qwen4#xhigh`; pass `model` explicitly |
| **Implementor** | [`../implement/AGENTS.md`](../implement/AGENTS.md) | Implements a plan only after auditor `SIGNOFF` | Wrapper pins `local/qwen4#xhigh`; pass `model` explicitly |
| **Reviewer** | [`../review/AGENTS.md`](../review/AGENTS.md) | Pre-merge PR-diff review on GitHub (incl. **Player skills** on play-touching PRs) | Wrapper pins `local/qwen4#xhigh`; pass `model` explicitly |
| **Auditor** | [`../audit/AGENTS.md`](../audit/AGENTS.md) | Post-merge: tree + next plan + skill gate; full-project skills coherence when assigned; tree findings on GitHub Issues; plan signoff on the plan PR | Wrapper pins `local/qwen4#xhigh`; pass `model` explicitly |

Separation: **PM ≠ default implementor** for a slice; **planner ≠ implementor**; **writer ≠ reviewer**; **planner ≠ auditor** (no self-signoff).

### OpenCode: spawn role = launch registered subagent

On the repo-root OpenCode coordinator session, **spawning a delivery/playtest role means launching the matching registered subagent** — not a generic `general`/`explore` child with a prompt convention.

| Subagent ID | Definition | Contract SoT (load first) |
|---|---|---|
| `pm` | [`.opencode/agents/pm.md`](../.opencode/agents/pm.md) | [`../pm/AGENTS.md`](../pm/AGENTS.md) |
| `planner` | [`.opencode/agents/planner.md`](../.opencode/agents/planner.md) | [`../plan/AGENTS.md`](../plan/AGENTS.md) |
| `auditor` | [`.opencode/agents/auditor.md`](../.opencode/agents/auditor.md) | [`../audit/AGENTS.md`](../audit/AGENTS.md) |
| `implementor` | [`.opencode/agents/implementor.md`](../.opencode/agents/implementor.md) | [`../implement/AGENTS.md`](../implement/AGENTS.md) |
| `reviewer` | [`.opencode/agents/reviewer.md`](../.opencode/agents/reviewer.md) | [`../review/AGENTS.md`](../review/AGENTS.md) |
| `qa` | [`.opencode/agents/qa.md`](../.opencode/agents/qa.md) | [`../qa/instructions.md`](../qa/instructions.md) (allowlist SoT: [`../qa/opencode.jsonc`](../qa/opencode.jsonc)) |
| `player` | [`.opencode/agents/player.md`](../.opencode/agents/player.md) | [`../player/instructions.md`](../player/instructions.md) (allowlist SoT: [`../player/opencode.jsonc`](../player/opencode.jsonc); **LAN host only — never Cloud**) |

Root [`../opencode.jsonc`](../opencode.jsonc) **deny-by-default** for `subagent`, then allows only those IDs. Each agent file sets mechanical permissions (no `gh pr merge` / push to `main` — including bare forms like `git push origin main`, not only `… main *`; reviewer/auditor edit-denied; `qa` and `player` deny-`*` + Factorio allowlist, with `player` having zero RCON/git/edit; `pm` re-allows the role IDs so a PM child can dispatch). Each wrapper also pins `model: local/qwen4#xhigh` (the fox provider, xhigh tier): OpenCode subagents **inherit the parent session's model when none is configured**, so without the pin a model-less dispatch silently lands on the dispatcher's provider; with it, fox/xhigh is the default. Machine-identifying provider IDs never enter git — same rule as checkout paths (gitignored `repo-location`); fallback-provider routing lives in LAN ai-memory, not the repo. **Do not duplicate** role contracts into the agent Markdown bodies — `*/AGENTS.md`, `qa/instructions.md`, and `player/instructions.md` stay SoT.

**Root MCP tradeoff:** root `opencode.jsonc` also attaches Factorio MCP + `skill-library` so **root-launched `qa`** and **LAN-only `player` `victory-run` sessions** can play without changing cwd. The coordinator session **denies `factorio_*` play tools** but **allows `factorio_ping`** so the PM can smoke MCP/mod versions (and see `mcp_version` even when RCON is down — [#335](https://github.com/s1rlon/factogent/issues/335)). Only `qa` and `player` re-allow full `factorio_*` (last match wins). Cloud sessions must **never** dispatch `player`.

**`player`** stays the **human-launched primary** play harness (`cd player && opencode`), and uses `mode: all` so the **LAN-host** coordinator can also dispatch it for **`victory-run`** sessions (random world seed, continuous play targeting `victory`) in a **two-tier RSI loop**:
1. **Inner RSI loop (player self-directed, no coordinator involvement):** before building a major block/layout, `player` logs a plan with expected effectiveness (`plans/<slug>.md` in `player` / `session1`), builds it, later measures actual throughput/stalls via live MCP (`get_production_stats`, `get_factory_overview`/`get_entity`/`trace_network`, `tick` delta), and rates it (`1–5`, `keep` → `layouts/`, `revise`, or `retire`).
2. **Outer RSI loop (coordinator-led, between runs):** Play continuous toward `victory` → Measure (`get_milestones`, `run-monitor`, `player-feedback` Issues, player's rated `plans/`/`layouts/`) → Improve (triage Issues into PRs for MCP/skills/milestones/instructions + sweep stale `player` / `session1` memory) → Replay.

**Victory-run series protocol (macro 4h budget, bounded 30–45 min context shifts, `handoffs/latest.md`, consumed SPM):** a `victory-run` series uses a **macro session-length budget**, default **4h** (wall time ≈ ticks/216000 per hour at ~60 UPS, so 4h ≈ 864k ticks). That budget is split into **bounded context shifts** — default **30–45 min** wall time per child `player` session, or ~3–4 milestones — on the **same save/seed**. Each shift is framed as a **shift on an ongoing world**, **not** a run/world-end wipe. The player should expect later shifts to continue on the **same map and factory** toward Space Age `victory`, so investing in durable automation always has positive ROI and there is no incentive for end-of-world dry-grid or hand-craft sprints. **Primary success metric:** sustained **consumed Science Per Minute (SPM)** across unlocked pack tiers (`get_production_stats` `consumed_per_sec * 60`) and **continuous 24/7 research progression** — milestones are progress checkpoints, not the scoreboard. Mission shape: "play continuously toward `victory` on this ongoing map; keep research running 24/7 and grow sustained consumed SPM; stop at this context-shift budget or hard blocker; leave research queued and update `handoffs/latest.md` in `player` / `session1` (seed, tick-at-stop, consumed SPM by tier, active tech/highest milestone, key zone coords, active plan/layout ratings, next expansion) before cutoff." **Hybrid stop & continuation:** the player knows the shift budget (so plans respect it and handoffs get written), and the coordinator **injects a hard stop at T_shift+shift_budget** (one-shot timer → follow-up channel into the child session; wall clock is authoritative — the player does not reliably count it itself). When a child returns or exits early (e.g. context compaction) and macro budget remains, the coordinator dispatches a **fresh `player`** on the **same save/seed** (`resume_world: true`) so it starts with a clean context, reads `handoffs/latest.md` plus live `get_factory_overview` + `get_milestones`, and continues. Never wipe between shifts. Between series runs: fresh random-seed world when starting a new benchmark (`FACTOGENT_PLAY=1`; series wipes consultant-approved) → dispatch shifts → inner RSI → injected shift stop → `handoffs/latest.md` → outer loop (measure by consumed SPM by pack tier + research uptime + ladder position + layout ratings → improve → replay or continue). **Run 1 is calibration:** its sustained consumed SPM and ladder position are the floor later runs must beat. SoT for play: [`../player/instructions.md`](../player/instructions.md). Coordinator dispatch: [`../pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md).

**`qa`** remains a **coordinator-dispatched playtest subagent** (not a peer primary of `player`). All seven wrappers pin `model: local/qwen4#xhigh`; a `subagent()` dispatch without `model` inherits the parent session's model, so always pass `model` explicitly. Root-launched `qa` and `player` subagents must pass their explicit ai-memory scopes (`qa` / `session1` and `player` / `session1`) on every `ai-memory_*` call so writes do not land in delivery `default` / `factogent`.

### Codex CLI

Codex CLI uses the same role contracts rather than maintaining a second set of instructions. Root `.codex/config.toml` enables custom agents in `.codex/agents/` and limits the session to one spawned agent at a time. The `planner` agent requests high reasoning effort; select a stronger model when spawning it if the session model is not suitable.

The root Codex Factorio MCP entry is disabled by default, keeping ordinary delivery sessions and Cloud sessions detached from gameplay tools. For coordinator-dispatched QA, start a local root session with `codex -c mcp_servers.factorio.enabled=true`, then spawn the registered `qa` agent; it inherits the parent MCP setup. Do not use that override for generic delivery or Cloud completion play. Start `codex` from `player/` for local completion play. A standalone `qa/` entrypoint is also available. Codex reads the existing `skill-library/` through `.agents/skills`, a symlink, so there is one copy of every skill.

## End-to-end loop

```text
┌─────────────────────────────────────────────────────────────────┐
│  1. Implement feature (only with prior Plan signoff: SIGNOFF)   │
│  2. Open PR (conventional commits; references #issue)         │
│  3. Different agent reviews → Verdict on PR                     │
│  4. Consultant merges to main                                   │
│  5. Planner opens plan PR (docs/plans/<n>-<slug>.md)            │
│  6. Auditor checks main + plan → tree Issues (if any)           │
│  7. Auditor reviews plan PR: SIGNOFF (approve) | REQUEST CHANGES│
│  8. If REQUEST CHANGES → planner revises → re-audit             │
│  9. If SIGNOFF (and plan PR merged) → goto 1 (implementor)      │
└─────────────────────────────────────────────────────────────────┘
```

### Step detail

1. **Implement** the signed plan on a feature branch (`implement/AGENTS.md`). Scope changes require the **planner** to update `docs/plans/<n>-<slug>.md` and a **new** auditor `SIGNOFF` before continuing.
2. **Open a PR** referencing the GitHub Issue **for feature/product slices**. Docs/process-only PRs skip the Issue. Everything in git; unfinished work is not done until committed. Use conventional commit messages.
3. **Review (pre-merge).** A different agent loads `review/AGENTS.md`, inspects the diff, and posts a review with an explicit **Verdict** line (`APPROVE` / `COMMENT` / `REQUEST CHANGES`). Check **Offline CI** ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) for `factorio-mcp` / `world-state` — do **not** re-run those offline discovers by hand when the check is green. CI still does **not** replace that Verdict or consultant merge ([Offline CI vs live](operations.md#offline-ci-vs-live)). For **play-touching** PRs, also check **Player skills** updates landed (or justified N/A / plan-named follow-up) — [`../review/AGENTS.md`](../review/AGENTS.md).
   - **App mode (default):** reviewer (and auditor writes) act as `donotmakemistake[bot]` via `GH_TOKEN="$(scripts/gh-app-token)"`, so `--approve` / `--request-changes` are real review states. Prefer App over PAT whenever App secrets exist (local `.secrets/` or Cloud `DONOTMAKEMISTAKE_*` — [`cursor-cloud.md`](cursor-cloud.md)).
   - **Same-account fallback:** if App credentials are missing, author and reviewer/auditor share one GitHub account — use `gh pr review --comment`; the Verdict / `Plan signoff` line is authoritative for the consultant.
   - **Harness write-deny:** if the session forbids `gh` writes, draft the body and hand it to the PM/local session — do **not** bypass with the raw GitHub API.
4. **Consultant merges.** Agents never merge (`gh pr merge`, push to `main`, etc.).
5. **Next plan.** After merge, the **planner** opens a plan PR with `docs/plans/<issue-number>-<slug>.md` for the next open slice Issue (`plan/AGENTS.md`). **Launch the registered `planner` subagent**; its wrapper pins `local/qwen4#xhigh`, and a model-less dispatch inherits the parent session's model, so pass `model` explicitly. **No feature coding** in the planning session. The PM ensures the plan is a **reviewably small PR** (aim under 2000 lines net, CI-enforced; **5000+ line dumps are unacceptable** — split). Plans should also respect **module shape** (no megafiles; domain modules — [`architecture.md`](architecture.md#code-structure-module-shape)), not only the line budget.
6. **Audit (post-merge).** A different harness/agent **launches the registered `auditor` subagent** (loads `audit/AGENTS.md`) and checks:
   - **Current step:** whole tree on `main` (incl. skill updates for play-touching merges).
   - **Next plan:** the active `docs/plans/<n>-<slug>.md` on the plan PR (concrete, one slice, feasible; tied to its GitHub Issue; **Player skills** or N/A when play-touching).
   - **Full project audit (when assigned):** also run a full-stack **player skills coherence** pass and file findings as Issues (`audit/AGENTS.md` § C).
7. **Tree findings on Issues; plan signoff on the plan PR.** Auditor files any distinct tree findings as GitHub Issues (`audit: …`) and posts **plan signoff** on the **plan PR** via `gh pr review <plan-pr> --approve | --request-changes` (same-account `--comment` fallback if App secrets missing) — never creating a separate `audit: plan signoff` Issue — with:
   - **Tree verdict:** `PASS` | `PASS WITH NITS` | `FAIL`
   - **Plan signoff:** `SIGNOFF` | `REQUEST CHANGES`
8. **Gate.** **`Plan signoff: SIGNOFF` on the plan PR is required before implementation.** `REQUEST CHANGES` → planner revises → re-audit.
9. Repeat.

## Channels (do not mix)

| Channel | Used for |
|---|---|
| **GitHub Issues** | Delivery board (slices), tree audit findings |
| **PR review thread** (`gh pr review`) | Pre-merge diff findings + Verdict; **plan PR signoff (`SIGNOFF` / `REQUEST CHANGES`)** |
| **`docs/plans/<n>-<slug>.md`** | Implementation plan body (in git; authored by planner; numbered by Issue) |
| **PM status report (chat)** | Consultant-triggered executive snapshot — live from Issues/PRs/plans + current short-term target (pinned ai-memory `current-target.md`); format in [`../pm/AGENTS.md`](../pm/AGENTS.md#status-report). Grok `/next-steps` runs the same gather then recommends the next role/action |
| **`docs/roadmap.md`** | Stable phase map only — live order is Issues (milestones / Status / labels) |
| **ai-memory `decisions/`** | Why choices were made — see [`memory.md`](memory.md) |
| **`ISSUES.md`** | **Deprecated** — do not use for new work |

## Invariants (audit these)

- [ ] Delivery slices and tree audit findings use **GitHub Issues**; plans are `docs/plans/<n>-<slug>.md` and signoff lives on the **plan PR**.
- [ ] **Docs/process PRs** may land without an Issue; they still need different-agent Verdict + consultant merge.
- [ ] Commits on feature work follow conventional commit types (`feat`, `fix`, `docs`, …).
- [ ] Planner and implementor are separate roles.
- [ ] OpenCode dispatches pass `model` explicitly; role wrappers pin `local/qwen4#xhigh`.
- [ ] Docs match claimed behavior.
- [ ] PM keeps the pinned ai-memory page `current-target.md` (current short-term target) truthful as the `docs/milestones.md` frontier moves; status reports quote it.
- [ ] Planned/landed PRs stay **reviewably small** (no ~5000+ line dumps).
- [ ] New code keeps **module shape**: no catch-all megafiles; domain modules + helpers ([`architecture.md`](architecture.md#code-structure-module-shape)).
- [ ] No feature implementation without **`Plan signoff: SIGNOFF`** for that issue’s plan file.
- [ ] Every feature PR has a **different-agent** review with an explicit Verdict before consultant merge.
- [ ] Agents did not merge to `main`.
- [ ] Role contracts still match this document.
- [ ] Plans/PRs that change gameplay / MCP / mod APIs / player harness / player-facing mechanics include **Player skills** updates (or explicit N/A / a plan-named follow-up Issue); skills stay how-only and surface-agnostic for shared mechanics (`plan/AGENTS.md`, `implement/AGENTS.md`, `review/AGENTS.md`, `audit/AGENTS.md`).
- [ ] Reviewers enforce that skill gate on play-touching PRs; auditors enforce it on plans/impl and, on full project audits, run skills coherence (structure / how-only / surface split / allowlist-README-harness) filing Issues.
- [ ] OpenCode root spawns use registered subagents (`pm` / `planner` / `auditor` / `implementor` / `reviewer` / `qa` / `player`); `player` is the human primary and may also be LAN-host dispatched for `victory-run` (never Cloud); contracts stay in `*/AGENTS.md` / `qa/instructions.md` / `player/instructions.md` (no duplication in `.opencode/agents/*.md`).
- [ ] No PII/secrets in plans, issues, PR text, or the tree.

## Bootstrap / first slice

Shipped so far (no-LLM MCP play loop): mine-iron ([#8](https://github.com/s1rlon/factogent/issues/8) / [#88](https://github.com/s1rlon/factogent/pull/88)), move + join-and-watch move/mine, freeplay starter inventory ([#102](https://github.com/s1rlon/factogent/issues/102)), `get_craft_queue` ([#106](https://github.com/s1rlon/factogent/issues/106)), and the **Docker Compose LAN join-and-watch stack** ([#116](https://github.com/s1rlon/factogent/issues/116) / PR [#129](https://github.com/s1rlon/factogent/pull/129)) — live-verified on the demo host (watchable move+mine plus MCP craft/place).

**The active slice is always whatever `gh issue list --state open --label active-plan` returns** — do not hard-code a slice number or a "no active-plan" claim here (that drifts). When no open Issue carries `active-plan`, there is no sequenced slice in flight and the PM nominates the next one (planner writes its `docs/plans/<n>-<slug>.md`, then auditor signoff).

**Parallel plans:** at most **one** Issue carries `active-plan` — the single sequenced play-loop slice. Issues labelled **`parallel`** (standing infra/process work, e.g. release CI or review tooling) may be planned, signed off, and implemented independently **without** occupying the `active-plan` slot; find them via their plan file `docs/plans/<n>-*.md` and the **`Plan signoff` review on their plan PR** (never a separate signoff Issue — step 7), not the `active-plan` lookup.

**No `SIGNOFF` → no feature implementation.** Docs/process PRs are outside that gate.

## Related docs

| Doc | Role |
|---|---|
| [`roles.md`](roles.md) | Role index, required reading, done-when |
| [`process.md`](process.md) | Conventional commits, Issues board, privacy |
| [`plans/README.md`](plans/README.md) | Plan file naming |
| [`roadmap.md`](roadmap.md) | Stable phase map (milestones); not the live backlog |
| [`memory.md`](memory.md) | ai-memory write/read matrix |
| [`overview.md`](overview.md) | North star and repo map |
| [`architecture.md`](architecture.md) | Technical shape the plans must respect |
