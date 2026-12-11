# Roadmap

High-level delivery map. **Live sequencing is on GitHub Issues** — do not keep open-Issue / priority tables here.

## Where to look (SoT)

| Concern | Source |
|---|---|
| Delivery board | GitHub Issues |
| Wave / phase | Issue **milestones** (`play-loop-mcp`, `player-model`, `remote-harnesses`, `standing`) |
| Workflow state | Issue **Status** (`Backlog` → `Todo` → `In progress` → `In review` → `Done`) |
| Order inside a wave | Priority **labels** (`P1`…`P6`, `parallel`, `consultant-gated`, `P-low`) |
| Active slice / plan | Issue label **`active-plan`** → `plans/<n>-<slug>.md` (lifecycle = Issue Status; no `next.md`, no status-only plan PRs) |
| Play-capability targets | [`milestones.md`](milestones.md) — 5-tier AI player ladder (distinct from GitHub delivery milestones) |

Agents: prefer `gh issue list` / milestone views over editing this file. Update this page only when **phase names or the north-star path** change — not on every triage.

## Phases (stable)

1. **`play-loop-mcp`** — Grow the local Factorio MCP + early play path through phase-0 red science (actions → world-state → mine-iron → burner skills → goal-stack/critic → red science).
2. **`player-model`** — Wire the local OpenCode player model (parallel to the play loop; no secrets/hostnames in git).
3. **`remote-harnesses`** — Cloud/remote delivery harnesses (Antigravity Remote Agents; Cursor Cloud already shipped).
4. **`standing`** — Consultant-gated and utilization work off the critical path (e.g. PII history, audit nits).

**Demo / validation host:** dedicated LAN Linux box (SSH; **Docker Compose only** — no host OS installs; concrete hostname **out of git**). Join-and-watch demos target that host (Compose stack still required). Broader final validation on the same host follows the local red-science path; schedule remaining host work via GitHub Issues.

## Kind labels

- `audit` — auditor findings / signoff threads (in addition to native Issue **Type**: Feature / Task / Bug).

In-repo `ISSUES.md` remains deprecated. This file is a map, not the backlog.
