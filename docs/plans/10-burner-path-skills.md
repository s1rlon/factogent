# Plan: Burner path skills (OpenCode client skills)

**GitHub issue:** [#10](https://github.com/s1rlon/factogent/issues/10)
**After merge:** [#166](https://github.com/s1rlon/factogent/pull/166) @ `34b95f5` (machine inventory insert/take/get_entity_inventory; mod **0.3.7**). Prerequisites on `main`: mine/craft/character [#62](https://github.com/s1rlon/factogent/issues/62) / [#76](https://github.com/s1rlon/factogent/pull/76); mine-iron vertical [#8](https://github.com/s1rlon/factogent/issues/8); freeplay starters [#102](https://github.com/s1rlon/factogent/issues/102); `get_inventory` / `get_craft_queue` [#105](https://github.com/s1rlon/factogent/issues/105) / [#106](https://github.com/s1rlon/factogent/issues/106); machine inventory [#135](https://github.com/s1rlon/factogent/issues/135).

## Goal

Give the locked-down OpenCode `player` agent **thin, discoverable burner-economy skills** that compose **existing** Factorio MCP tools (`observe` / `move` / `place` / `insert` / `take` / `get_entity_inventory` / `get_inventory` / `mine` / …) into a usable **burner drill → fuel → stone furnace → plates** early loop — without new MCP composite tools, raw RCON, or a private REPL.

Done means: skills live in git under `skill-library/`, OpenCode can advertise/load them from `player/`, permissions allow only those skill IDs (still deny shell/edit/web), docs name the **client-skills** exposure path, and a no-LLM MCP smoke proves the same tool sequence.

## In scope

### Exposure path (binding for this Issue)

- **OpenCode client skills** (`SKILL.md`), **not** new `factorio_*` MCP tools and **not** an MCP skill server.
- Home: top-level **`skill-library/`** (already reserved in [`docs/architecture.md`](../architecture.md)).
- Wire discovery from the player workspace: `player/opencode.jsonc` `skills: ["../skill-library"]` (path resolved from OpenCode cwd = `player/`).
- **Permissions:** today’s deny-`*` + allow-`factorio_*` **blocks** the OpenCode `skill` tool. Add an explicit allow for burner skill IDs only, e.g. `{ "action": "skill", "resource": "setup-burner-drill", "effect": "allow" }` (and the other IDs below) **after** the deny rule. Do **not** allow `skill` / `*` broadly. Still deny edit / bash / web / non-factorio tools.
- Skills instruct the model to call **MCP tools only** (`factorio_*` in OpenCode; unprefixed names on the server). No Lua, no shell, no inventing resources.

### Skills (three thin procedures)

| Skill ID (dir) | When to use | MCP sequence (compose; poll live state) |
|---|---|---|
| `setup-burner-drill` | Place + fuel a burner mining drill on a real ore patch | `get_inventory` → `observe` (+ world-state / `resource_name` filter) → `move` → `place` `burner-mining-drill` on patch → `insert` fuel (`fuel`) → `get_entity_inventory` to confirm |
| `smelt-in-stone-furnace` | Place/fuel a stone furnace, load ore, take plates | `get_inventory` → `move`/`place` `stone-furnace` → `insert` fuel (`fuel`) + ore (`input`) → poll `get_entity_inventory` / `observe_counts` → `take` plates (`output`) |
| `burner-iron-plates` | Early iron-plate loop using the two skills above | Orchestrate: ensure drill on **iron-ore** (or hand-`mine` iron if drill not ready) → ensure furnace → move ore from character/`take` drill `output` → smelt → `take` plates. Prefer machine path; fall back to `#8`-style hand mine for ore when needed |

Each `SKILL.md`: YAML frontmatter `name` + **`description`** (required for discovery); short workflow; error handling for `out of range` / `missing items` / `no inventory` / `cannot insert` (compose `move` or gather items — do not invent); name MCP tool names the player already has.

Fuel v0: use starter **`wood`** and/or mined **`coal`** via existing `mine` (no separate coal-economy skill in this PR). Starters already grant one drill + one furnace ([#102](https://github.com/s1rlon/factogent/issues/102)).

### No-LLM proof (operator / CI)

- Add `factorio-mcp/smoke_burner_plates.py` (domain module; **not** grown into `server.py`) that drives the **same** MCP tool sequence over stdio (`McpSession`), targeting: place drill on iron → fuel → place furnace → fuel + insert iron-ore → wait/poll → `take` iron-plate (or clear non-zero exit with a fixed reason). Reuse patterns from `smoke_mine_iron.py` / live machine-inventory tests.
- Offline unittest: assert call sequence / inventory keys / iron filter against a stub session (no Factorio).
- Live: document `FACTOGENT_LIVE=1` (or smoke env) + existing start-server recipe; map-tolerant messaging when no iron nearby — never fake ore; never Cloud Factorio MCP / RCON leak.

### Docs (touch only what this path changes)

- `skill-library/README.md` — what lives here; OpenCode client-skills exposure; list skill IDs; explicit “not MCP tools”.
- `player/instructions.md` — replace “Burner skills (#10) are not tools yet” with: load skills via OpenCode `skill` tool (`setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`); game actions still only `factorio_*`.
- `player/README.md` + `player/opencode.jsonc` — skills path + permission note; local OpenCode check that skills are listed/loadable (consultant/local; Cloud usually lacks OpenCode).
- `factorio-mcp/README.md` — short “Burner plates smoke (#10)” pointing at the smoke + skills (skills are not MCP tools).
- `docs/architecture.md` — one sentence: first skill-library slice is OpenCode client skills for burner path (#10); `skill-library/` exists (v0).

### Why one reviewable PR

~3 `SKILL.md` + `skill-library/README.md` + small `opencode.jsonc` / instructions edits + one smoke + thin offline tests + short doc lines. Target **≪ 400 lines net**. No mod changes; no new MCP tools; no megafile growth.

## Out of scope

- **New MCP tools** (`setup_drill`, `smelt_plates`, auto-policy servers) — compose existing primitives from [#135](https://github.com/s1rlon/factogent/issues/135) / earlier slices.
- **Mod / RCON / `factogent-api` changes** — inventory primitives already shipped in [#166](https://github.com/s1rlon/factogent/pull/166).
- **Module inventory** — [#163](https://github.com/s1rlon/factogent/issues/163).
- **Goal-stack / critic** — [#12](https://github.com/s1rlon/factogent/issues/12).
- **Red science / copper / gears / labs** — [#13](https://github.com/s1rlon/factogent/issues/13).
- **LLM model wiring / real play turn** — [#50](https://github.com/s1rlon/factogent/issues/50) (skills must still be loadable; a model turn is not the gate).
- **Unbounded exploration / fog-chart** — [#66](https://github.com/s1rlon/factogent/issues/66).
- **Multi-drill belts, inserters, logistics, blueprints** — later.
- **Auto “produce N plates until stocked” daemon** with retries across the whole map — carve as a follow-up Issue if needed; this slice stops at skill procedures + one vertical smoke.
- **Cloud attaching Factorio MCP**; ai-memory LAN tunnels.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Create `skill-library/` with the three skill dirs + README (markdown only).
2. Update `player/opencode.jsonc`: `skills: ["../skill-library"]`; allow `skill` for the three IDs only. Update `player/instructions.md` / `player/README.md`.
3. Add `factorio-mcp/smoke_burner_plates.py` + offline sequence tests; keep `server.py` routing-only. Document live invocation beside `#8` / `#89` smokes.
4. Doc touch-ups listed above (`architecture`, `factorio-mcp/README`).
5. Offline suite green. With Factorio available: run smoke; paste **redacted** summary on the feature PR.
6. Open a small `feat:` PR referencing #10. **Different-agent review**; consultant merges. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `skill-library/` has `setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates` with discoverable `description` frontmatter; procedures call only existing MCP tools.
- [ ] `player/opencode.jsonc` discovers `../skill-library` and allows those `skill` IDs; other non-`factorio_*` actions stay denied.
- [ ] Docs state exposure path = **OpenCode client skills** (not new MCP tools); player instructions no longer claim burner skills are missing.
- [ ] No-LLM `smoke_burner_plates.py` proves place/fuel/load/take via MCP stdio; offline tests cover sequence; live path documented.
- [ ] No mod bump required; no new MCP tool; PR ≪ 500 lines net (target ≪ 400); conventional commits; agents do not merge.

## Follow-ups

- File (or PM-open) a small Issue if “produce N plates / refuel forever” policy needs its own slice after this lands.
- [#12](https://github.com/s1rlon/factogent/issues/12) — goal-stack + critic consuming these skills.
- [#13](https://github.com/s1rlon/factogent/issues/13) — red science on top of burner plates.
- [#50](https://github.com/s1rlon/factogent/issues/50) — local-model play turn that actually invokes the skills.
- Optional later: MCP-exposed skill catalog (architecture allows per-Issue); keep client skills as SoT until then.
- [#163](https://github.com/s1rlon/factogent/issues/163) — module inventory (unrelated to burner v0).

## Durable why (staged for PM backport)

**Target page:** `decisions/burner-skills-opencode-client.md`

- **Decision:** Burner path procedures ship as **OpenCode client skills** under `skill-library/`, thin over existing Factorio MCP tools (including `#135` insert/take/read). No new composite MCP tools in this slice.
- **Why:** Matches `#10` player-facing interface; keeps one game API (`factorio-mcp`); fits the locked-down player (allowlisted `skill` IDs + `factorio_*`); aligns with Voyager-shaped `skill-library/` without growing the MCP surface.
- **Consequences:** Implementors must widen `player` permissions for those skill IDs only; other MCP clients reuse the same markdown as docs/procedures until a later Issue exposes skills another way; `#12`/`#13` compose these skills rather than re-teaching the loop in prompts.

## Risks / open questions

- **OpenCode version / permission schema.** Local OpenCode must honor V2 `skills` + `action: "skill"`. If an older build differs, fix config-only and note on the PR (same pattern as `#11`). Cloud cannot run the OpenCode load check — consultant/local evidence.
- **Skill ID vs frontmatter `name`.** IDs are path-derived; keep directory names = IDs above.
- **Fuel scarcity.** One wood from freeplay is thin; smoke/skills should mine coal when wood is gone rather than failing silently.
- **Smelt timing.** Furnaces are real-time — smoke must poll `get_entity_inventory` (and/or counts), not assume same-tick plates. Prefer waiting for `output` plates; if the map is too slow for CI, document a bounded poll + clear exit (do not RCON-cheat products into the furnace in the player path).
- **Issue Status / labels.** After this plan PR: `#10` should be sole **`active-plan`**, Status **`Todo`**; PM clears `active-plan` from `#135` and closes `#135` if still open after `#166`. Cloud/project Status writes may need PM.
- **Open audit Issues** — treat as non-gates unless PM says otherwise.
