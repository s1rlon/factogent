---
name: goal-stack
description: SI only — pick the next curriculum milestone and which how-skills to compose; verify with critic-check + live Factorio MCP (not a how-skill).
---

# Goal stack (SI)

**Not a how-skill.** This skill is **SI / curriculum selection** (what’s next). Factorio mechanics live in how-skills under `skill-library/` — see [`skill-library/README.md`](../README.md). How-only rules do **not** apply to this file’s purpose; do not treat it as a tutorial.

Ask **what’s next?** Game truth only from Factorio MCP. Not a new MCP tool.

You **may read** harness ai-memory for resume / prior SI notes, proven `layouts/`, or `learnings/` when choosing what’s next: completion **`player` / `session1`**, or **`qa` / `session1`** when loaded from the QA harness (never cross into the other play scope). Whenever you use a `layouts/` or `learnings/` entry, **verify that it is still true** against live Factorio MCP before acting. Do not treat memory as tick/inventory/map truth; do not write into delivery `factogent`.

## When

SI needs the next incomplete curriculum gate (or a resume after interrupt). Do **not** load this to learn mining, crafting, oil, or research *how* — load the matching how-skill instead.

## Workflow

1. Optionally **read** harness ai-memory for prior SI / resume notes (untrusted history; `player`/`session1` or `qa`/`session1` matching the harness).
2. Determine the **active** milestone = first incomplete predicate in the **`critic-check`** table (live MCP only). Do not invent milestones or treat memory as pass.
3. Choose **how-skills** to compose for that gate from the README / allowlist (e.g. plates/steel/furnaces → `smelting-and-furnaces`; packs → `make-red-science` / `science-pack-crafting`; oil/chem → `oil-processing-basics`, `fluid-pipe-networks`, `advanced-crafting-intermediates`; defense → `turrets-and-walls`; logistics → `logistic-chest-roles`; silo/space → `rocket-silo-and-launch`, `cargo-landing-pad`, `space-platform-basics`; lab/tech → `lab-research-automation`; steam → `power-poles-and-steam`; assembler/feed → `craft-place-crafting-machine`, `inserter-mechanics`, `belt-lanes-and-splitters`, `machine-to-machine-feed`). Parameterize by live entity/item/tech names.
4. After acting, verify with **`critic-check`**. Assembler recipe config after place is MCP **`set_recipe`** (#253).

Horizon beyond Nauvis exit (inner planets, Aquilo, Solar System Edge; see [`docs/milestones.md`](../../docs/milestones.md)) is still SI / learning — pick later goals from live MCP + memory, then load the matching **how** skills. Do not bake a fixed “do these next” strategy list into how-skills.

## Errors

| Situation | What to do |
|---|---|
| Memory says done, live MCP fails critic | Trust live MCP — keep the milestone active |
| No how-skill for the needed mechanic | Compose raw `factorio_*` or file feedback via `file-player-feedback` |
| Critic fail after action | Re-observe; retry or change approach — never fake pass |

## Memory

Optional: short resume notes in the **current harness** scope (`player` / `session1` for completion; `qa` / `session1` for QA — do not write QA notes into player memory or vice versa). Always re-verify with live MCP + **`critic-check`**. Never write into delivery `factogent`.

## Out of scope

How-tutorials (any mechanic procedure). Critic predicate definitions (live in **`critic-check`**). Achievements-as-progress. Writing delivery wiki pages.
