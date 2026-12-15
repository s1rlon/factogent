# Staging: Coordinator-led LAN-only QA `milestone-run` workflow

> **Cloud staging note (for PM backport to `ai-memory` `decisions/coordinator-led-milestone-run.md`):** Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`. Backport this decision into `default` / `factogent` `decisions/` on the next local PM session.

## Decision (consultant, 2026-12-15)

1. **`milestone-run` is now a coordinator-led, one-milestone-per-dispatch loop:**
   - The human gives a macro target milestone (e.g. `blue-science-scaled` or `rocket-silo`) to the **coordinator**.
   - The coordinator prepares a fresh world once (Step 1: `fresh_world: true`; Steps 2+: `resume_world: true`), initializes the `milestone-runs/` recap page in `qa` / `session1` ai-memory, and dispatches a **fresh `qa` subagent** for **one** next available milestone on the path via `get_milestones` (preferring `recommended`).
   - Each `qa` worker completes that single milestone honestly (MCP-only play, verify-only RCON), files friction Issues + `friction/`/`layouts/`/`learnings/` in `qa` / `session1`, verifies `status == "done"` via `get_milestones(id=<chosen>)`, stops, and reports back.
   - The coordinator appends the completed step to `milestone-runs/` and dispatches the next fresh `qa` worker until `macro_target` returns `status == "done"` (or hard-blocked).
2. **`milestone-run` is LAN-host only (never Cloud):**
   - Requires both the LAN Factorio server and LAN `ai-memory` (`qa` / `session1`).
   - Cloud QA (`.cursor/environment.json`, in-VM localhost RCON) is **`per-feature` only**.

## Why

- Handing a single QA worker a distant macro goal (like `rocket-silo`) caused long sessions where the worker got distracted, compacted/lost context, and dropped mid-run friction and feedback.
- With the square-1 bite-sized quest DAG (`#813`/`#814`) exposed via `get_milestones`, scoping each QA dispatch to **one** available milestone keeps every worker's context fresh, guarantees friction/learnings are captured after every step, and lets the coordinator track overall macro progress cleanly.

## Compatibility with prior decisions

- **`decisions/qa-milestone-run-automation-steering.md` (#690) remains in force:** automation steering, the "**Beat the clock**" wall-time benchmark (now tracked per-milestone and end-to-end on the coordinator-maintained `milestone-runs/` page), and **coordinator budget exhausted** as a valid stop condition are all preserved — not superseded.
