---
name: critic-check
description: SI only — verify the active goal-stack milestone with live Factorio MCP reads; never achievements or memory-as-pass (not a how-skill).
---

# Critic check (SI)

**Not a how-skill.** Companion to **`goal-stack`** for SI verification. Ask **did that work?** Mirrors `critic/` predicates. **Live Factorio MCP predicates only** — never achievements, never memory-as-pass. Call only the MCP tools needed.

## When

SI (or a how-skill caller) needs a pass/fail on the **active** curriculum milestone from **`goal-stack`**.

## Workflow

1. Identify the milestone id under test (from SI / `goal-stack`).
2. Run the matching live reads below — no memory short-circuit. Charted remote **`get_entity_inventory`** is enough to poll machine inventories (including other surfaces when charted); no need to stand next to every machine. For `logistic-science-automated`, also assemble the 60 s sampling window (`samples`: ≥4 samples, span ≥60 s, gaps ≤20 s; each sample carries `t`, `observe`, `entity_inventories`, `research`, and the `flow_output` rate channel — the target pack's flow-stat **output** counter).
3. **Execute the verifier** — build the snapshot JSON from the listed reads and run `python3 critic/verify_milestone.py <id> '<snapshot-json>'` (harness cwd variants `python3 ../critic/verify_milestone.py *` are allowlisted). The verdict is the script's `ok` + `detail`; the table below is the read-list guide only, never the gate. Unknown id → the script fails closed.

| Milestone | Reads | Pass |
|---|---|---|
| `agent-alive` | `get_state` | agent present |
| `iron-ore-in-hand-or-sight` | `get_inventory` / `observe` / `observe_counts` | ore held or in sight |
| `burner-machines-placed` | `observe` / `observe_counts` (+ optional `get_entity_inventory`) | player drill **and** furnace |
| `iron-plates-held` | `get_inventory` | ≥1 `iron-plate` |
| `copper-ore-in-hand-or-sight` | `get_inventory` / `observe` / `observe_counts` | copper ore held or in sight |
| `copper-plates-held` | `get_inventory` | ≥1 `copper-plate` |
| `automation-science-held` | `get_inventory` | ≥1 `automation-science-pack` |
| `lab-placed` | `observe` / `observe_counts` | player-force `lab` (not ghost) |
| `automation-researched` | `get_research` | technology `automation` `researched=true` |
| `assembling-machine-held` | `get_inventory` | ≥1 `assembling-machine-1` |
| `assembling-machine-placed` | `observe` / `observe_counts` | player-force `assembling-machine-1` (not ghost) |
| `steam-power-online` | `observe` / `observe_counts` (+ optional `get_entity_inventory`) | player-force `offshore-pump`, `boiler`, `steam-engine`, electric pole + `status == "working"` or `steam` in `fluidboxes` |
| `assembler-producing` | `observe` / `observe_counts` (+ `get_entity_inventory`) | player-force assembling machine (`status` not `no_recipe`/`no_power`) + inserter + `status` in `working`/`full_output` or non-empty `output` |
| `red-science-automated` | `observe` / `observe_counts` / `get_entity_inventory` / `get_research` | configured assembling machine + belt + inserter + powered `lab` + live flow (`lab` `working`, `automation-science-pack` in assembler `output`/lab `input`, or `research_progress > 0`) |
| `logistic-science-automated` | `observe` / `observe_counts` / `get_entity_inventory` / `get_research` + 60 s `samples` window | configured assembler + belt + inserter + **same** powered lab (position/unit_number bound) **AND** that lab sustains ≥60 s continuous operation (≥4 samples, span ≥60 s: target pack present in the lab's pack inventory **AND** non-zero research rate — flow-stat output-counter Δ>0 across the window, per-interval movement preferred with one-sample restock tolerance — powered throughout) **AND** current research requires the target pack (non-empty `science_cost.ingredients` incl. the pack; the pack's own unlock tech does NOT count — it costs red) |
| `steel-smelting-online` | `observe` / `observe_counts` / `get_entity_inventory` | active `boiler` (not `no_fuel`/`no_fluid`) + inserter + active furnace (not `no_power`/`no_fuel`) + `steel-plate` in furnace `output` |
| `chemical-science-automated` | `observe` / `observe_counts` / `get_entity_inventory` / `get_research` | `pumpjack` + `oil-refinery` + `chemical-plant` (live `working`/fluidbox) + configured assembler + powered `lab` + `chemical-science-pack` in assembler `output`/lab `input` or blue-pack tech active/researched |
| `defense-automated` | `observe` / `observe_counts` | player-force `stone-wall`/`gate` + automated turret (`gun-turret` + inserter, powered `laser-turret`, or fueled/working `flamethrower-turret`) |
| `robotics-online` | `observe` / `observe_counts` / `get_entity_inventory` | powered `roboport` + `construction-robot` in world or machine/chest `output` (not character hand) + configured mall assembler with inserter or logistic chest |
| `rocket-silo-active` | `observe` / `get_entity_inventory` | powered player-force `rocket-silo` (`status != "no_power"`) with `status == "working"` or rocket-part ingredient (`processing-unit` / `low-density-structure` / `rocket-fuel`) in `input` |
| `space-science-online` | `get_state` / `observe` / `observe_counts` / `get_entity_inventory` / `get_research` | player-force `space-platform-hub` or `get_state.surface_count >= 2` + `space-science-pack` in `lab` `input` / container `output` or white-science tech active/researched |

## Errors

| Situation | What to do |
|---|---|
| Ghost / enemy-force entity | Fail — does not count |
| Unknown milestone id | Fail closed — do not invent a predicate |
| Partial inventory / capped `get_state` snippet | Prefer full `get_inventory` / targeted observe |

## Memory

Do **not** use memory as pass. Optional: store a false-positive trap in **`learnings/`** within the current harness scope (`player` / `session1` or `qa` / `session1`) after a live fail — and always verify any reused `learnings/` or `layouts/` entry against live MCP next time. Never write into delivery `factogent`.

## Out of scope

How-tutorials. Choosing what’s next (`goal-stack` / SI). Achievements. New MCP tools.
