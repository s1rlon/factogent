# Plan: Phase-0 red science (local)

**GitHub issue:** [#13](https://github.com/s1rlon/factogent/issues/13)
**After merge:** [#173](https://github.com/s1rlon/factogent/pull/173) @ `c8607a9` (goal-stack + critic v0 via OpenCode skills, [#12](https://github.com/s1rlon/factogent/issues/12)). Prerequisites on `main`: burner path skills [#10](https://github.com/s1rlon/factogent/issues/10) / [#169](https://github.com/s1rlon/factogent/pull/169); machine inventory [#135](https://github.com/s1rlon/factogent/issues/135); mine-iron [#8](https://github.com/s1rlon/factogent/issues/8); craft / inventory / craft-queue tools ([#62](https://github.com/s1rlon/factogent/issues/62), [#105](https://github.com/s1rlon/factogent/issues/105), [#106](https://github.com/s1rlon/factogent/issues/106)).

## Goal

Close the **`play-loop-mcp`** wave’s local phase-0 gate: on the **local agent save**, the locked-down OpenCode `player` can drive a **red-science (automation-science-pack) production path** by composing existing Factorio MCP tools + allowlisted skills — with a no-LLM smoke and critic milestone that prove ≥1 `automation-science-pack` in character inventory from live state (never achievements).

Done means: thin OpenCode skills teach copper plates → gears → red packs; `goal-stack/` / `critic/` extend past iron plates through that gate; docs name the exposure path; Windows / lab-research / belt-assembler factory lines stay out of this PR.

## In scope

### Exposure path (binding; same as #10 / #12)

- **OpenCode client skills** under `skill-library/` + Python curriculum/predicates in `goal-stack/` / `critic/`.
- **Not** new composite `factorio_*` MCP tools, **not** raw RCON/Lua, **not** broad `skill` / `*` / `bash` / `edit` / `web` allow.
- Permissions: keep deny-`*`; keep `factorio_*` + existing five skill IDs; **add** allows only for the new skill IDs below.
- Game truth only from Factorio MCP. Critic still **never** reads achievements.

### Skills (two thin procedures)

Reuse `#10` skills as-is for iron (`setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`). Those already accept copper ore in drill/furnace copy.

| Skill ID (dir) | When to use | MCP sequence (compose; poll live state) |
|---|---|---|
| `burner-copper-plates` | Early copper-plate loop | Mirror `burner-iron-plates`: ensure drill on **copper-ore** (or hand-`mine` copper) → furnace → `take` `copper-plate`. Prefer machine path; never invent ore |
| `make-red-science` | Phase-0 red packs | Ensure ≥2 `iron-plate` + ≥1 `copper-plate` (compose iron/copper burner skills) → `craft` `iron-gear-wheel` → poll `get_craft_queue` / `get_inventory` → `craft` `automation-science-pack` → confirm pack in main via `get_inventory`. Hand-craft is OK for this gate (assemblers need Automation research first) |

Each `SKILL.md`: YAML `name` + `description`; error handling for `missing ingredients` / `out of range` / craft failures — compose gather/smelt/move, do not invent items. Recipe names are vanilla Space Age ids (`iron-gear-wheel`, `automation-science-pack`).

### Curriculum + critic extensions

Append milestones **after** existing iron-plate v0 (do not renumber past shipped ids; keep order stable):

5. `copper-ore-in-hand-or-sight` — `get_inventory` has `copper-ore` **or** `observe` / `observe_counts` finds it (never invent).
6. `copper-plates-held` — character holds ≥1 `copper-plate` via `get_inventory` (prefer full inventory over capped `get_state.agent.inventory`).
7. `automation-science-held` — character holds ≥1 `automation-science-pack` via `get_inventory`.

- `goal-stack/milestones.py` + thin API stay data-only; update `goal-stack` / `critic-check` skill text to cover the new end of curriculum.
- `critic/` predicates + offline fixture tests for the three checks; wire `evaluate_milestone`.
- READMEs: phase-0 local gate = `automation-science-held`; lab feed / set-research / Windows deferred.

### No-LLM proof

- Add `factorio-mcp/smoke_red_science.py` (domain module beside other smokes; **do not** grow `server.py`).
- Drive MCP stdio: reuse helpers from `smoke_burner_plates.py` / mine helpers where practical → copper + iron plates → craft gear → craft pack → exit 0 when `get_inventory` shows ≥1 `automation-science-pack`, else clear bounded non-zero exit (map may lack copper — never fake ore).
- Offline unittest: stub sequence / inventory keys / recipe craft args (no Factorio).
- Live: document `FACTOGENT_LIVE=1` beside `#8`/`#10`/`#12` smokes; Cloud has no Factorio MCP.
- Optional smoke hook: after packs held, evaluate critic `automation-science-held` on the same snapshots (keep logic in `critic/`).

### Docs (touch only what this path changes)

- `skill-library/README.md` — list the two new IDs; still “not MCP tools.”
- `player/opencode.jsonc` — allow the two skill IDs only.
- `player/instructions.md` / `player/README.md` — red-science skills + phase-0 gate; restate lockdown.
- `goal-stack/README.md`, `critic/README.md` — curriculum now through red packs; OOS lab/Windows.
- `docs/architecture.md` — one sentence: `goal-stack/` / `critic/` / `skill-library/` extend through local phase-0 red science (#13); early Nauvis gate = packs held via MCP skills (not achievements).
- `factorio-mcp/README.md` — short pointer to `smoke_red_science.py`.
- Staging Decision/Why/Consequences for PM backport (see below).

### Why one reviewable PR

~2 `SKILL.md` + milestone/predicate rows + smoke + offline tests + allowlist/instructions + short doc lines. Target **≪ 450 lines net**. No mod bump; no new MCP tool surface; no megafile growth.

## Out of scope

- **Windows / desktop validation** of the phase-0 gate — Issue #13 already defers it; **PM opens a follow-up Issue** after this lands (none open today). Do not fold Windows CI/host work into this PR.
- **Lab place / lab inventory feed / `set_research` MCP** — labs use different inventory defines than `#135`’s `crafter_input` fuel/input/output keys; `get_state` already *reads* `current_research` / `research_progress` but there is no write tool. Carve lab+research-queue as a **follow-up Issue** so this PR stays skills/curriculum/smoke without a mod bump.
- **Assembler / belt / inserter “factory automation” of red science** — needs Automation tech (itself fed by red packs). Post–phase-0; new Issue after lab/research exists if wanted.
- **New Factorio MCP tools** (`make_science`, `check_red_science`, recipe browser beyond existing `craft`) — compose primitives; `#134` craftable-count stays parallel/unrelated.
- **Mod / RCON / `factogent-api` version bump** unless auditor forces a tiny lab-inventory fix — default is **no mod change**.
- **Broadening lockdown**; durable goal DB; Voyager auto-skill synthesis.
- **LLM model wiring / real play turn** — [#50](https://github.com/s1rlon/factogent/issues/50).
- **Fog/chart** — [#66](https://github.com/s1rlon/factogent/issues/66); **module inventory** — [#163](https://github.com/s1rlon/factogent/issues/163); ai-memory player join — [#172](https://github.com/s1rlon/factogent/issues/172) / [#174](https://github.com/s1rlon/factogent/issues/174).
- **Cloud Factorio MCP**; ai-memory LAN tunnels.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Add the two skill dirs + README rows; allowlist in `player/opencode.jsonc`; update player instructions.
2. Extend `goal-stack/milestones.py` + `critic/` predicates/tests/READMEs; refresh `goal-stack` / `critic-check` skill copy for the new end milestone.
3. Add `factorio-mcp/smoke_red_science.py` + offline sequence tests; keep `server.py` routing-only.
4. Doc touch-ups (`architecture`, `factorio-mcp/README`, staging *why*).
5. Offline suite green (prefer **Offline CI**). With Factorio: run smoke; paste **redacted** summary on the feature PR.
6. Open a small `feat:` PR referencing #13. **Different-agent review**; consultant merges. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `skill-library/` has `burner-copper-plates` and `make-red-science`; procedures call only existing MCP tools; `player/opencode.jsonc` allows those IDs (plus existing burner + goal/critic skills + `factorio_*`).
- [ ] `goal-stack/` curriculum ordered through `automation-science-held`; `critic/` predicates + offline tests cover the new checks; docs say critic = live MCP, never achievements.
- [ ] No-LLM `smoke_red_science.py` proves plates → gear → pack via MCP stdio; live path documented; map-empty copper fails clearly.
- [ ] Docs state exposure = **OpenCode client skills** + package extensions; Windows / lab-research / belt-assembler lines explicitly deferred.
- [ ] No mod bump (default); no new MCP tool; PR ≪ 500 lines net (target ≪ 450); conventional commits; agents do not merge.

## Follow-ups

- **PM:** open **Windows phase-0 validation** Issue (desktop/join host) after local gate lands — do not block #13.
- **PM:** open **lab feed + research queue** Issue (mod inventory key for labs and/or `set_research` MCP) when ready to consume packs.
- Optional later: assembler/belt red-science factory after Automation research.
- [#50](https://github.com/s1rlon/factogent/issues/50) — local-model turn that loads red-science skills + `goal-stack` / `critic-check`.
- [#12](https://github.com/s1rlon/factogent/issues/12) / [#10](https://github.com/s1rlon/factogent/issues/10) — features landed (#173 / #169); **PM/consultant can close** once board hygiene is done.

## Board hygiene (this plan PR / Issue comments)

- Clear **`active-plan`** from [#12](https://github.com/s1rlon/factogent/issues/12); apply **`active-plan`** to [#13](https://github.com/s1rlon/factogent/issues/13); set #13 Status **`Todo`** (PM/consultant if token lacks Projects write).
- Comment on #12: implemented via #173; safe to close; `active-plan` moved to #13.
- Comment on #13: plan file path + awaiting auditor signoff.

## Durable why (staged for PM backport)

**Target page:** `decisions/phase-0-red-science-local-skills.md`

- **Decision:** Local phase-0 red-science gate ships as **OpenCode client skills** + extensions to `goal-stack/` / `critic/`, proving ≥1 `automation-science-pack` held via existing Factorio MCP tools (hand-craft packs OK). Lab feed, research writes, Windows validation, and belt/assembler factory automation are separate Issues.
- **Why:** Matches #13’s local-only done-when; reuses #10/#12 lockdown and exposure path; keeps one game API; avoids a mod bump for lab inventory keys in the same PR as the curriculum gate.
- **Consequences:** Implementors widen permissions only for the two new skill IDs; smokes stay under `factorio-mcp/`; closing `play-loop-mcp` waits on this local gate, not Windows; follow-ups own lab/research and desktop validation.

## Risks / open questions

- **Copper scarcity / one starter drill** — smoke and skills must fall back to hand-`mine` copper or craft/place a second drill from plates; never invent ore. Prefer clear exit codes over long retries.
- **Craft timing** — poll `get_craft_queue` / `get_inventory`; do not assume same-tick products; do not RCON-cheat packs into inventory.
- **“Automate” vs hand-craft** — this slice’s gate is **agent-automated production of packs** on the local save (skills + smoke), not a belt-fed assembler line. If auditor insists factory automation is in #13, that is **REQUEST CHANGES** before implement (would force lab/research + much larger PR).
- **Lab inventory mismatch** — do not silently “try insert into lab” in the feature PR without a signed plan amend + mod work.
- **OpenCode skill discovery** — same as #10/#12; Cloud cannot prove load; consultant/local evidence.
- **Issue Status** — Cloud/project tokens may lack Status write; PM sets #13 → `Todo` if needed.
- **Open audit Issues** — treat as non-gates unless PM says otherwise.
- **#10 / #12 still open** — closing is PM/consultant; planner only moves `active-plan` and comments.
