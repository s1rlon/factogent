# Plan: Player steady-state reading rule (full output vs empty input)

**GitHub issue:** [#1010](https://github.com/s1rlon/factogent/issues/1010)
**After merge:** [#1011](https://github.com/s1rlon/factogent/pull/1011) @ `d4ce3a9` on `main`
**Related:** [#1000](https://github.com/s1rlon/factogent/issues/1000) slim `player/instructions.md` ceiling **≤ 12,000 B**; [#998](https://github.com/s1rlon/factogent/issues/998) miner drop cases; [#822](https://github.com/s1rlon/factogent/issues/822) `get_factory_overview.problems`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#1010](https://github.com/s1rlon/factogent/issues/1010) the sole `active-plan`.** No other open Issue currently carries that label. Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**. This planning PR does **not** edit `player/instructions.md`.

| Queue | Role |
|---|---|
| **#1010 (this plan)** | Add the consultant steady-state reading rule to `player/instructions.md` |
| [#1000](https://github.com/s1rlon/factogent/issues/1000) | **Shipped** slim budgets — stay inside them; do not raise the 12,000 B ceiling |
| Open `audit:` Issues | Non-gating for this slice |

## Goal

Victory-run players currently treat a healthy overproducing factory as failure: full boiler fuel, a backed-up coal belt, and idle drills with a full destination get labeled “not fully healthy,” then the player falls back to hand loops. Done means `player/instructions.md` teaches the consultant reading rule in compact form, still ≤ **12,000 B**, so idle-full / demand-capped lines stay automation, and empty-input / underproduction is the actual problem to fix. **Agents do not merge.**

## Consultant rule (binding intent)

Put this rule in the plan and in the later implement rewrite, in the consultant’s words of intent:

- A factory with **full output** is usually not a problem, including output onto a **full belt**.
- A factory with **empty input** is a problem: not enough production to keep stuff flowing.
- **Overproducing is fine. Underproducing is inefficient.**
- The player must **not** treat idle-full / demand-capped lines as failure and fall back to hand loops.

This later consultant intent is the SoT for the implement rewrite. Issue [#1010](https://github.com/s1rlon/factogent/issues/1010) asked to treat assembler `full_output` as a consumer-side alarm. Do **not** copy that `full_output`-as-alarm line into `player/instructions.md`. Full output, including a full output belt, is usually healthy demand-capping / overproduction.

## Today on `main` (`d4ce3a9`)

| Surface | Size / behavior |
|---|---|
| `player/instructions.md` | **10,460 B** / **≤ 12,000 B** (#1000 `TestStaticPromptBudgets`); **1,540 B** headroom |
| `player/instructions.md` content | Automation, post-red-science no-hand-logistics, optimized builds, consumed SPM; **no** idle-full / full-output reading rule |
| `get_factory_overview` | Counts `full_output` in zone `problems` with `no_ingredients` / `item_ingredient_shortage` / `no_fuel` ([`factory_overview.lua`](../../factorio-api/mod/factogent-api/factory_overview.lua)) |
| How-skills | Teach mechanics (`waiting_for_space_in_destination`, full slot, belt drop). Some stall tables still say “output jammed” / “backed-up output” as a how-to-check, not as SI strategy |
| Engine status names | Factorio 2.1 [`defines.entity_status`](https://lua-api.factorio.com/latest/defines.html#defines.entity_status): `full_output` (crafting machines, boilers, burner energy sources, reactors); `waiting_for_space_in_destination` (inserters, mining drills, vector-to-place crafters); empty-input family includes `no_fuel`, `no_ingredients`, `item_ingredient_shortage`, `fluid_ingredient_shortage`, `missing_science_packs`, `waiting_for_source_items` |

## In scope

One reviewable implement PR after `SIGNOFF` (~40–120 net lines):

1. **`player/instructions.md`** — add the consultant rule once, preferably in **Goal** next to the automation / optimized-build / consumed-SPM material (do not also duplicate it under Rules). Keep the file **≤ 12,000 B**. If the add would exceed the ceiling, tighten existing prose; do **not** drop #1000 post-red-science retain items, compounding, RSI, `wait`, or #999 shift-handoff rules, and do **not** raise the ceiling.
2. **`factorio-mcp/test_offline.py`** — extend `TestStaticPromptBudgets` with an offline contract check that slimmed `player/instructions.md` still carries the consultant rule’s load-bearing phrases (see Done when). Keep the existing 12,000 B ceiling and the #1000 post-red-science pin.

Recommended concise wording (equivalent shorter phrasing is allowed if every consultant bullet and the no-hand-loop ban survive; this block is **~936 B**, which fits in the **1,540 B** headroom):

> **Steady-state reading:** A factory with **full output** is usually not a problem, including output onto a full belt (`full_output`; drill/inserter `waiting_for_space_in_destination`). Idle because the destination is full, and demand-capped slots (full boiler fuel), are healthy overproduction. A factory with **empty input** is a problem: not enough production to keep stuff flowing (`no_fuel`, `no_ingredients`, `item_ingredient_shortage`, `fluid_ingredient_shortage`, `missing_science_packs`, `waiting_for_source_items`). Overproducing is fine. Underproducing is inefficient. Do not treat idle-full or demand-capped lines as failure, and do not fall back to hand loops. `get_factory_overview` may still count `full_output` in `problems`; that tally is not a world-health fail. Measure consumption with `get_production_stats` before declaring a stall. Bootstrap ground-drop with no receiver stays a setup miss, not this healthy case.

Keep these distinctions in the implement wording, even if the sentences are shorter:

- **Healthy:** destination / belt / chest / fuel slot full; drills or inserters idle or `waiting_for_space_in_destination` because downstream is full; assembler/furnace `full_output` because the output belt or consumer is full. Boiler fuel slot full is demand-capped. Buffered stockpiles are not a crisis.
- **Problem:** empty input on the consuming machine — not enough upstream production to keep stuff flowing. Fix that first. Consumed SPM (`get_production_stats`) is the scoreboard, not “every machine is `working`.”
- **Not this rule:** a drill dropping **one** ore on the ground with **no receiver** is still the #998 bootstrap / setup miss taught by how-skills (`pickup_items`). That is not healthy overproduction.
- **Power / recipe / research** faults (`no_power`, `no_recipe`, `no_research_in_progress`, …) stay separate live-state problems. This slice only stops the player from treating full-output idle as failure.

## Out of scope

- Editing `player/instructions.md` in **this** plan PR.
- Raising any #1000 byte ceiling, trimming MCP `TOOLS` / `SERVER_INSTRUCTIONS`, or slimming other skills.
- Changing `get_factory_overview` `PROBLEM_STATUSES`, observe status maps, Lua, or MCP schemas. Tool `problems.full_output` stays a status tally; the player contract teaches how to **read** it.
- Copying the SI reading rule into `skill-library/` how-skills, `qa/instructions.md`, or MCP tool descriptions.
- Live `victory-run` / LAN play (Cloud never runs `player`).
- Reclassifying #998 ground-drop stalls as healthy full output.

## Player skills

**N/A — the slice adds an SI / Goal reading rule in `player/instructions.md`, not a mechanic how-skill.** How-skills stay how-only ([`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md)). Do not add a skill ID, do not edit `player/opencode.jsonc` / `qa/opencode.jsonc` / `skill-library/README.md`, and do not copy the consultant strategy into `setup-mining-drill`, `coordinates-and-terrain`, `machine-to-machine-feed`, or other how-skills. Those skills keep teaching drop/status mechanics; they must not gain “treat full output as failure” or “treat full output as success” strategy.

## Steps

1. After auditor **`SIGNOFF`**, sync to `origin/main` and remeasure `player/instructions.md` size (plan baseline **10,460 B** @ `d4ce3a9`).
2. Add the consultant steady-state reading rule to `player/instructions.md` in compact form, once, in Goal. Keep every existing behavioral retain item. Stay **≤ 12,000 B**.
3. Add the offline phrase pin in `factorio-mcp/test_offline.py` (`TestStaticPromptBudgets`). Do not loosen the 12,000 B assert.
4. Confirm `skill-library/`, MCP schemas, and `factorio-api/mod/` have zero diff. Offline CI green.

## Done when

- [ ] `player/instructions.md` ≤ **12,000 B** and still contains the #1000 post-red-science retain items (`initial red-science phase` or `red-science phase`, `by hand`, `super unoptimal`, `electric miners`, `belts`, `inserters`, `manual fueling`).
- [ ] `player/instructions.md` states the consultant rule in compact form: **full output** is usually not a problem, including output onto a **full belt**; **empty input** is a problem (not enough production to keep stuff flowing); **overproducing is fine**; **underproducing is inefficient**; idle-full / demand-capped lines are **not** failure and must **not** trigger a **hand loop**.
- [ ] The player prompt does **not** tell the player that assembler `full_output` is an alarm to fix first.
- [ ] `factorio-mcp/test_offline.py` still asserts `player/instructions.md` ≤ 12,000 B, and adds an offline contract check that the file contains at least: `full output`, `full belt`, `empty input`, `Overproducing`, `Underproducing`, and `hand loop` (or `hand loops`).
- [ ] No `skill-library/` change; Player skills **N/A** holds. No MCP / Lua / `qa/instructions.md` change.
- [ ] **Offline CI green** ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)). Live / `FACTOGENT_LIVE` / join-and-watch: **not required** (static player-prompt + offline pin only). Optional post-merge LAN `victory-run` check is coordinator-owned.
- [ ] Issue **#1010** sole **`active-plan`**; auditor **`SIGNOFF`** consumed before coding. Implement PR references `#1010`.

## Risks / open questions

- **Issue vs consultant `full_output`:** #1010 listed `full_output` as a consumer-side alarm. The consultant rule in this plan supersedes that for the player prompt. Mitigation: implement from the consultant bullets; reviewer rejects any “`full_output` is an alarm” sentence.
- **Byte headroom:** 1,540 B on `d4ce3a9`. The recommended block is ~936 B. Mitigation: one compact Goal paragraph; if `main` grows the prompt before implement, tighten existing prose without dropping retain items or raising 12,000 B.
- **How-skill stall tables:** phrases like “output jammed” remain how-to-observe mechanics. Mitigation: Player skills N/A; do not rewrite skills in this slice. If a later play run shows a skill still steering hand-clear of a full belt, file a separate how-only follow-up.
- **Ground-drop vs full destination:** both can show `waiting_for_space_in_destination`. Mitigation: keep the #998 no-receiver ground case as a setup miss in the player sentence; how-skills already distinguish ground / belt / full slot.
- **Issue Status:** planner labels `active-plan`; Projects **Todo** may need PM/consultant.

## Durable why (staged for PM backport)

Cloud session: git + GitHub Issues only. Target ai-memory path `decisions/player-steady-state-full-output.md`.

**Decision:** Teach the completion player, in `player/instructions.md` only, that full output (including a full belt) is usually healthy overproduction / demand-capping, empty input is the production problem, overproducing is fine, underproducing is inefficient, and idle-full lines must not cause a fallback to hand loops. Do not put this SI rule in how-skills. Do not raise the #1000 12,000 B player-prompt ceiling.

**Why:** Victory-run 15/16 handoffs treated a full boiler fuel slot, a backed-up coal belt, and idle drills as factory failure, then defaulted to hand-feeding. The consultant ruled that overproduction is the preferred steady state and that underproduction / empty input is the inefficiency. The #1010 body still listed `full_output` as an alarm; the later consultant intent overrides that for the player contract.

**Consequences:** Implement adds one compact Goal rule and an offline phrase pin. `get_factory_overview` may still tally `full_output` under `problems`. How-skills keep mechanic drop/status teaching. Ground-drop with no receiver stays a setup miss, not healthy full output.
