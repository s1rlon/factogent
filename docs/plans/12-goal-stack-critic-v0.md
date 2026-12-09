# Plan: Goal-stack + critic v0

**GitHub issue:** [#12](https://github.com/s1rlon/factogent/issues/12)
**After merge:** [#169](https://github.com/s1rlon/factogent/pull/169) @ `7b848b4` (burner path OpenCode skills + plates smoke, [#10](https://github.com/s1rlon/factogent/issues/10)). Prerequisites on `main`: Factorio MCP + player scaffold [#11](https://github.com/s1rlon/factogent/issues/11); mine-iron [#8](https://github.com/s1rlon/factogent/issues/8); machine inventory [#135](https://github.com/s1rlon/factogent/issues/135); burner skills [#10](https://github.com/s1rlon/factogent/issues/10).

## Goal

Give the locked-down OpenCode `player` agent a **v0 hierarchical milestone stack** (`goal-stack/`) and **live-state success checks** (`critic/`) so it can ask “what’s next?” and “did that work?” using **existing** Factorio MCP reads (`get_state` / `get_inventory` / `observe` / `observe_counts` / `get_entity_inventory`) — never achievements, never a side channel that bypasses `factorio_*` + allowlisted skills.

Done means: packages + curriculum exist in git; player can reach them under current `player/opencode.jsonc` lockdown; docs name the exposure path; a no-LLM smoke proves critic judgments against MCP snapshots for the early (pre–red-science) milestones.

## In scope

### Exposure path (binding for this Issue)

- **OpenCode client skills** for player reachability (same pattern as [#10](https://github.com/s1rlon/factogent/issues/10)): add allowlisted skill IDs under `skill-library/` — **not** new composite Factorio MCP tools, **not** broad workspace `read`/`edit`/`bash`, **not** a private REPL.
- Deterministic **Python packages** at top-level `goal-stack/` and `critic/` (already reserved in [`docs/architecture.md`](../architecture.md)) — same role as `world-state/`: imported by smokes/tests; skills point the model at the same criteria the code evaluates.
- Game truth still comes only from Factorio MCP. Critic **never** reads achievements, save files outside MCP, or RCON directly.
- Permissions: keep deny-`*`; keep `factorio_*`; keep existing burner skill allows; **add** allows for the two new skill IDs only (do **not** allow `skill` / `*` broadly).

| Skill ID (dir under `skill-library/`) | Role |
|---|---|
| `goal-stack` | Load current curriculum: list v0 milestones, which is active, which MCP reads matter, which burner skills (#10) to compose |
| `critic-check` | How to verify the active milestone: which MCP tools to call, what pass/fail means (mirrors `critic/` predicates) |

### Packages

**`goal-stack/` (v0 curriculum data + thin API)**

- Ordered milestones covering **only** the early path already playable with shipped tools/skills (through burner iron plates). Suggested IDs (implementor may rename consistently):
  1. `agent-alive` — `get_state` returns an agent character.
  2. `iron-ore-in-hand-or-sight` — `get_inventory` has `iron-ore` **or** `observe`/`world-state` finds iron-ore (never invent ore).
  3. `burner-machines-placed` — player-force `burner-mining-drill` and `stone-furnace` visible via `observe` / `observe_counts` (optional fuel check via `get_entity_inventory` when in range).
  4. `iron-plates-held` — character holds ≥1 `iron-plate` via `get_inventory` (prefer full inventory over capped `get_state.agent.inventory`).
- Thin API (domain modules, no megafile): e.g. `list_milestones()`, `current(progress)`, `next_after(id)` — pure data / progression helpers. Persist **in-process only** for smoke; do **not** invent a durable agent DB in this slice.
- README: curriculum purpose; player reaches it via OpenCode skills; red-science milestones deferred to [#13](https://github.com/s1rlon/factogent/issues/13).

**`critic/` (live-state predicates)**

- Pure functions: input = MCP JSON snapshots (and optional world-state parse); output = `{ok: bool, check: str, detail: ...}`.
- One predicate per milestone ID above (and shared helpers for inventory item counts / entity presence).
- Explicit: **no achievements**, no `/c` cheats, no “assume success.”
- Offline unit tests with fixture snapshots (no Factorio).
- README: critic SoT is live MCP state; exposure via `critic-check` skill + smoke import.

### No-LLM proof

- Add `factorio-mcp/smoke_goal_critic.py` (or `critic/smoke_goal_stack.py` imported from a thin MCP driver — prefer keeping the stdio driver next to other smokes under `factorio-mcp/`, critic logic in `critic/`).
- Drive: `get_state` → optional `observe` / `get_inventory` → evaluate milestones in order; exit 0 when `iron-plates-held` passes **or** print a clear bounded failure (map may lack ore — never fake).
- Offline unittest: stub snapshots → expected pass/fail per check; assert goal-stack ordering.
- Live: document `FACTOGENT_LIVE=1` beside `#8`/`#10` smokes; Cloud has no Factorio MCP.

### Docs (touch only what this path changes)

- `goal-stack/README.md`, `critic/README.md` — as above.
- `skill-library/README.md` — list the two new skill IDs; still “not MCP tools.”
- `player/opencode.jsonc` — allow the two skill IDs.
- `player/instructions.md` / `player/README.md` — how to load `goal-stack` / `critic-check`; restate live-state / no-achievements.
- `docs/architecture.md` — mark `goal-stack/` and `critic/` as v0; one sentence on exposure = OpenCode client skills + Python packages (not new MCP tools in this slice).
- `factorio-mcp/README.md` — short pointer to the smoke.
- Staging Decision/Why/Consequences for PM backport (see below).

### Why one reviewable PR

~2 small packages (data + predicates + READMEs) + 2 `SKILL.md` + allowlist/instructions edits + one smoke + offline tests + short architecture lines. Target **≪ 450 lines net**. No mod bump; no new MCP tool surface; no megafile growth (`server.py` stays routing-only).

## Out of scope

- **New Factorio MCP tools** (`check_goal`, `list_goals` as `factorio_*`) — defer; v0 uses skills + Python. Revisit only if OpenCode skill loading proves insufficient for the player.
- **Red science / labs / automation / copper / gears** curriculum and critic checks — [#13](https://github.com/s1rlon/factogent/issues/13).
- **Mod / RCON / `factogent-api` changes.**
- **Broadening lockdown** (allow `read`/`edit`/`bash` or `skill` `*`).
- **Durable cross-session goal persistence**, planner/critic loops that write skills automatically, Voyager full auto-curriculum.
- **LLM model wiring / real play turn** — [#50](https://github.com/s1rlon/factogent/issues/50).
- **Fog/chart** — [#66](https://github.com/s1rlon/factogent/issues/66); **module inventory** — [#163](https://github.com/s1rlon/factogent/issues/163).
- **Cloud Factorio MCP**; ai-memory LAN tunnels.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Scaffold `goal-stack/` + `critic/` (domain modules + READMEs + offline tests).
2. Add `skill-library/goal-stack/SKILL.md` and `skill-library/critic-check/SKILL.md` (YAML `name` + `description`; procedures call only existing MCP tools + name critic criteria).
3. Update `player/opencode.jsonc` allowlist; update `player/instructions.md` / `player/README.md` / `skill-library/README.md`.
4. Add smoke + wire offline tests; keep MCP server files untouched unless a one-line README pointer requires it.
5. Doc touch-ups (`architecture`, `factorio-mcp/README`, staging *why*).
6. Offline suite green. With Factorio: run smoke; paste **redacted** summary on the feature PR.
7. Open a small `feat:` PR referencing #12. **Different-agent review**; consultant merges. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `goal-stack/` v0 milestones (through iron plates) + thin API; `critic/` predicates over MCP snapshots; both have READMEs; offline tests green.
- [ ] `skill-library/` has `goal-stack` and `critic-check`; `player/opencode.jsonc` allows those IDs only (plus existing burner skills + `factorio_*`).
- [ ] Docs state exposure path = **OpenCode client skills** + Python packages; critic uses **live** MCP state, **never** achievements.
- [ ] No-LLM smoke proves ordered milestone checks via MCP stdio; live path documented.
- [ ] No mod bump; no new MCP tool; PR ≪ 500 lines net (target ≪ 450); conventional commits; agents do not merge.

## Follow-ups

- [#13](https://github.com/s1rlon/factogent/issues/13) — extend curriculum/critic for phase-0 red science (and close the `play-loop-mcp` wave gate).
- [#50](https://github.com/s1rlon/factogent/issues/50) — local-model turn that loads `goal-stack` / `critic-check` and burner skills.
- Optional later: MCP-exposed `check_milestone` if client skills prove awkward for non-OpenCode clients (architecture allows per-Issue).
- [#10](https://github.com/s1rlon/factogent/issues/10) — feature landed in [#169](https://github.com/s1rlon/factogent/pull/169); **PM/consultant can close** once board hygiene is done (this plan retargets `active-plan` to #12).

## Board hygiene (this plan PR / Issue comments)

- Clear **`active-plan`** from [#10](https://github.com/s1rlon/factogent/issues/10); apply **`active-plan`** to [#12](https://github.com/s1rlon/factogent/issues/12); set #12 Status **`Todo`** (PM/consultant if token lacks Projects write).
- Comment on #10: implemented via #169; safe to close; `active-plan` moved to #12.
- Comment on #12: plan file path + awaiting auditor signoff.

## Durable why (staged for PM backport)

**Target page:** `decisions/goal-stack-critic-opencode-skills.md`

- **Decision:** Goal-stack curriculum and critic v0 ship as top-level Python packages (`goal-stack/`, `critic/`) with player reachability via **allowlisted OpenCode client skills** (`goal-stack`, `critic-check`). Critic judgments use live Factorio MCP snapshots only. No new MCP tools and no lockdown widening in this slice.
- **Why:** Matches #12’s interface constraint; reuses the #10 skills pattern; keeps one game API (`factorio-mcp`); preserves deny-`*` player; aligns with Voyager-shaped dirs without growing the MCP surface before red science.
- **Consequences:** Implementors widen permissions only for the two new skill IDs; smokes import `critic`/`goal-stack` like `world-state`; #13 extends milestone/predicate tables rather than reinventing exposure; a later Issue may add MCP wrappers if non-OpenCode clients need them.

## Risks / open questions

- **OpenCode skill discovery** — same as #10: local OpenCode must honor V2 `skills` + `action: "skill"`. Cloud cannot prove load; consultant/local evidence.
- **Milestone strictness vs map variance** — ore-less starts must fail clearly in smoke, not invent resources. Prefer inventory/entity checks that `#10` smoke already exercises when possible.
- **Skill vs MCP for critic** — if auditor prefers a single `factorio_check_milestone` tool instead of skills, that is a plan amend (REQUEST CHANGES) before implement — do not silently grow MCP in the feature PR.
- **Issue Status** — Cloud/project tokens may lack Status write; PM sets #12 → `Todo` if needed.
- **Open audit Issues** — treat as non-gates unless PM says otherwise.
- **#10 still open** — closing is PM/consultant; planner only clears `active-plan` and comments.
