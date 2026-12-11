# skill-library

Reusable **OpenCode client skills** for the local Factorio player — markdown procedures via OpenCode’s `skill` tool, **not** Factorio MCP tools.

**How only:** skills teach Factorio mechanics (like a human tutorial); never goals, next steps, or strategy. Goal selection / “what to do” belongs to learning/SI (ai-memory providers), not skills — see [`docs/staging-player-skills-how-only.md`](../docs/staging-player-skills-how-only.md) (ingest → `decisions/player-skills-how-only.md`). Related: [#182](https://github.com/s1rlon/factogent/issues/182).

**Delivery loop:** play-touching plans/implementations must update relevant skills (or justify N/A) — [`plan/AGENTS.md`](../plan/AGENTS.md), [`implement/AGENTS.md`](../implement/AGENTS.md); reviewers/auditors enforce that gate ([`review/AGENTS.md`](../review/AGENTS.md), [`audit/AGENTS.md`](../audit/AGENTS.md)); full-project audits also check skills coherence. *Why:* [`docs/staging-planner-implementer-skill-updates.md`](../docs/staging-planner-implementer-skill-updates.md), [`docs/staging-reviewer-auditor-skill-gates.md`](../docs/staging-reviewer-auditor-skill-gates.md). Shared mechanics stay surface-agnostic ([`docs/staging-skills-surface-agnostic.md`](../docs/staging-skills-surface-agnostic.md)).

**Tips → skills (#299):** some skills are curated paraphrases of Factorio Tips and Tricks mechanics (offline locale as authoring aid only). **No** verbatim Wube tip bodies, **no** `__CONTROL__` / `__ALT_CONTROL__` tokens, **no** live `get_tips` MCP — scrub controls to MCP verbs (`observe`, `place`, `insert`, …) and parameterize by entity/item name (align [#182](https://github.com/s1rlon/factogent/issues/182); no tip-per-tier skill IDs).

| Layer | Role |
|---|---|
| `skill-library/<id>/SKILL.md` | Procedure (YAML `name` + `description`) |
| `player/opencode.jsonc` | Completion play: discover `../skill-library` + skill IDs (add-only allowlist) |
| `qa/opencode.jsonc` | Separate QA dir (#185): discover `../skill-library` + `skill` `*` |
| `factorio-mcp` | Game API only (`factorio_*`) |

## Skills

| ID | Purpose |
|---|---|
| `setup-mining-drill` | Place + power a mining drill on a real ore patch (`entity` / `resource_name`; #182, was #10 burner-only) |
| `smelt-in-stone-furnace` | Place/fuel furnace, load ore, take plates (#10) |
| `burner-iron-plates` | Early iron-plate loop (#10) |
| `burner-copper-plates` | Early copper-plate loop (#13) |
| `make-red-science` | 2.1 electronics→lab unlock → `automation-science-pack` (#13/#227) |
| `lab-research-automation` | Place/feed lab → `set_research` `automation` → verify; power via `power-poles-and-steam` (#252/#261/#403; needs pack **tech** via lab craft) |
| `craft-place-crafting-machine` | Parameterized craft+place for a crafting-machine `name` (e.g. `assembling-machine-1`; #290 / [#182](https://github.com/s1rlon/factogent/issues/182); no `set_recipe`) |
| `inserter-mechanics` | Place/fuel/verify inserters (all tiers via `name`); insertion limits + burner self-fuel (#299 tips paraphrase; [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `belt-lanes-and-splitters` | Place belts/splitters; two lanes + splitter lane preservation via observe (#299 tips paraphrase; [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `fluid-pipe-networks` | Place pipes / pipe-to-ground / pumps; verify flow via observe `fluidboxes` (never invent fluid; surface-agnostic; [#405](https://github.com/s1rlon/factogent/issues/405) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `steel-and-furnaces` | Parameterized furnace `name` + `steel-plate` smelt; electric power via `power-poles-and-steam` ([#409](https://github.com/s1rlon/factogent/issues/409) / [#182](https://github.com/s1rlon/factogent/issues/182); surface-agnostic) |
| `rocket-silo-and-launch` | Place/power/feed `rocket-silo`; rocket parts via `input`; honest GUI gaps for cargo/starter-pack launch (surface-agnostic; [#413](https://github.com/s1rlon/factogent/issues/413) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `oil-processing-basics` | Pumpjack → refinery → chem plant (`entity` / `recipe` / `resource_name`); fluid via pipes + observe fluidboxes; surface-agnostic (#407 / [#182](https://github.com/s1rlon/factogent/issues/182); not `nauvis-oil`) |
| `logistic-chest-roles` | Place/verify logistic chest roles (passive provider / storage / requester / buffer / active provider) via place+observe; robot/personal logistics deferred ([#415](https://github.com/s1rlon/factogent/issues/415) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `cargo-landing-pad` | Place + observe `cargo-landing-pad` (surface-agnostic; rocket logistics hub); logistic-request GUI deferred — MCP gap ([#412](https://github.com/s1rlon/factogent/issues/412) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `nauvis-unique-properties` | Nauvis-only water/coast (offshore-pump edge), `crude-oil` patches, trees/cliffs — not shared belts/steam/oil recipes; cross-link #403/#405/#407 / `setup-mining-drill` ([#417](https://github.com/s1rlon/factogent/issues/417) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `turrets-and-walls` | Place walls/gates/turrets; feed gun-turret ammo via chest+inserter (MCP-honest; no invented turret ammo key; optional; surface-agnostic; [#416](https://github.com/s1rlon/factogent/issues/416) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `fulgora-unique-properties` | Fulgora-only: lightning rods/collectors + night storms, scrap recycling, holmium/EM path, oilsand islands (no shared clones; [#420](https://github.com/s1rlon/factogent/issues/420) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `aquilo-unique-properties` | Aquilo-only: heat pipes / freezing, ice platforms, cryogenic lithium–fluorine path notes (MCP-honest tile-place gap; [#421](https://github.com/s1rlon/factogent/issues/421) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `fast-replace` | **Deferred** (#414 / #375 optional): tip ids → one parameterized skill; MCP `place` lacks `create_entity` `fast_replace=true` — stub only, **not** on player allowlist until place path supports |
| `gleba-unique-properties` | Gleba-only spoilables/nutrients, biochamber, agricultural tower, heating-tower heat power (surface-unique; no shared clones; [#419](https://github.com/s1rlon/factogent/issues/419) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `vulcanus-unique-properties` | Vulcanus-only: lava offshore pumps, calcite, tungsten/`big-mining-drill`, foundry metallurgy, acid neutralisation, power quirks (surface-unique; [#418](https://github.com/s1rlon/factogent/issues/418) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `space-platform-basics` | Space-surface-unique platform how: starter pack → hub/foundation, asteroids, collectors/crushers, thrusters, space-science craft; MCP-honest remote-view/ghost/tile gaps deferred ([#422](https://github.com/s1rlon/factogent/issues/422) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `machine-to-machine-feed` | Continuous machine↔machine solid-item handoff without hand-carry; compose inserters + belts + chests (#406 / #375; [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `power-poles-and-steam` | Coast `offshore-pump` + land boiler/engine + poles (`inspect_terrain` → `can_place` → `place`); lab coast fix (#403 / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `science-pack-crafting` | Assembler science packs via pack `name` + `set_recipe` / insert/take (red-in-assembler, green, blue, …; surface-agnostic; [#408](https://github.com/s1rlon/factogent/issues/408) / [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `advanced-crafting-intermediates` | Parameterized mid/late intermediates (`plastic-bar`, `sulfur`, `sulfuric-acid`, `battery`, `lubricant`, `low-density-structure`, `processing-unit`, `rocket-fuel`); chem-plant / assembler + `set_recipe`; surface-agnostic (#411 / [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `concrete-and-engines` | Assembler `set_recipe` for `concrete` / `engine-unit` / `electric-engine-unit` (fluids via pipes; [#410](https://github.com/s1rlon/factogent/issues/410) / [#182](https://github.com/s1rlon/factogent/issues/182); surface-agnostic) |
| `goal-stack` | v0 curriculum through assembler craft+place / `assembling-machine-placed` (#12/#13/#252/#290) |
| `critic-check` | Verify active milestone from live MCP state (#12/#13/#252/#290) |
| `file-player-feedback` | Allowlisted `gh issue create --repo s1rlon/factogent` for wrong instructions / missing-broken tools (#184) |

Completion **`player/`** (top-level human-launched): deny-`*` except `factorio_*`, minimal `memory_*` (ai-memory global plugin → **`player` / `session1`** via `player/.ai-memory.toml`), these skill IDs (**add** new skills; do not replace the list), and one narrow shell allow (`gh issue create --repo s1rlon/factogent *`) — not `skill` / `shell` / `*` broadly. **`qa/`** (#185, **PM-spawned per-feature playtest worker**) is a **superset** (`skill` `*` + create/list/view `gh` for label `qa`; pin `qa` / `session1`); `qa/opencode.jsonc` is that allowlist SoT — no per-skill entry required for new skills. Memory may inform SI / learning continuity and `goal-stack` resume notes in the harness’s own scope only; **critic** and game facts stay **live** Factorio MCP only. Packages: [`goal-stack/`](../goal-stack/), [`critic/`](../critic/). Smokes: `smoke_burner_plates.py`, `smoke_goal_critic.py`, `smoke_red_science.py`, `smoke_lab_research.py`, `smoke_assembler_place.py`.
