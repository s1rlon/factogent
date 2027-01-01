# skill-library

Reusable **OpenCode client skills** for the local Factorio player — markdown procedures via OpenCode’s `skill` tool, **not** Factorio MCP tools.

**How only:** how-skills teach Factorio mechanics (like a human tutorial); never goals, next steps, or strategy. Goal selection / “what to do” belongs to learning/SI (ai-memory providers) and the SI skills below — see [`docs/staging-player-skills-how-only.md`](../docs/staging-player-skills-how-only.md) (ingest → `decisions/player-skills-how-only.md`). Related: [#182](https://github.com/s1rlon/factogent/issues/182).

**Delivery loop:** play-touching plans/implementations must update relevant skills (or justify N/A) — [`plan/AGENTS.md`](../plan/AGENTS.md), [`implement/AGENTS.md`](../implement/AGENTS.md); *why* [`docs/staging-planner-implementer-skill-updates.md`](../docs/staging-planner-implementer-skill-updates.md). Shared mechanics stay surface-agnostic ([`docs/staging-skills-surface-agnostic.md`](../docs/staging-skills-surface-agnostic.md)).

**Tips → skills (#299):** some skills are curated paraphrases of Factorio Tips and Tricks mechanics (offline locale as authoring aid only). **No** verbatim Wube tip bodies, **no** `__CONTROL__` / `__ALT_CONTROL__` tokens, **no** live `get_tips` MCP — scrub controls to MCP verbs (`observe`, `place`, `insert`, …) and parameterize by entity/item name (align [#182](https://github.com/s1rlon/factogent/issues/182); no tip-per-tier skill IDs).

| Layer | Role |
|---|---|
| `skill-library/<id>/SKILL.md` | Procedure (YAML `name` + `description`) |
| `player/opencode.jsonc` | Completion play: discover `../skill-library` + skill IDs (add-only allowlist) |
| `qa/opencode.jsonc` | Separate QA dir (#185): discover `../skill-library` + `skill` `*` |
| `factorio-mcp` | Game API only (`factorio_*`) |

## How-skill skeleton

Canonical shape for **how-skills** (mechanic tutorials). Keep one predictable skim path:

1. YAML frontmatter: `name` + `description`
2. H1 title
3. Short intro (ownership / compose notes OK)
4. Bold **Parameters** table (`| Param | Meaning |`) — not a separate `## Parameters` heading
5. `## When`
6. `## Workflow` (topic splits as **H3** under Workflow — especially surface-unique skills)
7. `## Errors` (markdown table)
8. `## Memory`
9. `## Out of scope`

**`description` convention:** start with `How to … via Factorio MCP — …`. Deferred stubs use `DEFERRED — …`. SI/specials (below) use `SI only — …` (or an explicit non-how purpose line).

**Specials excluded from this skeleton:** `goal-stack`, `critic-check` (SI), `file-player-feedback` (harness feedback).

## Discovery

- **Allowlist SoT (what the player may load):** `player/opencode.jsonc` skill permissions (add-only).
- **Catalog SoT (purpose + ownership):** this README Skills table. Allowlist membership tracks the how-skill rows here.
- **Harness prompt:** `player/instructions.md` points here + the allowlist — do not maintain a second partial skill ID laundry list in the prompt.

## Skills

| ID | Purpose |
|---|---|
| `setup-mining-drill` | How to place + power a mining drill on a real ore patch (`entity` / `resource_name`; output port dumps to ground or chest/furnace/belt; #182, was #10 burner-only) |
| `chop-tree` | How to chop living trees for wood via `mine` (find with `type=tree` not `name=tree`; few-second fell, optional stump corpse that is buildable / does not block place, inventory check; duration is a gate not a 10s ritual; surface-agnostic) |
| `pickup-placed-entities` | How to pick up / deconstruct placed entities via `mine` (belts, inserters, poles, pipes, machines, …; place-result item **plus all entity inventory contents** → character main; no separate building-deconstruct tool; ground piles → `pickup_items`; mine then re-place when rearranging) |
| `coordinates-and-terrain` | How Factorio coordinates, surfaces, terrain, entity→tile `.5` centers, footprints, reach distances (place build≈10 / insert-take interact≈10 / resource·tree·rock mine≈2.7 / pile·building mine≈10 / `pickup_items` ≈1; **`get_entity_inventory`** charted FoW-only remote / cross-surface), character move speed (~9 tiles/s base; path tiles / exos), `drop_position` vs entity position, and endless-map charting/FoW (walk vision charts+generates / starting chart / radar / roboport) work for MCP `place` / `move` / `observe` / `mine` / `pickup_items` / interact (how-only; surface-agnostic) |
| `ghost-placement` | How construction ghosts vs `place_preview` greens relate to `place` / build reach / collision; blueprint capture (`capture_blueprint`) → ghost-only stamp (`place_blueprint`) → pre-bot hand revival (`build_ghosts`); ghosts are not finished buildings (how-only; surface-agnostic) |
| `smelting-and-furnaces` | How to place/power furnaces + foundries and smelt/cast (`name` / `input` / `product` / foundry `recipe`); ore→plates, steel, brick, Vulcanus foundry metallurgy; electric via `power-poles-and-steam` (#182; was `smelt-in-stone-furnace` / `burner-*-plates` / `smelt-ore-to-plates` / `steel-and-furnaces`) |
| `make-red-science` | How to unlock + hand-craft `automation-science-pack` on 2.1 (electronics→craft lab `research_trigger` completes instantly — no `set_research`; #13/#227) |
| `hand-craft` | How to hand-craft any unlocked recipe via MCP `craft` — prefer leaf ingredients; engine `allow_intermediates` autocrafts; trigger unlocks are instant (no `set_research`); surface-agnostic ([#182](https://github.com/s1rlon/factogent/issues/182)) |
| `lab-research-automation` | How to place/feed a lab → `set_research` by tech `name` + pack item(s) from live `get_research`; trigger techs complete instantly when met (no `set_research`); Automation is the pack-lab worked example; power via `power-poles-and-steam` (#252/#261/#403) |
| `craft-place-crafting-machine` | How to craft+place a crafting-machine `name` (e.g. `assembling-machine-1`); after place configure recipe via MCP **`set_recipe`** (#290 / [#182](https://github.com/s1rlon/factogent/issues/182) / [#373](https://github.com/s1rlon/factogent/issues/373)) |
| `inserter-mechanics` | How to place/fuel/verify inserters (all tiers via `name`); belt↔chest/machine needs an inserter; insertion limits + burner self-fuel (#299 tips paraphrase; [#182](https://github.com/s1rlon/factogent/issues/182); belt≠chest dump [#643](https://github.com/s1rlon/factogent/issues/643)) |
| `belt-lanes-and-splitters` | How to place belts/splitters; two lanes + splitter lane preservation; belts do **not** insert into adjacent chests (need inserter) (#299 tips paraphrase; [#182](https://github.com/s1rlon/factogent/issues/182); [#643](https://github.com/s1rlon/factogent/issues/643)) |
| `fluid-pipe-networks` | How to place pipes / pipe-to-ground / pumps; same-fluid multi-port I/O entities (`steam-engine`, `storage-tank`, …) pass fluid through; verify flow via observe `fluidboxes` (never invent fluid; surface-agnostic; [#405](https://github.com/s1rlon/factogent/issues/405) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `rocket-silo-and-launch` | How to place/power/feed `rocket-silo`; rocket parts via `input`; honest GUI gaps for cargo/starter-pack launch (surface-agnostic; [#413](https://github.com/s1rlon/factogent/issues/413) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `oil-processing-basics` | How to run pumpjack → oil-refinery (+ solid-fuel-from-oil-fraction chem recipes); `entity` / refining `recipe` / `resource_name`; fluids via pipes + observe fluidboxes; surface-agnostic (#407 / [#182](https://github.com/s1rlon/factogent/issues/182); not `nauvis-oil`). Plastic/sulfur/acid/… → `advanced-crafting-intermediates` |
| `logistic-chest-roles` | How to place/verify logistic chest roles (passive provider / storage / requester / buffer / active provider) via place+observe; robot/personal logistics deferred ([#415](https://github.com/s1rlon/factogent/issues/415) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `cargo-landing-pad` | How to place + observe `cargo-landing-pad` (surface-agnostic; rocket logistics hub); logistic-request GUI deferred — MCP gap ([#412](https://github.com/s1rlon/factogent/issues/412) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `nauvis-unique-properties` | How Nauvis-only water/coast facts, `crude-oil` patches, trees/cliffs work — not shared belts/steam/oil recipes; tree chop SoT is `chop-tree`; offshore-pump **place SoT** is `power-poles-and-steam`; cross-link #403/#405/#407 / `setup-mining-drill` ([#417](https://github.com/s1rlon/factogent/issues/417) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `turrets-and-walls` | How to place walls/gates/turrets; feed gun-turret ammo via chest+inserter (MCP-honest; no invented turret ammo key; optional; surface-agnostic; [#416](https://github.com/s1rlon/factogent/issues/416) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `fulgora-unique-properties` | How Fulgora-only lightning rods/collectors + night storms, scrap recycling, holmium/EM path, oilsand islands work (no shared clones; [#420](https://github.com/s1rlon/factogent/issues/420) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `aquilo-unique-properties` | How Aquilo-only heat pipes / freezing, ice platforms, cryogenic lithium–fluorine path notes work (MCP-honest tile-place gap; [#421](https://github.com/s1rlon/factogent/issues/421) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `fast-replace` | How to upgrade/reorient compatible occupants in place via `place` `fast_replace: true` (tier, direction, belt↔splitter, belt↔underground) and fulfill queued `to_be_upgraded()` marks with `build_ghosts` (#414 / #988; surface-agnostic) |
| `gleba-unique-properties` | How Gleba-only spoilables/nutrients, biochamber, agricultural tower, heating-tower heat power work (surface-unique; no shared clones; [#419](https://github.com/s1rlon/factogent/issues/419) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `vulcanus-unique-properties` | How Vulcanus-only lava offshore pumps, calcite, tungsten/`big-mining-drill`, acid neutralisation, power quirks work; foundry metallurgy → `smelting-and-furnaces` (surface-unique; [#418](https://github.com/s1rlon/factogent/issues/418) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `space-platform-basics` | How space-platform surfaces work: starter pack → hub/foundation, asteroids, collectors/crushers, thrusters, space-science craft; MCP-honest remote-view/ghost/tile gaps deferred ([#422](https://github.com/s1rlon/factogent/issues/422) / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `machine-to-machine-feed` | How to keep continuous machine↔machine solid-item handoff without hand-carry; compose inserters + belts + chests; belt-end→chest needs an inserter (#406 / #375; [#182](https://github.com/s1rlon/factogent/issues/182); [#643](https://github.com/s1rlon/factogent/issues/643)) |
| `power-poles-and-steam` | How to place coast `offshore-pump` + land boiler/engine + poles (`inspect_terrain` → `place_preview` → `place`); **owns** offshore-pump coast place procedure (#403 / [#375](https://github.com/s1rlon/factogent/issues/375); [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `science-pack-crafting` | How to craft science packs in assemblers via pack `name` + `set_recipe` / insert/take (red-in-assembler, green, blue, …; surface-agnostic; [#408](https://github.com/s1rlon/factogent/issues/408) / [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `advanced-crafting-intermediates` | How to craft mid/late intermediates (`plastic-bar`, `sulfur`, `sulfuric-acid`, `battery`, `lubricant`, `low-density-structure`, `processing-unit`, `rocket-fuel`); chem-plant / assembler + `set_recipe`; compose `oil-processing-basics` for crude→refinery feed; surface-agnostic (#411 / [#182](https://github.com/s1rlon/factogent/issues/182)) |
| `concrete-and-engines` | How to assembler-`set_recipe` `concrete` / `engine-unit` / `electric-engine-unit` (fluids via pipes; [#410](https://github.com/s1rlon/factogent/issues/410) / [#182](https://github.com/s1rlon/factogent/issues/182); surface-agnostic) |

### SI / harness specials (not how-skills)

| ID | Purpose |
|---|---|
| `goal-stack` | **SI only** — curriculum / what’s next via MCP **`get_milestones`** (`filter="available"` + `recommended` + `path_to`; compose how-skills from quest semantics — `skills[]` is currently empty); verify with `critic-check` + live MCP (#12/#13/#252/#290/#459/#461/#462/#464/#813/#814; [#451](https://github.com/s1rlon/factogent/issues/451)) |
| `critic-check` | **SI only** — verify active milestone with **`get_milestones(id="<quest>")`** → `status == "done"` (fail closed on unknown id; #818 produced+consumed science checks; no shell verifier / snapshot JSON) (#12/#13/#252/#290/#459/#461/#462/#464/#687/#813/#814; never achievements / memory-as-pass) |
| `file-player-feedback` | How to create (and under **`qa/`**, comment-after-dedupe) allowlisted Issues on `s1rlon/factogent` for wrong instructions / missing-broken tools (#184 / #605) |

Completion **`player/`** (human primary **and** LAN-host-only `victory-run`; never Cloud): deny-`*` except `factorio_*`, minimal `memory_*` (ai-memory global plugin → **`player` / `session1`** via `player/.ai-memory.toml`), these skill IDs (**add** new skills; do not replace the list), and narrow shell allows (`gh issue create --repo s1rlon/factogent *` — create-only; milestone verification is MCP **`get_milestones`**, no shell verifier since #814) — not `skill` / `shell` / `*` broadly. **`qa/`** (#185, coordinator-dispatched playtest: **`per-feature`** local or Cloud, or LAN-only **`milestone-run`**) is a **superset** (`skill` `*` + create/list/view/comment `gh` for labels `qa` / `player-feedback`; pin `qa` / `session1`); `qa/opencode.jsonc` is that allowlist SoT — no per-skill entry required for new skills. Memory may inform SI / learning continuity and `goal-stack` resume notes in the harness’s own scope only; **milestone** and game facts stay **live** Factorio MCP only. Packages: quest DAG in [`factorio-mcp/mcp_milestones.py`](../factorio-mcp/mcp_milestones.py) (#813/#814). Smokes: `smoke_burner_plates.py`, `smoke_red_science.py`, `smoke_lab_research.py`, `smoke_assembler_place.py`.
