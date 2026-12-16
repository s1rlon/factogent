# Architecture

Stack is still mostly TBD. The working defaults:

## Control plane

External process talks to a **headless Factorio** server over **RCON**. A small Lua mod (`factogent-api`) exposes a `remote` interface. Keep RCON payloads tiny; multi-tick logic stays in the mod.

See [factorio-api.md](factorio-api.md).

## Player harness

What a human starts locally to tell an AI "complete Factorio". It has two parts (plan: [`plans/11-player-scaffold.md`](plans/11-player-scaffold.md)):

- **`factorio-mcp/` — the game interface.** A local **Factorio MCP server** over `factorio-api`/RCON (Python stdlib, stdio transport). Every game interaction by the player goes through it. Current tools (v0.3): `ping` and `get_state` (read-only); **`get_inventory`** (full uncapped five-inventory read, #105; prefer over the capped `get_state.agent.inventory` snippet); **`get_entity_inventory`** / **`insert`** / **`take`** (machine fuel/input/output, #135; lab `input` = Factorio 2.1 `lab_input`, #229; read uses 3-tier `agent.chunk_visibility` live vision #559/#66; module slots read-only #771, writes deferred #163); **`get_entity`** (unified single-entity inspect — layout + live runtime + inventories incl. `module` + `module_slots`; 3-tier FoW; never spawns; #771, supersedes `get_entity_inventory` which stays a deprecated alias); **`observe_counts`** (cheap aggregates) + **`observe`** (filtered paginated detail, #100; 3-tier FoW visibility #66; prefer counts for tallies, page detail until `has_more` false); **`observe_map`** charted 2D ASCII tile map — rulers, legend, logistics, agent marker, and charted **`tile_counts`** tallies (prefer for map reads/tallies; supersedes `inspect_terrain`) (#734; tile_counts + read-tool grouping #772); **`inspect_terrain`** charted-only tile/walkability summary — **deprecated since #772** (stays functional as a deprecated alias; prefer `observe_map`) (#358; orphan FoW chart #366); **`find_nearest`** charted-only nearest entity/resource/tile across explored map (#367 / water tiles #570; empty/`hit` omitted when none — not an observe substitute); **`find_patches`** charted macro cluster overview — ore patches / water bodies / player factory clusters across explored chunks (#735; per-chunk `agent.is_chunk_explored` gate, nearest-first capped scan, compare patch size/richness/distance/bearing at once); **`ore_patch_details`** single charted patch deep readout — flood-fill one resource patch from an `(x, y)` seed: exact `total_amount`/`tile_count`/`bbox`/`centroid`/richness + optional `row_runs` (#737; FoW-gated per-chunk, `touches_fog`/`truncated` honesty; complements `find_patches` macro overview); **`place_preview`** charted-only green-box / valid-site helper (#369 / rename #472; green ≠ items+reach — compose `observe_map`/`inspect_terrain` → `place_preview` → `move`/`place`); **`get_craft_queue`** (full uncapped craft-queue read, #106; prefer over the capped `get_state.agent.crafting_queue` snippet); `place` (item-cost from agent inventory; `build_check_type.manual` aligned with `place_preview`); `mine` / `craft` on the mod-managed character via player-like APIs (#62); **`get_research`** / **`set_research`** browse (filters + prereqs/science cost) and queue tech on force `player` (#229); **`set_recipe`** set/clear assembling-machine recipes (#253; furnaces stay auto-recipe via `insert`); **`rotate`** / **`flip`** post-place orientation and mirroring (#501; absolute xor relative; not inventory-gated); **`get_item`** item browser (unlock path + craft/place cost; filters / prefix / name; #258 — not live craftable counts #134); standalone **`move`** for explore/walk (#89; verify via `get_state.agent.position`; nested `mine.move` is a shared-walk shim); intentional **`chat`** posts `[Clanker] …` via `factogent.announce` (#293; distinct from env-gated `#262` tool announce). Find ore with **`find_nearest`** (charted global) or `observe` → `world-state.collect_observe` → `move`/`mine`; nothing in observe/world-state creates resources. First no-LLM vertical play proof (#8): MCP stdio + in-process `nearest_resource(..., name="iron-ore")` (`factorio-mcp/smoke_mine_iron.py`) — not raw RCON CLI. Consultant join-and-watch packaging for move+mine: `factorio-mcp/demo_join_watch_move_mine.py` (#93; see [`operations.md`](operations.md#join-and-watch-demos-capability-gates)).
- **`player/` — top-level human-launched completion agent (the only human primary play harness).** `player/instructions.md` + OpenCode config and Codex CLI `AGENTS.md` / `.codex/config.toml`. Local-only play. No code. Not registered as a root delivery subagent. Codex loads the shared skills through the root `.agents/skills` symlink; OpenCode continues to load `skill-library/` directly.
- **`qa/` — coordinator-dispatched per-feature adversarial playtest worker (#185 / #216), not a peer primary of `player`.** Own top-level dir (instructions, allowlist SoT, memory pin). Contract: `qa/instructions.md`; allowlist SoT: `qa/opencode.jsonc` (**superset**; pin `qa` / `session1`). OpenCode coordinator path: registered root subagent [`.opencode/agents/qa.md`](../.opencode/agents/qa.md). Codex CLI registers a `qa` custom agent; enable the root Factorio MCP explicitly for a local QA coordinator session so the child inherits it, or use the standalone `qa/` entrypoint. Prefer `cd qa` for nearest-marker memory. Job: **verify + try to break** one feature/tool/skill at a time — **not** full-game completion e2e. Start assumes a **fresh disposable save** (operator wipe / `FACTOGENT_FRESH_SAVE=1`; detect+refuse dirty research/machines/inventory, [#284](https://github.com/s1rlon/factogent/issues/284)). Often Cloud/Grok on [`.cursor/environment.json`](../.cursor/environment.json) with in-VM RCON; local Grok CLI ~80% of QA runtime; OpenCode/Qwen4 secondary. Discovers **`skill-library`**. Feedback via `file-player-feedback`: create novel Issues; under QA, **comment** still-repro on open `player-feedback` after dedupe (#605) — no GitHub MCP. Delivery-role OpenCode wiring: [`workflow.md`](workflow.md#opencode-spawn-role--launch-registered-subagent).

### Orphan actor (Clanker)

The agent’s body is a **mod-owned orphan `character` entity** (`surface.create_entity{name="character"}` on force `player`, tracked by `storage.agent_character_unit_number`) ([#341](https://github.com/s1rlon/factogent/issues/341); decision [#340](https://github.com/s1rlon/factogent/issues/340)). Product name remains **Clanker** (chat prefix, docs). Optional map/minimap marker is a force **`add_chart_tag`** with text **`Clanker`** synced to the character — **not** a vanilla `LuaPlayer.show_on_map` circle. **FoW has two layers:** (1) once-per-save freeplay-style **±200** starting chart around force spawn at bootstrap/ensure ([#591](https://github.com/s1rlon/factogent/issues/591) — headless never fires freeplay `on_player_created`); (2) ongoing **generate-with-FoW** ([#604](https://github.com/s1rlon/factogent/issues/604)) — same **5×5** footprint **`request_to_generate_chunks` + `force_generate_chunk_requests`**, then **`force.chart`** plus mod **vision bookkeeping** approximating **vanilla character continuous reveal** centered on the orphan’s current chunk ([#366](https://github.com/s1rlon/factogent/issues/366) / [#468](https://github.com/s1rlon/factogent/issues/468); not camera / not radar; not a permanent ±200 walk box). `move.validate_goal` ensures the goal neighborhood the same way so headless walk is not imprisoned in the initial gen pad. Engine chart scan needs a player on the force; headless QA uses `agent.is_chunk_explored` for charted-only static tools (`inspect_terrain`, `find_nearest`, `find_patches`, `ore_patch_details`, `place_preview`) and the unified 3-tier **`agent.chunk_visibility`** (`"uncharted"` / `"charted"` / `"visible"`, find-only — engine `force.is_chunk_visible` OR orphan 5×5 chunk window, [#66](https://github.com/s1rlon/factogent/issues/66)) for `observe`, `observe_counts`, `observe_map`, and `get_entity_inventory`. Tools **never** bind to `game.get_player("Clanker")` or drive any connected player’s character (observer or optional curiosity client).

- **Why a character:** hand actions (`mine`, `craft`, inventory, armor/equipment) are character-scoped; **Space Age** planet moves / related flows are expected to need one. **Late game assumption:** most building is **bots + blueprints** from **armor** (personal roboport); the character is the host that moves that construction self around. Programmatic *policy* stays in the agent; the orphan character is embodiment under the hood.
- **Player-like actions (binding [#77](https://github.com/s1rlon/factogent/issues/77), amend [#89](https://github.com/s1rlon/factogent/issues/89)):** drive the **orphan** character through Factorio APIs — first-class AAI-style **`move`** (poll `get_state.agent.position`; **no teleport-as-travel** — mid-walk cancel may ≤2-tile micro-unstick a pathable start only, [#626](https://github.com/s1rlon/factogent/issues/626)), **time-gated `mining_state`**, `begin_crafting`, real inventories. Nested `mine.move` is a compatibility shim over shared walk; compose `move` then `place`/`mine`. Do **not** script-cheat loot counts, same-tick invent craft products, or one-shot deplete-as-done mine UX. Headless Cloud/LAN QA works without a second Factorio client.
- **Human observer:** the consultant **may join the same server as a normal player** to watch. The mod must not hijack that player’s character. Agent tools always target the **orphan** body only. A connected client named Clanker (if ops still runs the optional helper) is **ignored**, not adopted or destroyed.
- **Join-and-watch gates:** consultant verification runs on a dedicated **LAN Linux** host via **Docker Compose only** ([`factorio-api/compose/`](../factorio-api/compose/); no host OS installs; hostname out of git) — human observes + no-LLM MCP script. The capability set is open-ended (move, mine, build, shoot, ship, planet, …). First bootstrap (#93): move + mine — join recipe and `factorio-mcp/demo_join_watch_move_mine.py` in [`operations.md`](operations.md#join-and-watch-demos-capability-gates). Optional **`FACTOGENT_ANNOUNCE=1`** (#262) prints write-tool names into Factorio chat (`game.print` / `factogent.announce`) so observers see MCP intent without client logs; Python default off, OpenCode MCP configs enable it ([#356](https://github.com/s1rlon/factogent/issues/356)). Intentional AI dialogue uses MCP tool **`chat`** (`[Clanker] …`, same remote; independent of the announce env; [#293](https://github.com/s1rlon/factogent/issues/293)). **Not** the isolated LXC/container dev env or Cloud (game port not joinable from outside). Distinct from Cloud headless e2e and from `player/`/OpenCode. **Demos and live tests use peaceful biters** until combat [#97](https://github.com/s1rlon/factogent/issues/97).
- **Not:** a force-only virtual bank / invisible actor; not free items/entities with no world source; not teleport-for-reach; not fake mine/craft that bypasses vanilla yields or craft time; not a mandatory connected-`LuaPlayer` Clanker client ([#133](https://github.com/s1rlon/factogent/issues/133)/[#324](https://github.com/s1rlon/factogent/pull/324) SoT **superseded**).
- **Shipped (#62 / [#76](https://github.com/s1rlon/factogent/pull/76); #89; actor restore [#341](https://github.com/s1rlon/factogent/issues/341)):** orphan character SoT + optional chart-tag; standalone MCP/mod **`move`** + shared walk used by nested `mine.move`; time-gated mine; `craft` (`begin_crafting`); item-cost `place`. Observe/world-state locate real entities before mine. Module split: [#84](https://github.com/s1rlon/factogent/pull/84). Staging *why*: [`staging-clanker-orphan-chart-tag.md`](staging-clanker-orphan-chart-tag.md) (supersedes [`staging-clanker-connected-player.md`](staging-clanker-connected-player.md); restores map note in [`staging-headless-character-actor.md`](staging-headless-character-actor.md)).

**Factorio MCP rules:**

- One server serves every local MCP client (OpenCode today, Grok CLI / others later).
- The RCON password stays server-side (`.cache/rcon.password`). It is never a tool argument, a prompt, or tool output.
- Transport is local only: stdio; any later listener binds localhost/LAN, never public.
- **Cloud delivery agents do not get this MCP as a generic tool.** RCON on the private LAN stays private.

**Where it runs:**

- Completion **`player`**: **locally only** (localhost/LAN RCON). Cloud Agents develop the repo; they do **not** run completion play sessions or attach Factorio MCP for that harness.
- **`qa` exception (#185):** Cloud Grok may run QA on the **ready** env [`.cursor/environment.json`](../.cursor/environment.json) (Dockerfile/`install.sh` already provide Factorio under `.cache/`) with **in-VM localhost RCON only**. Never tunnel private LAN RCON from Cloud. Recipes: [`qa/README.md`](../qa/README.md), [`cursor-cloud.md`](cursor-cloud.md#qa-cloud).

**Launch ownership:** **`player/`** = top-level **human-launched** completion agent (sole human primary play harness). **`qa`** = **coordinator-dispatched subagent** (registered like delivery roles; not a peer primary). QA runtime preference: Grok (local CLI ~80% or Cloud); OpenCode/Qwen4 secondary when the PM wants a Qwen4 check.

**Model (preference):** completion OpenCode play prefers locally hosted **Qwen4-35B-A3B** on the **local model host**. QA prefers **Grok**. Provider/endpoint config stays out of git. Wiring completion play models remains (#50); #11 verified MCP + OpenCode without a model turn.

**Expected runtime characteristics** (design inputs, not gates): about **128k-token context** and about **90 tok/s** generation.

- Keep tool outputs and observations compact and bounded, except dedicated full-payload read tools (`get_craft_queue`, `get_inventory`), whose size is bounded by game state; poll them only when the full list matters.
- Plan history clipping or summarization (OpenCode compaction, later `context/`) well before 128k.
- Prefer short, tool-heavy turns; a 2k-token reply takes about 20 s.

**Direction after #11 (Voyager-shaped):**

1. Hierarchical milestones — the square-1 quest DAG (`spawn`→`victory`; the quest count lives in `factorio-mcp/mcp_milestones.py`, never hardcoded here — #886) owned by `factorio-mcp/mcp_milestones.py`, verified via the read-only `get_milestones` MCP tool (#12/#13/#252/#290/#459/#461/#462/#464/#813/#814/#873).
2. The player calls Factorio MCP tools and skills, not an in-process `exec` REPL. OpenCode and Codex CLI are supported local MCP clients; the shared skill sources stay under `skill-library/`.
3. Milestone gates check live game state — one read-only `milestone_snapshot` RCON round-trip evaluated by `mcp_milestones.evaluate_snapshot` (no shell predicates, never achievements; #813/#814).
4. Procedures that work are kept as skills (`skill-library/`; v0 exposure = **OpenCode client skills** + Python packages — not new MCP tools in #10/#12/#13/#252/#290/#299).

Classical production/tech planners come later, after the bridge and early skills work.

## Control style

- **Programmatic factory tools** for place / query / recipe / logistics, with a mod-managed **character** for hand-scoped and Space Age–gated actions (not “walk everywhere for every micro-move,” but not character-less forever either).
- **Aliens:** automated defenses first (walls, turrets, ammo). Character combat only as fallback.
- **Mods:** all four official expansion mods enabled (elevated-rails, quality, space-age, recycler).
- **Win:** Space Age path (platform to Solar System Edge). Early gate: automate red science on Nauvis.
- **Achievements:** Lua/console (`/c`, `/silent-command`) disables achievements on that save (Factorio logs a warning on first use). Use a disposable dev save (`.cache/saves/agent.zip`; runtime filename only); **Milestone gates and win detection must use live game state, never achievements.**

## Top-level dirs (tools + player)

| Directory | Role |
|---|---|
| `player/` | Top-level human-launched completion agent workspace (exists, v0) |
| `qa/` | Coordinator-dispatched per-feature adversarial playtest workspace (#185/#216) |
| `factorio-api/` | RCON + Lua bridge (exists) |
| `factorio-mcp/` | Local-only Factorio MCP server over `factorio-api` (exists, v0); owns the square-1 quest DAG (`mcp_milestones.py`) + `get_milestones` tool (#813/#814) |
| `world-state/` | Typed observation layer over `observe` / `observe_counts` + `collect_observe` (v0, #7 / #100) |
| `skill-library/` | Reusable skills (OpenCode client skills and Codex-discovered via `.agents/skills` symlink; burner path #10 + red science #13 + lab research #252 + parameterized craft+place crafting-machine #290/#182 + tips→skills inserters/belts #299 + cargo-landing-pad #412/#375 + goal-stack/critic-check #12 + player feedback #184 — not MCP tools) |
| `run-monitor/` | Human-only read-only local web dashboard for milestone/player runs (stdlib Python + vanilla HTML/CSS/JS; #483) |
| `context/` | History clip + summarization (sized for a ~128k window) |

There is no `repl/` or `agent/`, and no Node/TS harness. The in-process code-exec REPL and the hosted-model harness scaffold were dropped (consultant, 2026-12-08); why: [`plans/11-player-scaffold.md`](plans/11-player-scaffold.md#durable-why-staged-for-pm-backport).

## Code structure (module shape)

Complements the **PR-size** rule (aim under 2000 lines net, CI-enforced; see [`workflow.md`](workflow.md)): that bound is about **review churn**. This section is about **file/module shape** so the tree stays editable between PRs.

- **No megafiles.** Do not grow catch-all sources that are hard to navigate or edit. Prefer **domain-based modules** (one concern per file or small cluster) over a single kitchen-sink module.
- **Consistent layout.** Within a tool package, keep the same shape: entrypoint, domain modules, helpers, tests — match peer tools when practical.
- **Helpers over duplication.** Extract shared helpers when the same logic would otherwise be copy-pasted. Do **not** invent a repo-root shared dump; each tool stays in its own top-level directory (see layout rules above).
- **When to split.** If a file is hard to review in isolation, or a change keeps touching unrelated domains in the same file, split by domain before the next feature lands on top of it.
- **Current shape (post-#76 cleanup):** `factogent-api` uses Factorio `require` domain modules under `factorio-api/mod/factogent-api/`; `factorio-mcp/` splits entry (`server.py`), constants/schemas, RCON bridge, and action helpers. `world-state/` was already domain-shaped and stays as-is.

Durable *why:* [`staging-module-shape.md`](staging-module-shape.md) → ai-memory `decisions/module-shape.md`.
