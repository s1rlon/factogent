---
name: critic-check
description: SI only — verify the active goal-stack milestone with live Factorio MCP `get_milestones` reads; never achievements or memory-as-pass (not a how-skill).
---

# Critic check (SI)

**Not a how-skill.** Companion to **`goal-stack`** for SI verification. Ask **did that work?** One MCP call against the square-1 quest DAG (#813): **`get_milestones`**. **Live Factorio MCP truth only** — never achievements, never memory-as-pass.

## When

SI (or a how-skill caller) needs a pass/fail on the **active** curriculum milestone from **`goal-stack`**.

## Workflow

1. Identify the milestone id under test (from SI / `goal-stack`; real square-1 ids like `spawn`, `mine-iron`, `steam-power`, `red-science-start`, `red-science-scaled`, `green-science-scaled` — never retired `*-automated` / held-item ids).
2. Call **`get_milestones(id="<quest>")`** (or `get_milestones(path_to="<quest>")` for the chain). The gate is the returned row’s **`status == "done"`**. Incomplete rows carry `progress` (0..1) + `missing[]` lines naming the exact unmet checks — act on those, not on impressions.
3. **Fail closed on unknown id:** the tool returns `isError: "unknown milestone"` — the gate does not pass; do not invent a predicate or fall back to a guess.
4. Science gates require **#818 produced+consumed** proof (an assembler actually making the pack AND labs burning it — hand-fed packs never count). That is evaluated inside `get_milestones`; no sampling windows, no manual snapshot assembly, no shell verifier.

| Situation | Reads | Pass |
|---|---|---|
| Any quest id | `get_milestones(id="<quest>")` | row `status == "done"` |
| Planning to a quest | `get_milestones(path_to="<quest>")` | chain rows all `done` when the target is reached |
| What’s next | `get_milestones(filter="available")` | `recommended` names the active quest |

## Errors

| Situation | What to do |
|---|---|
| Unknown milestone id | Fail closed (`isError: "unknown milestone"`) — do not invent a predicate |
| `status` available/locked with `missing[]` | Not done — address the `missing[]` lines; re-check |
| MCP read fails / RCON down | Not done — fix connectivity first; never pass on stale memory |

## Memory

Do **not** use memory as pass. Optional: store a false-positive trap in **`learnings/`** within the current harness scope (`player` / `session1` or `qa` / `session1`) after a live fail — and always verify any reused `learnings/` or `layouts/` entry against live MCP next time. Never write into delivery `factogent`.

## Out of scope

How-tutorials. Choosing what’s next (`goal-stack` / SI). Achievements. New MCP tools. Shell snapshot verifiers (retired with `critic/` in #814 — `get_milestones` is the only gate).